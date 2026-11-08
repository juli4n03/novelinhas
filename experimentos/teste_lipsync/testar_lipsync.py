"""
Teste isolado de lip-sync em personagem-fruta 3D, separando voz e vídeo: o MESMO áudio (Gemini TTS da esteira,
voz fixa) aplicado por duas rotas da WaveSpeed em duas imagens 9:16.

    python testar_lipsync.py --audio      # gera o áudio da fala uma vez (Gemini TTS, free tier)
    python testar_lipsync.py --dry-run    # valida imagens, áudio e config e mostra o custo; não gasta nada
    python testar_lipsync.py --drive      # teste real: mostra o custo, pede confirmação e copia para o Drive

Rotas:
    G: InfiniteTalk 480p (imagem + áudio -> vídeo falando)
    H: Wan 2.2 i2v 480p sem áudio -> lip-sync (LatentSync ou Kling LipSync) com o áudio
Saídas em resultados/: <rota>_<imagem>.mp4, relatorio.csv, sequencia.mp4 (com o H3 do teste anterior como
referência), log.txt. Clipe que já existe não é gerado de novo (cache).

Reaproveita: cliente da WaveSpeed (animar_cenas), ffmpeg (montar_video), Gemini TTS (gerar_voz), imagem
(gerar_imagens) e a carga do .env e utilitários do teste_modelos_video.
"""
import argparse
import csv
import io
import math
import os
import shutil
import sys
import time
import wave
from datetime import datetime
from pathlib import Path

import yaml

AQUI = Path(__file__).resolve().parent
HISTORIAS = AQUI.parent.parent / "historias"
sys.path.insert(0, str(HISTORIAS / "src"))
sys.path.insert(0, str(AQUI.parent / "teste_modelos_video"))

import testar_modelos as base  # noqa: E402  (carregar_env, tem_audio)
from animar_cenas import ErroVideo, chamar_wavespeed  # noqa: E402
from montar_video import achar_ffmpeg, dimensoes, duracao_midia, rodar  # noqa: E402

RESULTADOS = AQUI / "resultados"
AUDIO = RESULTADOS / "fala.wav"
IMAGENS = {"img1": RESULTADOS / "img1_9x16.jpg", "img2": RESULTADOS / "img2_9x16.jpg"}


def log(msg: str) -> None:
    linha = f"{datetime.now():%H:%M:%S} {msg}"
    print(linha, flush=True)
    RESULTADOS.mkdir(exist_ok=True)
    with (RESULTADOS / "log.txt").open("a", encoding="utf-8") as f:
        f.write(linha + "\n")


def cobrado(segundos: float, minimo: int) -> int:
    return max(math.ceil(segundos - 1e-6), minimo)


# ---------------------------------------------------------------- áudio (grátis)

def voz_da_sogra(cfg: dict) -> str:
    if cfg.get("voz"):
        return cfg["voz"]
    from gerar_roteiro import BIBLE, ler_itens

    vozes = ler_itens(BIBLE.read_text(encoding="utf-8"), "Vozes do diálogo (Gemini TTS)")
    return vozes[cfg["papel_voz"]]


