"""
Teste isolado (fora da esteira): compara modelos de vídeo com áudio nativo — fala em PT-BR e sincronia labial —
gerando o mesmo clipe (mesma imagem, mesmo prompt) em cada modelo da WaveSpeed listado no config.yaml.

    python testar_modelos.py --dry-run      # prepara a imagem 9:16, valida tudo e mostra o custo; não gasta nada
    python testar_modelos.py                # teste real: mostra o custo e pede confirmação antes de gastar
    python testar_modelos.py --drive        # idem e copia resultados/ para o Drive (pasta "drive" do config)

Saídas em resultados/: <modelo>_take<N>.mp4, relatorio.csv, grade.mp4 (os clipes lado a lado, com o nome de cada
modelo; sem som), sequencia.mp4 (os mesmos clipes um depois do outro, COM som, para julgar a boca) e log.txt.
Tentativa que já tem .mp4 em resultados/ não é gerada de novo (cache).

Reaproveita da esteira (historias/src): o cliente da WaveSpeed do animar_cenas.py e os utilitários de ffmpeg do
montar_video.py. A chave vem de historias/.env (WAVESPEED_API_KEY), nunca do código.
"""
import argparse
import csv
import shutil
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import yaml
from dotenv import load_dotenv

AQUI = Path(__file__).resolve().parent
HISTORIAS = AQUI.parent.parent / "historias"
sys.path.insert(0, str(HISTORIAS / "src"))

from animar_cenas import ErroVideo, chamar_wavespeed  # noqa: E402
from montar_video import achar_ffmpeg, dimensoes, duracao_midia, rodar  # noqa: E402

RESULTADOS = AQUI / "resultados"
MAX_BYTES_IMAGEM = 10 * 1024 * 1024   # limite do Kling (página do modelo)
_trava_log = threading.Lock()


def log(msg: str) -> None:
    linha = f"{datetime.now():%H:%M:%S} {msg}"
    with _trava_log:
        print(linha, flush=True)
        RESULTADOS.mkdir(exist_ok=True)
        with (RESULTADOS / "log.txt").open("a", encoding="utf-8") as f:
            f.write(linha + "\n")


# ---------------------------------------------------------------- preparação e validação

def carregar_env() -> None:
    """historias/.env deste checkout; rodando numa worktree do Claude Code (.claude/worktrees/<nome>, sem .env, que
    fica fora do git), também o do checkout principal. O .env local tem prioridade."""
    load_dotenv(HISTORIAS / ".env")
    partes = HISTORIAS.parts
    if ".claude" in partes and "worktrees" in partes:
        principal = Path(*partes[:partes.index(".claude")])
        load_dotenv(principal / "historias" / ".env")


def carregar_config() -> dict:
    return yaml.safe_load((AQUI / "config.yaml").read_text(encoding="utf-8"))


def escolher_duracao(cfg: dict, aceitas: list[int]) -> int | None:
    """Duração aceita pelo modelo mais próxima do alvo, dentro de [mín, máx]; None se nenhuma couber."""
    validas = [d for d in aceitas if cfg["duracao_min_s"] <= d <= cfg["duracao_max_s"]]
    return min(validas, key=lambda d: (abs(d - cfg["duracao_alvo_s"]), d)) if validas else None


def preparar_imagem(ffmpeg: str, cfg: dict) -> Path:
    """Recorta no centro para 9:16 e redimensiona para o tamanho do config (sem barras: o recorte mantém a figura)."""
    origem = (AQUI / cfg["imagem"]).resolve()
    if not origem.exists():
        raise SystemExit(f"Imagem de entrada não encontrada: {origem}")
    w, h = cfg["imagem_saida"]
    saida = RESULTADOS / "entrada_9x16.jpg"
    RESULTADOS.mkdir(exist_ok=True)
    rodar([ffmpeg, "-y", "-loglevel", "error", "-i", str(origem), "-vf",
           f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h}", "-q:v", "2", str(saida)])
    return saida


def validar(ffmpeg: str, cfg: dict, imagem: Path) -> list[str]:
    erros = []
    w, h = dimensoes(ffmpeg, imagem)
    if w * 16 != h * 9:
        erros.append(f"imagem não está em 9:16 ({w}x{h})")
    if min(w, h) < 300:
        erros.append(f"imagem pequena demais ({w}x{h}; mínimo 300 px por lado)")
    if imagem.stat().st_size > MAX_BYTES_IMAGEM:
        erros.append(f"imagem com mais de 10 MB ({imagem.stat().st_size / 1e6:.1f} MB)")
    if not cfg.get("fala", "").strip():
        erros.append("fala vazia no config")
    if not Path(cfg["fonte_legenda"]).exists():
        erros.append(f"fonte da legenda não encontrada: {cfg['fonte_legenda']}")
    nomes = [m["nome"] for m in cfg["modelos"]]
    if len(set(nomes)) != len(nomes):
        erros.append("nomes de modelo repetidos no config")
    for m in cfg["modelos"]:
        if escolher_duracao(cfg, m["duracoes"]) is None:
            erros.append(f"{m['nome']}: nenhuma duração entre {cfg['duracao_min_s']} e {cfg['duracao_max_s']} s")
    return erros


def montar_prompt(cfg: dict) -> str:
    return " ".join(cfg["prompt"].format(personagem=cfg["personagem"], cena=cfg["cena"], tom=cfg["tom"],
                                         fala=cfg["fala"]).split())


def plano(cfg: dict) -> list[dict]:
    """Uma linha por tentativa: modelo, take, duração escolhida, custo estimado e se já existe (cache)."""
    itens = []
    for m in cfg["modelos"]:
        dur = escolher_duracao(cfg, m["duracoes"])
        for take in range(1, cfg["tentativas"] + 1):
            destino = RESULTADOS / f"{m['nome']}_take{take}.mp4"
            itens.append({"modelo": m, "take": take, "duracao": dur, "custo": round(dur * m["preco_por_s"], 4),
                          "destino": destino, "pronto": destino.exists()})
    return itens


def imprimir_estimativa(cfg: dict, itens: list[dict], prompt: str) -> float:
    print(f"\nPrompt (igual para todos):\n  {prompt}\n")
    print(f"{'modelo':28s} {'ID':42s} {'dur':>4s} {'US$/take':>9s} {'takes':>6s} {'subtotal':>9s}")
    total = 0.0
    for m in cfg["modelos"]:
        meus = [i for i in itens if i["modelo"] is m]
        pendentes = [i for i in meus if not i["pronto"]]
        sub = sum(i["custo"] for i in pendentes)
        total += sub
        cache = f" ({len(meus) - len(pendentes)} em cache)" if len(pendentes) < len(meus) else ""
        print(f"{m['rotulo']:28s} {m['id']:42s} {meus[0]['duracao']:>3d}s {meus[0]['custo']:>9.3f} "
              f"{len(pendentes):>6d} {sub:>9.2f}{cache}")
        extras = {k: v for k, v in m["params"].items()}
        print(f"{'':28s} params: duration={meus[0]['duracao']}, {extras}")
    print(f"\nTotal estimado a gastar agora: US$ {total:.2f}  (teto: US$ {cfg['teto_usd']:.2f})")
    return total


# ---------------------------------------------------------------- geração (WaveSpeed)

def gerar(item: dict, url_imagem: str, prompt: str, cfg: dict, chave: str) -> dict:
    """Submete, faz polling com timeout e baixa o mp4. Nunca levanta: devolve a linha do relatório."""
    import httpx

    m, take = item["modelo"], item["take"]
    linha = {"modelo": m["nome"], "id": m["id"], "take": take, "duracao_pedida_s": item["duracao"],
             "duracao_s": "", "resolucao": "", "custo_estimado_usd": item["custo"], "tempo_geracao_s": "",
             "status": "", "erro": ""}
    inicio = time.time()
    try:
        with httpx.Client(headers={"Authorization": f"Bearer {chave}"}, timeout=120, follow_redirects=True) as cli:
            corpo = {"prompt": prompt, "image": url_imagem, "duration": item["duracao"], **m["params"]}
            tarefa = chamar_wavespeed(cli, "POST", f"/{m['id']}", json=corpo)
            log(f"{m['nome']} take {take}: submetido (predição {tarefa['id']})")
            while True:
                estado = chamar_wavespeed(cli, "GET", f"/predictions/{tarefa['id']}/result")
                status = estado.get("status")
                if status == "completed":
                    break
                if status in ("failed", "cancelled", "timeout", "deleted"):
                    raise ErroVideo(200, f"{status}: {estado.get('error', '')}")
                if time.time() - inicio > cfg["espera_max_min"] * 60:
                    raise ErroVideo(200, f"ainda '{status}' depois de {cfg['espera_max_min']} min (timeout local)")
                time.sleep(cfg["consulta_s"])
            video = httpx.get(estado["outputs"][0], timeout=300, follow_redirects=True)
            video.raise_for_status()
        item["destino"].write_bytes(video.content)
        linha["status"] = "ok"
    except Exception as e:   # noqa: BLE001 - falha de um modelo não derruba os outros
        linha["status"], linha["erro"] = "falhou", f"{type(e).__name__}: {e}"[:300]
        log(f"{m['nome']} take {take}: FALHOU — {linha['erro']}")
    linha["tempo_geracao_s"] = round(time.time() - inicio, 1)
    if linha["status"] == "ok":
        log(f"{m['nome']} take {take}: ok em {linha['tempo_geracao_s']} s -> {item['destino'].name}")
    return linha


def medir(ffmpeg: str, linha: dict, arquivo: Path) -> None:
    if arquivo.exists():
        w, h = dimensoes(ffmpeg, arquivo)
        linha["duracao_s"] = round(duracao_midia(ffmpeg, arquivo), 2)
        linha["resolucao"] = f"{w}x{h}"


def tem_audio(ffmpeg: str, arquivo: Path) -> bool:
    ffprobe = str(Path(ffmpeg).with_name("ffprobe"))
    return bool(rodar([ffprobe, "-v", "error", "-select_streams", "a", "-show_entries", "stream=index", "-of",
                       "csv=p=0", str(arquivo)]).strip())


# ---------------------------------------------------------------- comparativos

def montar_comparativos(ffmpeg: str, cfg: dict, itens: list[dict]) -> None:
    prontos = [i for i in itens if i["destino"].exists()]
    if not prontos:
        log("nenhum clipe pronto: sem grade")
        return
    fonte = cfg["fonte_legenda"]
    dur = max(duracao_midia(ffmpeg, i["destino"]) for i in prontos)
    rotulo = lambda i: f"{i['modelo']['rotulo']} - take {i['take']}".replace(":", r"\:")
    # grade: até 4 colunas, sem som (8 vozes juntas não dão para julgar)
    cmd = [ffmpeg, "-y", "-loglevel", "error"]
    for i in prontos:
        cmd += ["-i", str(i["destino"])]
    filtros, cols = [], min(4, len(prontos))
    for k, i in enumerate(prontos):
        filtros.append(f"[{k}:v]fps=24,scale=360:640:force_original_aspect_ratio=decrease,pad=360:640:(ow-iw)/2:(oh-ih)/2,"
                       f"setsar=1,tpad=stop_mode=clone:stop_duration={dur:.2f},trim=duration={dur:.2f},"
                       f"drawtext=fontfile='{fonte}':text='{rotulo(i)}':x=(w-tw)/2:y=16:fontsize=18:fontcolor=white:"
                       f"box=1:boxcolor=black@0.6:boxborderw=6[v{k}]")
    layout = "|".join(f"{(k % cols) * 360}_{(k // cols) * 640}" for k in range(len(prontos)))
    entradas = "".join(f"[v{k}]" for k in range(len(prontos)))
    if len(prontos) > 1:
        filtros.append(f"{entradas}xstack=inputs={len(prontos)}:layout={layout}:fill=black[g]")
    else:
        filtros.append(f"{entradas}null[g]")
    rodar(cmd + ["-filter_complex", ";".join(filtros), "-map", "[g]", "-an", "-c:v", "libx264", "-crf", "20",
                 "-pix_fmt", "yuv420p", str(RESULTADOS / "grade.mp4")])
    # sequência com som: cada clipe em tela cheia com o nome, um depois do outro
    cmd = [ffmpeg, "-y", "-loglevel", "error"]
    filtros = []
    for k, i in enumerate(prontos):
        cmd += ["-i", str(i["destino"])]
        filtros.append(f"[{k}:v]fps=24,scale=720:1280:force_original_aspect_ratio=decrease,pad=720:1280:(ow-iw)/2:"
                       f"(oh-ih)/2,setsar=1,drawtext=fontfile='{fonte}':text='{rotulo(i)}':x=(w-tw)/2:y=40:"
                       f"fontsize=40:fontcolor=white:box=1:boxcolor=black@0.6:boxborderw=10[v{k}]")
    for k, i in enumerate(prontos):   # clipe sem áudio entra com silêncio do mesmo tamanho
        if tem_audio(ffmpeg, i["destino"]):
            filtros.append(f"[{k}:a]aresample=44100,aformat=channel_layouts=stereo[a{k}]")
        else:
            d = duracao_midia(ffmpeg, i["destino"])
            filtros.append(f"anullsrc=r=44100:cl=stereo,atrim=duration={d:.2f}[a{k}]")
    pares = "".join(f"[v{k}][a{k}]" for k in range(len(prontos)))
    filtros.append(f"{pares}concat=n={len(prontos)}:v=1:a=1[v][a]")
    rodar(cmd + ["-filter_complex", ";".join(filtros), "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-crf", "20",
                 "-pix_fmt", "yuv420p", "-c:a", "aac", str(RESULTADOS / "sequencia.mp4")])
    log(f"comparativos: grade.mp4 ({len(prontos)} clipes, sem som) e sequencia.mp4 (com som)")


def gravar_relatorio(linhas: list[dict]) -> None:
    campos = ["modelo", "id", "take", "duracao_pedida_s", "duracao_s", "resolucao", "custo_estimado_usd",
              "tempo_geracao_s", "status", "erro"]
    with (RESULTADOS / "relatorio.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=campos)
        w.writeheader()
        w.writerows(sorted(linhas, key=lambda l: (l["modelo"], l["take"])))


# ---------------------------------------------------------------- main

def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true", help="prepara e valida tudo e mostra o custo; não chama API")
    ap.add_argument("--sim", action="store_true", help="não pergunta antes de gastar (o teto continua valendo)")
    ap.add_argument("--drive", action="store_true", help="copia resultados/ para a pasta 'drive' do config no fim")
    args = ap.parse_args()

    import os

    carregar_env()

    cfg = carregar_config()
    ffmpeg = achar_ffmpeg()
    if not ffmpeg:
        print("ffmpeg não encontrado.", file=sys.stderr)
        return 1
    imagem = preparar_imagem(ffmpeg, cfg)
    erros = validar(ffmpeg, cfg, imagem)
    w, h = dimensoes(ffmpeg, imagem)
    print(f"Imagem de entrada: {(AQUI / cfg['imagem']).resolve().name} -> {imagem.relative_to(AQUI)} "
          f"({w}x{h}, {'9:16 ok' if w * 16 == h * 9 else 'NÃO é 9:16'}, {imagem.stat().st_size / 1e3:.0f} kB)")
    chave = os.environ.get("WAVESPEED_API_KEY", "")
    print(f"WAVESPEED_API_KEY: {'presente' if chave else 'AUSENTE'} em historias/.env")
    if not chave and not args.dry_run:
        erros.append("falta WAVESPEED_API_KEY em historias/.env")
    prompt = montar_prompt(cfg)
    itens = plano(cfg)
    total = imprimir_estimativa(cfg, itens, prompt)
    if total > cfg["teto_usd"]:
        erros.append(f"estimativa US$ {total:.2f} passa do teto de US$ {cfg['teto_usd']:.2f}: parei")
    for e in erros:
        print(f"ERRO: {e}")
    if erros:
        return 1
    if args.dry_run:
        print("\nDry-run ok: nada foi enviado nem gerado.")
        return 0

    pendentes = [i for i in itens if not i["pronto"]]
    if pendentes and not args.sim:
        if input(f"Gastar ~US$ {total:.2f} em {len(pendentes)} vídeos na WaveSpeed? [s/N] ").strip().lower() != "s":
            print("Cancelado; nada foi gasto.")
            return 0
    log(f"início: {len(pendentes)} tentativas a gerar, US$ {total:.2f} estimados")
    linhas = []
    for i in itens:   # cache: o que já existe entra no relatório sem gerar de novo
        if i["pronto"]:
            linhas.append({"modelo": i["modelo"]["nome"], "id": i["modelo"]["id"], "take": i["take"],
                           "duracao_pedida_s": i["duracao"], "duracao_s": "", "resolucao": "",
                           "custo_estimado_usd": 0, "tempo_geracao_s": "", "status": "cache", "erro": ""})
    if pendentes:
        import httpx

        with httpx.Client(headers={"Authorization": f"Bearer {chave}"}, timeout=120) as cli:
            envio = chamar_wavespeed(cli, "POST", "/media/upload/binary",
                                     files={"file": (imagem.name, imagem.read_bytes(), "image/jpeg")})
        log(f"imagem enviada: {envio['download_url']}")
        with ThreadPoolExecutor(max_workers=4) as pool:
            linhas += list(pool.map(lambda i: gerar(i, envio["download_url"], prompt, cfg, chave), pendentes))
    for linha in linhas:
        medir(ffmpeg, linha, RESULTADOS / f"{linha['modelo']}_take{linha['take']}.mp4")
    gravar_relatorio(linhas)
    montar_comparativos(ffmpeg, cfg, itens)
    ok = sum(l["status"] in ("ok", "cache") for l in linhas)
    gasto = sum(l["custo_estimado_usd"] for l in linhas if l["status"] == "ok")
    log(f"fim: {ok}/{len(linhas)} clipes prontos; custo estimado do que foi gerado: US$ {gasto:.2f}")
    if args.drive:
        destino = Path(os.path.expanduser(cfg["drive"])) / datetime.now().strftime("%Y-%m-%d_%H%M")
        shutil.copytree(RESULTADOS, destino, dirs_exist_ok=False)
        log(f"copiado para o Drive: {destino}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