def gerar_audio(cfg: dict) -> None:
    from google import genai

    from gerar_roteiro import HTTP_INTERACTIONS
    from gerar_voz import sintetizar_gemini

    voz = voz_da_sogra(cfg)
    cliente = genai.Client(api_key=os.environ["GEMINI_API_KEY"], http_options=HTTP_INTERACTIONS)
    pcm, taxa = sintetizar_gemini(cliente, cfg["fala"], voz, cfg["estilo_fala"])
    RESULTADOS.mkdir(exist_ok=True)
    with wave.open(str(AUDIO), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(taxa)
        w.writeframes(pcm)
    log(f"áudio: Gemini TTS, voz fixa '{voz}' ({cfg['papel_voz']}), {len(pcm) / 2 / taxa:.2f} s -> {AUDIO.name}")


def audio_aparado(ffmpeg: str) -> Path:
    """O áudio sem o silêncio das pontas (a duração cobrada é a da mídia: silêncio também paga)."""
    saida = RESULTADOS / "fala_aparada.wav"
    rodar([ffmpeg, "-y", "-loglevel", "error", "-i", str(AUDIO), "-af",
           "silenceremove=start_periods=1:start_threshold=-45dB,areverse,"
           "silenceremove=start_periods=1:start_threshold=-45dB,areverse,"
           "adelay=150:all=1,apad=pad_dur=0.25", str(saida)])
    return saida


# ---------------------------------------------------------------- imagens

def preparar(ffmpeg: str, origem: Path, destino: Path, cfg: dict) -> None:
    w, h = cfg["imagem_saida"]
    rodar([ffmpeg, "-y", "-loglevel", "error", "-i", str(origem), "-vf",
           f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h}", "-q:v", "2", str(destino)])


def gerar_imagem_2(ffmpeg: str, cfg: dict) -> float:
    from google import genai

    from gerar_imagens import gerar_imagem

    chave = os.environ.get("GEMINI_API_KEY_IMAGEM") or os.environ["GEMINI_API_KEY"]
    cliente = genai.Client(api_key=chave)
    origem = (AQUI / cfg["imagem_1"]).resolve()
    resultado = gerar_imagem(cliente, cfg["imagem_2"]["modelo"], " ".join(cfg["imagem_2"]["prompt"].split()),
                             [("sogra", origem)], "9:16")
    if resultado is None:
        raise ErroVideo(200, "o modelo de imagem não devolveu imagem")
    dados, mime = resultado
    bruta = RESULTADOS / f"img2_original{'.png' if 'png' in mime else '.jpg'}"
    bruta.write_bytes(dados)
    preparar(ffmpeg, bruta, IMAGENS["img2"], cfg)
    log(f"imagem 2 gerada ({cfg['imagem_2']['modelo']}) -> {IMAGENS['img2'].name}")
    return cfg["imagem_2"]["custo_usd"]


# ---------------------------------------------------------------- WaveSpeed

def enviar(cli, arq: Path, mime: str) -> str:
    return chamar_wavespeed(cli, "POST", "/media/upload/binary", files={"file": (arq.name, arq.read_bytes(), mime)})[
        "download_url"]


def executar(cli, modelo: str, corpo: dict, cfg: dict, destino: Path) -> float:
    """Submete, faz polling com timeout e baixa o resultado. Devolve o tempo de geração."""
    import httpx

    inicio = time.time()
    tarefa = chamar_wavespeed(cli, "POST", f"/{modelo}", json=corpo)
    log(f"  {modelo}: submetido (predição {tarefa['id']})")
    while True:
        estado = chamar_wavespeed(cli, "GET", f"/predictions/{tarefa['id']}/result")
        if estado.get("status") == "completed":
            break
        if estado.get("status") in ("failed", "cancelled", "timeout", "deleted"):
            raise ErroVideo(200, f"{modelo} {estado.get('status')}: {estado.get('error', '')}")
        if time.time() - inicio > cfg["espera_max_min"] * 60:
            raise ErroVideo(200, f"{modelo} ainda '{estado.get('status')}' depois de {cfg['espera_max_min']} min")
        time.sleep(cfg["consulta_s"])
    r = httpx.get(estado["outputs"][0], timeout=300, follow_redirects=True)
    r.raise_for_status()
    destino.write_bytes(r.content)
    return time.time() - inicio


def rota_g(cli, cfg: dict, img: Path, url_audio: str, destino: Path) -> float:
    g = cfg["rota_g"]
    return executar(cli, g["id"], {"image": enviar(cli, img, "image/jpeg"), "audio": url_audio,
                                   "prompt": g["prompt"], **g["params"]}, cfg, destino)


def rota_h(cli, ffmpeg: str, cfg: dict, img: Path, audio: Path, url_audio: str, destino: Path, nome: str) -> float:
    h = cfg["rota_h"]
    ls = h["lipsync_modelos"][h["lipsync"]]
    dur_audio = duracao_midia(ffmpeg, audio)
    dur_video = min(d for d in h["duracoes_video"] if d >= dur_audio)
    bruto = RESULTADOS / f"H_{nome}_wan_sem_audio.mp4"
    t = 0.0
    if not bruto.exists():   # o vídeo sem áudio também fica em cache (se o lip-sync falhar, não paga o Wan de novo)
        t += executar(cli, h["id_video"], {"image": enviar(cli, img, "image/jpeg"), "prompt": " ".join(
            h["prompt_video"].split()), "negative_prompt": h["negative_prompt"], "duration": dur_video, "seed": 42},
                      cfg, bruto)
    # o vídeo vai com a duração do áudio (o lip-sync cobra pelo áudio; vídeo e áudio do mesmo tamanho)
    pronto = RESULTADOS / f"H_{nome}_wan_para_lipsync.mp4"
    escala = ""
    if ls["lado_minimo_px"]:
        w, hh = dimensoes(ffmpeg, bruto)
        if min(w, hh) < ls["lado_minimo_px"]:
            escala = ",scale=720:1280:force_original_aspect_ratio=increase,crop=720:1280"
    rodar([ffmpeg, "-y", "-loglevel", "error", "-i", str(bruto), "-t", f"{dur_audio:.3f}", "-an", "-vf",
           f"setsar=1{escala}", "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p", str(pronto)])
    t += executar(cli, ls["id"], {"video": enviar(cli, pronto, "video/mp4"), "audio": url_audio}, cfg, destino)
    return t


# ---------------------------------------------------------------- estimativa e validação

def plano(cfg: dict, dur_audio: float) -> list[dict]:
    g, h = cfg["rota_g"], cfg["rota_h"]
    ls = h["lipsync_modelos"][h["lipsync"]]
    dur_video = min((d for d in h["duracoes_video"] if d >= dur_audio), default=None)
    itens = []
    for nome in ("img1", "img2"):
        itens.append({"rota": "G", "imagem": nome, "modelos": g["id"],
                      "custo": round(cobrado(dur_audio, g["minimo_s"]) * g["preco_por_s"], 3),
                      "destino": RESULTADOS / f"G_{nome}.mp4"})
        custo_h = (h["preco_video"][dur_video] if dur_video else float("nan")) + cobrado(dur_audio, ls["minimo_s"]) * \
            ls["preco_por_s"]
        itens.append({"rota": "H", "imagem": nome, "modelos": f"{h['id_video']} ({dur_video} s) + {ls['id']}",
                      "custo": round(custo_h, 3), "destino": RESULTADOS / f"H_{nome}.mp4"})
    return itens


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--audio", action="store_true", help="gera só o áudio da fala (Gemini TTS, grátis) e sai")
    ap.add_argument("--dry-run", action="store_true", help="valida e mostra o custo; não chama API paga")
    ap.add_argument("--sim", action="store_true", help="não pergunta antes de gastar (o teto continua valendo)")
    ap.add_argument("--drive", action="store_true", help="copia resultados/ para a pasta 'drive' do config no fim")
    args = ap.parse_args()

    base.carregar_env()
    cfg = yaml.safe_load((AQUI / "config.yaml").read_text(encoding="utf-8"))
    ffmpeg = achar_ffmpeg()
    RESULTADOS.mkdir(exist_ok=True)
    if args.audio:
        if AUDIO.exists():
            print(f"{AUDIO.name} já existe ({duracao_midia(ffmpeg, AUDIO):.2f} s): o mesmo áudio vai para todas as rotas.")
            return 0
        gerar_audio(cfg)
        return 0

    erros = []
    # imagens: 1 é recortada agora; 2 só existe depois de gerada (paga)
    preparar(ffmpeg, (AQUI / cfg["imagem_1"]).resolve(), IMAGENS["img1"], cfg)
    for nome, arq in IMAGENS.items():
        if arq.exists():
            w, h = dimensoes(ffmpeg, arq)
            ok = w * 16 == h * 9
            print(f"Imagem {nome}: {arq.name} {w}x{h} {'9:16 ok' if ok else 'NÃO é 9:16'}")
            if not ok:
                erros.append(f"{nome} não está em 9:16")
        else:
            print(f"Imagem {nome}: a gerar ({cfg['imagem_2']['modelo']}, US$ {cfg['imagem_2']['custo_usd']:.3f}); "
                  "será recortada para 9:16 e validada antes de usar")
    # áudio
    if AUDIO.exists():
        fala = audio_aparado(ffmpeg)
        dur = duracao_midia(ffmpeg, fala)
        print(f"Áudio: {AUDIO.name} (voz fixa '{voz_da_sogra(cfg)}'), {dur:.2f} s sem o silêncio das pontas")
    else:
        fala = None
        dur = len(cfg["fala"].split()) / cfg["palavras_por_segundo_estimado"]
        print(f"Áudio: ainda não gerado (rode --audio, grátis); estimando {dur:.1f} s")
    if dur < 2:
        erros.append("áudio com menos de 2 s (mínimo do lip-sync)")
    h = cfg["rota_h"]
    if not any(d >= dur for d in h["duracoes_video"]):
        erros.append(f"nenhuma duração do Wan ({h['duracoes_video']}) cobre {dur:.1f} s de fala")
    # referências H3
    refs = [Path(os.path.expanduser(r["arquivo"])) for r in cfg["referencias"]]
    for r in refs:
        print(f"Referência: {r.name} {'ok' if r.exists() else 'NÃO ENCONTRADA'}")
    chave = os.environ.get("WAVESPEED_API_KEY", "")
    print(f"WAVESPEED_API_KEY: {'presente' if chave else 'AUSENTE'}")

    itens = plano(cfg, dur)
    img2 = 0 if IMAGENS["img2"].exists() else cfg["imagem_2"]["custo_usd"]
    total = img2 + sum(i["custo"] for i in itens if not i["destino"].exists())
    print(f"\n{'rota':5s} {'imagem':7s} {'modelos':75s} {'US$':>6s}")
    if img2:
        print(f"{'-':5s} {'img2':7s} {cfg['imagem_2']['modelo'] + ' (imagem)':75s} {img2:>6.3f}")
    for i in itens:
        cache = " (cache)" if i["destino"].exists() else ""
        print(f"{i['rota']:5s} {i['imagem']:7s} {i['modelos']:75s} {i['custo']:>6.3f}{cache}")
    print(f"\nTotal estimado a gastar agora: US$ {total:.2f}  (teto: US$ {cfg['teto_usd']:.2f})")
    if total > cfg["teto_usd"]:
        erros.append(f"estimativa passa do teto: parei")
    if not args.dry_run and fala is None:
        erros.append("gere o áudio antes: --audio")
    if not args.dry_run and not chave:
        erros.append("falta WAVESPEED_API_KEY")
    for e in erros:
        print(f"ERRO: {e}")
    if erros:
        return 1
    if args.dry_run:
        print("\nDry-run ok: nada foi enviado nem gerado.")
        return 0

    if total > 0 and not args.sim:
        if input(f"Gastar ~US$ {total:.2f} na WaveSpeed e no Gemini (imagem)? [s/N] ").strip().lower() != "s":
            print("Cancelado; nada foi gasto.")
            return 0
    import httpx

    linhas = []
    if not IMAGENS["img2"].exists():
        try:
            gerar_imagem_2(ffmpeg, cfg)
        except Exception as e:   # noqa: BLE001
            log(f"imagem 2 FALHOU: {e}; segue só com a imagem 1")
    with httpx.Client(headers={"Authorization": f"Bearer {chave}"}, timeout=120, follow_redirects=True) as cli:
        url_audio = enviar(cli, fala, "audio/wav")
        log(f"áudio enviado ({dur:.2f} s): {url_audio}")
        for i in itens:
            linha = {"rota": i["rota"], "imagem": i["imagem"], "modelos": i["modelos"], "duracao_s": "",
                     "resolucao": "", "custo_estimado_usd": i["custo"], "tempo_geracao_s": "", "status": "", "erro": ""}
            img = IMAGENS[i["imagem"]]
            if i["destino"].exists():
                linha.update(status="cache", custo_estimado_usd=0)
            elif not img.exists():
                linha.update(status="pulado", erro="imagem não disponível")
            else:
                log(f"{i['rota']}_{i['imagem']}: começando")
                try:
                    t = (rota_g(cli, cfg, img, url_audio, i["destino"]) if i["rota"] == "G"
                         else rota_h(cli, ffmpeg, cfg, img, fala, url_audio, i["destino"], i["imagem"]))
                    linha.update(status="ok", tempo_geracao_s=round(t, 1))
                    log(f"{i['rota']}_{i['imagem']}: ok em {t:.0f} s")
                except Exception as e:   # noqa: BLE001 - uma rota que falha não derruba as outras
                    linha.update(status="falhou", erro=f"{type(e).__name__}: {e}"[:300])
                    log(f"{i['rota']}_{i['imagem']}: FALHOU — {linha['erro']}")
            if i["destino"].exists():
                w, hh = dimensoes(ffmpeg, i["destino"])
                linha.update(duracao_s=round(duracao_midia(ffmpeg, i["destino"]), 2), resolucao=f"{w}x{hh}")
            linhas.append(linha)
    with (RESULTADOS / "relatorio.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(linhas[0]))
        w.writeheader()
        w.writerows(linhas)
    montar_sequencia(ffmpeg, cfg, itens, refs)
    if args.drive:
        destino = Path(os.path.expanduser(cfg["drive"])) / datetime.now().strftime("%Y-%m-%d_%H%M")
        shutil.copytree(RESULTADOS, destino)
        log(f"copiado para o Drive: {destino}")
    return 0


def montar_sequencia(ffmpeg: str, cfg: dict, itens: list[dict], refs: list[Path]) -> None:
    """Todos os clipes (rotas + referências H3) um depois do outro, 720x1280, com som e rótulo."""
    rotulos = {"G": cfg["rota_g"]["rotulo"],
               "H": f"H: Wan 2.2 + {cfg['rota_h']['lipsync_modelos'][cfg['rota_h']['lipsync']]['rotulo']}"}
    clipes = [(i["destino"], f"{rotulos[i['rota']]} - {i['imagem']}") for i in itens if i["destino"].exists()]
    clipes += [(r, cfg["referencias"][k]["rotulo"]) for k, r in enumerate(refs) if r.exists()]
    if not clipes:
        return
    cmd, filtros = [ffmpeg, "-y", "-loglevel", "error"], []
    fonte = cfg["fonte_legenda"]
    for k, (arq, rot) in enumerate(clipes):
        cmd += ["-i", str(arq)]
        texto = rot.replace(":", r"\:")
        filtros.append(f"[{k}:v]fps=25,scale=720:1280:force_original_aspect_ratio=decrease,pad=720:1280:(ow-iw)/2:"
                       f"(oh-ih)/2,setsar=1,drawtext=fontfile='{fonte}':text='{texto}':x=(w-tw)/2:y=40:fontsize=36:"
                       f"fontcolor=white:box=1:boxcolor=black@0.6:boxborderw=10[v{k}]")
        if base.tem_audio(ffmpeg, arq):
            filtros.append(f"[{k}:a]aresample=44100,aformat=channel_layouts=stereo[a{k}]")
        else:
            filtros.append(f"anullsrc=r=44100:cl=stereo,atrim=duration={duracao_midia(ffmpeg, arq):.2f}[a{k}]")
    pares = "".join(f"[v{k}][a{k}]" for k in range(len(clipes)))
    filtros.append(f"{pares}concat=n={len(clipes)}:v=1:a=1[v][a]")
    rodar(cmd + ["-filter_complex", ";".join(filtros), "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-crf", "20",
                 "-pix_fmt", "yuv420p", "-c:a", "aac", str(RESULTADOS / "sequencia.mp4")])
    log(f"sequencia.mp4: {len(clipes)} clipes com som")


if __name__ == "__main__":
    sys.exit(main())
