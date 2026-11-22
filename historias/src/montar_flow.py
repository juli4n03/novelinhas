"""
Modo flow: monta o vídeo de cada parte com os clipes gerados à mão no Google Flow (voz, boca e som já inclusos).

Lê flow/tomadas.json (plano_flow.py) e flow/clipes/p{parte}_t{NN}.mp4, na ordem das tomadas. Em cada clipe corta o
silêncio antes da primeira fala e o que sobra depois da última (margens no bloco flow: do config.yaml); a cartela de
passagem de tempo (cartela_antes) vira uma tela antes da tomada; a trilha por clima entra por baixo com ducking;
tudo sai normalizado em -14 LUFS com limitador e a cartela final congela o último quadro. Não chama API nenhuma.

Uso:
    python src/montar_flow.py --pasta output/<data>-<slug> --dry-run      # lista tomadas, cortes e durações
    python src/montar_flow.py --pasta output/<data>-<slug>                # monta video/parte_N.mp4 (1080x1920)
    python src/montar_flow.py --pasta ... --clipe 1:3=~/Downloads/x.mp4   # tomada 3 da Parte 1 com outro nome
    python src/montar_flow.py --pasta ... --partes 1 --sobrescrever

Tomada faltando: AVISO com a lista e a parte não é montada (sem buraco no vídeo).
"""

import argparse
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from config import ler_config
from gerar_roteiro import ultima_historia
from montar_video import (
    ALTURA, CARTELA_CTA, CLIMA_POR_BLOCO, DUR_CARTELA, ESTEREO, FECHAMENTO, FPS, INSTALAR_FFMPEG, LARGURA, LUFS_ALVO,
    MIN_DURACAO_VIDEO, PICO_REAL, RELEASE_DUCKING, SFX, VOLUME_IMPACTO, VOLUME_TRILHA_DIALOGO, achar_ffmpeg,
    duracao_midia, estilo_ass, garantir_sfx, ler_itens, rodar, tempo_ass, BIBLE, RAIZ,
)

# 720x1280 do Flow -> 1080x1920; outro formato é ampliado até cobrir e cortado no centro (nunca barra preta)
ESCALA = (f"scale={LARGURA}:{ALTURA}:force_original_aspect_ratio=increase:flags=lanczos,"
          f"crop={LARGURA}:{ALTURA},setsar=1,fps={FPS},format=yuv420p")
VIDEO_TMP = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-pix_fmt", "yuv420p", "-r", str(FPS)]
AUDIO_TMP = ["-c:a", "pcm_s16le", "-ar", "44100", "-ac", "2"]


# ---------------------------------------------------------------- silêncio

def ler_silencios(log: str) -> list[tuple[float, float | None]]:
    """Trechos (início, fim) do filtro silencedetect; fim None quando o silêncio vai até o fim do arquivo."""
    trechos = []
    for m in re.finditer(r"silence_(start|end): (-?[\d.]+)", log):
        t = max(float(m.group(2)), 0.0)
        if m.group(1) == "start":
            trechos.append([t, None])
        elif trechos and trechos[-1][1] is None:
            trechos[-1][1] = t
    return [(a, b) for a, b in trechos]


def juntar_silencios(silencios: list[tuple[float, float | None]], vao: float = 0.15) -> list[tuple[float, float | None]]:
    """Silêncios separados por um estalo de menos de `vao` segundos viram um só."""
    juntos: list[tuple[float, float | None]] = []
    for ini, fim in silencios:
        if juntos and juntos[-1][1] is not None and ini - juntos[-1][1] < vao:
            juntos[-1] = (juntos[-1][0], fim)
        else:
            juntos.append((ini, fim))
    return juntos


def trecho_de_fala(silencios: list[tuple[float, float | None]], dur: float, cfg: dict) -> tuple[float, float, bool]:
    """(início, fim, achou_fala) do corte: da 1ª fala menos a margem até a última fala mais a margem. Som curto
    (até `ruido_ponta_s`) colado no começo ou no fim do clipe conta como silêncio."""
    ponta = cfg.get("ruido_ponta_s", 0.35)
    silencios = juntar_silencios(silencios)
    fala_ini, fala_fim = 0.0, dur
    if silencios and silencios[0][0] <= ponta:
        if silencios[0][1] is None or silencios[0][1] >= dur - ponta:
            return 0.0, dur, False          # clipe todo em silêncio
        fala_ini = silencios[0][1]
    if silencios and (silencios[-1][1] is None or silencios[-1][1] >= dur - ponta) and silencios[-1][0] > fala_ini:
        fala_fim = silencios[-1][0]
    ini = max(fala_ini - cfg["margem_inicio_s"], 0.0)
    fim = min(fala_fim + cfg["margem_fim_s"], dur)
    return round(ini, 3), round(fim, 3), True


def detectar_fala(ffmpeg: str, clipe: Path, cfg: dict) -> tuple[float, float, float, bool]:
    """Só decodifica o áudio (leve): (duração do clipe, início do corte, fim do corte, achou fala)."""
    dur = duracao_midia(ffmpeg, clipe)
    if not tem_audio(ffmpeg, clipe):
        return dur, 0.0, dur, False         # clipe sem áudio
    r = subprocess.run([ffmpeg, "-hide_banner", "-nostats", "-i", str(clipe), "-vn", "-af",
                        f"silencedetect=noise={cfg['limiar_silencio_db']}dB:d={cfg['silencio_min_s']}", "-f", "null", "-"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    return (dur, *trecho_de_fala(ler_silencios(r.stderr), dur, cfg))


# ---------------------------------------------------------------- plano

def ler_extras(valores: list[str] | None) -> dict[tuple[int, int], Path]:
    """--clipe P:T=arquivo -> {(P, T): Path}; só assim um .mp4 com outro nome entra."""
    extras = {}
    for v in valores or []:
        m = re.fullmatch(r"(\d+):(\d+)=(.+)", v)
        if not m:
            raise SystemExit(f"--clipe '{v}': use PARTE:TOMADA=arquivo.mp4 (ex.: 1:3=~/Downloads/clipe.mp4)")
        extras[(int(m.group(1)), int(m.group(2)))] = Path(m.group(3)).expanduser().resolve()
    return extras


def clipes_da_parte(tomadas: list[dict], flow_dir: Path, extras: dict) -> tuple[list[dict], list[str]]:
    """Tomadas da parte em ordem, cada uma com `clipe` (Path); e a lista das que faltam."""
    itens, faltam = [], []
    for t in sorted(tomadas, key=lambda t: t["tomada"]):
        arq = extras.get((t["parte"], t["tomada"])) or flow_dir / t["arquivo"]
        if arq.exists():
            itens.append({**t, "clipe": arq})
        else:
            faltam.append(f"P{t['parte']} T{t['tomada']:02d} ({t['arquivo']})")
    return itens, faltam


def linha_do_tempo(itens: list[dict], blocos: dict[int, str], cfg: dict, minimo: float) -> tuple[list[dict], float]:
    """Segmentos em ordem (cartela, tomada e cartela final) com início, fim e clima da trilha."""
    segs, t = [], 0.0
    for it in itens:
        clima = CLIMA_POR_BLOCO.get(blocos.get(it["cenas"][0], "escalada"), "tristeza")
        if it.get("cartela_antes"):
            d = cfg["dur_cartela_s"]
            segs.append({"tipo": "cartela", "texto": it["cartela_antes"], "clipe": it["clipe"], "ponto": it["ini"],
                         "inicio": t, "fim": t + d, "clima": clima})
            t += d
        d = it["fim"] - it["ini"]
        segs.append({"tipo": "tomada", "tomada": it["tomada"], "clipe": it["clipe"], "ini": it["ini"], "fim_clipe": it["fim"],
                     "inicio": t, "fim": t + d, "clima": clima})
        t += d
    d = max(DUR_CARTELA, minimo - t)
    ultimo = segs[-1]
    segs.append({"tipo": "final", "clipe": ultimo["clipe"], "ponto": max(ultimo.get("fim_clipe", 0.1) - 0.1, 0.0),
                 "inicio": t, "fim": t + d, "clima": ultimo["clima"]})
    return segs, t + d


def climas(segs: list[dict]) -> list[tuple[str, float, float]]:
    trechos = []
    for s in segs:
        if trechos and trechos[-1][0] == s["clima"]:
            trechos[-1] = (s["clima"], trechos[-1][1], s["fim"])
        else:
            trechos.append((s["clima"], s["inicio"], s["fim"]))
    return trechos


# ---------------------------------------------------------------- render

def render_tomada(ffmpeg: str, s: dict, destino: Path) -> None:
    dur = s["fim_clipe"] - s["ini"]
    # sem áudio no clipe, entra silêncio (o concat precisa de áudio em todo segmento)
    audio = (f"[0:a]{ESTEREO},apad[a]" if tem_audio(ffmpeg, s["clipe"]) else "[1:a]anull[a]")
    rodar([ffmpeg, "-y", "-loglevel", "error", "-ss", f"{s['ini']:.3f}", "-t", f"{dur:.3f}", "-i", str(s["clipe"]),
           "-f", "lavfi", "-t", f"{dur:.3f}", "-i", "anullsrc=r=44100:cl=stereo",
           "-filter_complex", f"[0:v]{ESCALA}[v];{audio}",
           "-map", "[v]", "-map", "[a]", "-t", f"{dur:.3f}", *VIDEO_TMP, *AUDIO_TMP, str(destino)])


def render_parado(ffmpeg: str, clipe: Path, ponto: float, dur: float, efeito: str, destino: Path) -> None:
    """Um quadro do clipe parado por `dur` segundos, com silêncio (cartela de tempo e cartela final)."""
    quadro = destino.with_suffix(".png")
    rodar([ffmpeg, "-y", "-loglevel", "error", "-ss", f"{ponto:.3f}", "-i", str(clipe), "-frames:v", "1",
           "-vf", ESCALA, str(quadro)])
    rodar([ffmpeg, "-y", "-loglevel", "error", "-loop", "1", "-framerate", str(FPS), "-t", f"{dur:.3f}", "-i", str(quadro),
           "-f", "lavfi", "-t", f"{dur:.3f}", "-i", "anullsrc=r=44100:cl=stereo",
           "-vf", f"{efeito},format=yuv420p", "-t", f"{dur:.3f}", *VIDEO_TMP, *AUDIO_TMP, str(destino)])


def tem_audio(ffmpeg: str, arq: Path) -> bool:
    ffprobe = str(Path(ffmpeg).with_name("ffprobe.exe" if ffmpeg.endswith(".exe") else "ffprobe"))
    return bool(rodar([ffprobe, "-v", "error", "-select_streams", "a", "-show_entries", "stream=index", "-of", "csv=p=0",
                       str(arq)]).strip())


def legendas_cartelas(segs: list[dict], titulo: str, sub: str) -> str:
    linhas = []
    for s in segs:
        if s["tipo"] == "cartela":
            linhas.append(f"Dialogue: 1,{tempo_ass(s['inicio'])},{tempo_ass(s['fim'])},CartelaSub,,0,0,0,,"
                          f"{{\\fad(150,150)\\fscx130\\fscy130\\pos({LARGURA // 2},{ALTURA // 2})}}{s['texto'].upper()}")
        elif s["tipo"] == "final":
            linhas.append(f"Dialogue: 1,{tempo_ass(s['inicio'])},{tempo_ass(s['fim'])},Cartela,,0,0,0,,"
                          f"{{\\fad(120,0)\\fscx140\\fscy140\\t(0,250,\\fscx100\\fscy100)}}{titulo}")
            if sub:
                linhas.append(f"Dialogue: 1,{tempo_ass(s['inicio'] + 0.3)},{tempo_ass(s['fim'])},CartelaSub,,0,0,0,,"
                              f"{{\\fad(150,0)\\pos({LARGURA // 2},{ALTURA // 2 + 150})}}{sub}")
    return estilo_ass() + "\n".join(linhas) + "\n"


def montar_parte(ffmpeg: str, segs: list[dict], total: float, trilhas: dict[str, Path], titulo: str, sub: str,
                 saida: Path) -> list[str]:
    avisos = []
    with tempfile.TemporaryDirectory(prefix="montar_flow_") as tmp:
        tmp = Path(tmp)
        lista = []
        for k, s in enumerate(segs):
            arq = tmp / f"seg_{k:03d}.mkv"
            if s["tipo"] == "tomada":
                render_tomada(ffmpeg, s, arq)
            elif s["tipo"] == "cartela":   # o 1º quadro da tomada seguinte, escuro e desfocado, sob o texto
                render_parado(ffmpeg, s["clipe"], s["ponto"], s["fim"] - s["inicio"],
                              "eq=brightness=-0.25:saturation=0.6,boxblur=14", arq)
            else:                         # cartela final: último quadro congelado em preto e branco
                render_parado(ffmpeg, s["clipe"], s["ponto"], s["fim"] - s["inicio"], "hue=s=0", arq)
            lista.append(f"file '{arq.name}'")
        (tmp / "lista.txt").write_text("\n".join(lista) + "\n", encoding="utf-8")
        rodar([ffmpeg, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", "lista.txt", "-c", "copy",
               "junto.mkv"], cwd=tmp)
        (tmp / "cartelas.ass").write_text(legendas_cartelas(segs, titulo, sub), encoding="utf-8")

        # Duas passadas: com vídeo (cartelas) e esta mistura de áudio no mesmo comando o ffmpeg 9 travou de vez
        # (0% de CPU, 2h30 parado) na Parte 1 real; só o áudio leva segundos, e o vídeo depois só copia o áudio pronto.
        # 1) áudio: o do clipe (voz + ambiente do Flow) + trilha por clima com ducking + impacto na cartela final
        cmd = [ffmpeg, "-y", "-loglevel", "error", "-i", "junto.mkv"]
        grafo = [f"[0:a]{ESTEREO},apad,atrim=0:{total:.3f}[voz_];[voz_]asplit=2[voz][voz_sc]"]
        idx, musicas = 1, []
        trechos = climas(segs)
        for j, (clima, ini, fim) in enumerate(trechos):
            trilha = trilhas.get(clima)
            if not trilha:
                continue
            fim = total if j == len(trechos) - 1 else fim
            a, b = max(ini - 1.0, 0), min(fim + 1.0, total)   # troca de clima com 2 s de cruzamento
            fade_saida = 1.5 if fim >= total else 2.0
            cmd += ["-i", str(trilha)]
            grafo.append(f"[{idx}:a]{ESTEREO},atrim={a:.3f}:{b:.3f},asetpts=PTS-STARTPTS,afade=t=in:d=2,"
                         f"afade=t=out:st={max(b - a - fade_saida, 0):.3f}:d={fade_saida},adelay={int(a * 1000)}:all=1[m{j}]")
            musicas.append(f"[m{j}]")
            idx += 1
        sons = ["[voz]"]
        if musicas:
            grafo.append(f"{''.join(musicas)}amix=inputs={len(musicas)}:normalize=0,volume={VOLUME_TRILHA_DIALOGO}[mus];"
                         f"[mus][voz_sc]sidechaincompress=threshold=0.02:ratio=6:attack=30:release={RELEASE_DUCKING}[trilha]")
            sons.append("[trilha]")
        else:
            grafo.append("[voz_sc]anullsink")
            avisos.append("sem trilha (rode src/gerar_trilhas.py)")
        if (SFX / "impacto.wav").exists():
            cmd += ["-i", str(SFX / "impacto.wav")]
            grafo.append(f"[{idx}:a]{ESTEREO},volume={VOLUME_IMPACTO},adelay={int(segs[-1]['inicio'] * 1000)}:all=1[imp]")
            sons.append("[imp]")
        grafo.append(f"{''.join(sons)}amix=inputs={len(sons)}:duration=first:normalize=0,"
                     f"loudnorm=I={LUFS_ALVO}:TP={PICO_REAL}:LRA=11,aresample=176400,"
                     f"alimiter=limit={10 ** ((PICO_REAL - 0.5) / 20):.4f}:attack=1:release=60:level=false,"
                     f"aresample=44100[a]")
        (tmp / "grafo.txt").write_text(";\n".join(grafo), encoding="utf-8")
        rodar(cmd + ["-/filter_complex", "grafo.txt", "-map", "[a]", "-c:a", "aac", "-b:a", "192k", "-t", f"{total:.3f}",
                     "mistura.m4a"], cwd=tmp)
        # 2) vídeo com as cartelas + o áudio pronto
        rodar([ffmpeg, "-y", "-loglevel", "error", "-i", "junto.mkv", "-i", "mistura.m4a", "-vf", "subtitles=cartelas.ass",
               "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
               "-r", str(FPS), "-c:a", "copy", "-t", f"{total:.3f}", "-movflags", "+faststart", str(saida.resolve())],
              cwd=tmp)
    return avisos


# ---------------------------------------------------------------- main

def textos_post(destino: Path, parte: dict, total_partes: int) -> None:
    """Mesmo texto do montar_video: legenda + pergunta + hashtags; pergunta (e fechamento na última) no fixado."""
    hashtags = " ".join(f"#{h.lstrip('#')}" for h in parte.get("hashtags", []))
    pergunta = parte.get("pergunta_engajamento", "").strip()
    (destino / f"post_parte_{parte['numero']}.txt").write_text(
        f"{parte.get('legenda_post', '')}\n\n{pergunta}\n\n{hashtags}\n", encoding="utf-8")
    fixado = pergunta if parte["numero"] < total_partes else f"{pergunta} {FECHAMENTO}".strip()
    (destino / f"comentario_fixado_parte_{parte['numero']}.txt").write_text(fixado + "\n", encoding="utf-8")


def main(argv: list[str] | None = None, minimo: float = MIN_DURACAO_VIDEO) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pasta", type=Path, help="pasta da história em output/ (padrão: a mais recente)")
    ap.add_argument("--partes", type=int, nargs="+", help="só estas partes (padrão: todas)")
    ap.add_argument("--clipe", action="append", metavar="P:T=ARQUIVO",
                    help="usa este .mp4 na tomada T da parte P (para clipe salvo com outro nome); repetível")
    ap.add_argument("--saida", default="video", help="pasta do vídeo final (padrão: video)")
    ap.add_argument("--sobrescrever", action="store_true", help="refaz vídeos que já existem")
    ap.add_argument("--dry-run", action="store_true", help="lista o que montaria e as durações; não renderiza")
    args = ap.parse_args(argv)

    ffmpeg = achar_ffmpeg()
    if not ffmpeg:
        print(INSTALAR_FFMPEG, file=sys.stderr)
        return 1
    pasta = args.pasta.resolve() if args.pasta else ultima_historia()
    flow_dir = pasta / "flow" if pasta else None
    if not flow_dir or not (flow_dir / "tomadas.json").exists():
        print("Falta flow/tomadas.json (rode src/plano_flow.py antes).", file=sys.stderr)
        return 1
    cfg = ler_config()["flow"]
    roteiro = json.loads((pasta / "roteiro.json").read_text(encoding="utf-8"))
    tomadas = json.loads((flow_dir / "tomadas.json").read_text(encoding="utf-8"))["tomadas"]
    extras = ler_extras(args.clipe)
    trilhas = {k: RAIZ / "assets" / "trilha" / f"{k}.mp3" for k in ler_itens(BIBLE.read_text(encoding="utf-8"), "Trilhas")}
    trilhas = {k: v for k, v in trilhas.items() if v.exists()}
    destino = pasta / args.saida
    total_partes = len(roteiro["partes"])
    avisos = []
    print(f"História: {pasta.name} | {len(tomadas)} tomadas no plano")
    for parte in roteiro["partes"]:
        n = parte["numero"]
        if args.partes and n not in args.partes:
            continue
        itens, faltam = clipes_da_parte([t for t in tomadas if t["parte"] == n], flow_dir, extras)
        if faltam:
            avisos.append(f"Parte {n} não montada: faltam {len(faltam)} tomada(s): {', '.join(faltam)}")
            continue
        if not itens:
            continue
        for it in itens:
            it["dur_clipe"], it["ini"], it["fim"], achou = detectar_fala(ffmpeg, it["clipe"], cfg)
            if not achou:
                avisos.append(f"Parte {n} tomada {it['tomada']:02d}: não achei fala no áudio; entra o clipe inteiro")
        blocos = {i: c.get("bloco", "escalada") for i, c in enumerate(parte["cenas"], start=1)}
        segs, total = linha_do_tempo(itens, blocos, cfg, minimo)
        sub_cta = CARTELA_CTA.get(roteiro.get("cta") or "A", CARTELA_CTA["A"]).format(proxima=n + 1)
        titulo, sub = ("CONTINUA...", sub_cta) if n < total_partes else ("FIM", "COMENTA O QUE VOCÊ FARIA")
        print(f"Parte {n}: {len(itens)} tomadas -> {total:.1f} s")
        for s in segs:
            if s["tipo"] == "tomada":
                it = next(i for i in itens if i["tomada"] == s["tomada"])
                print(f"  {s['inicio']:6.1f}s  T{s['tomada']:02d} {it['clipe'].name:16s} clipe {it['dur_clipe']:4.1f}s "
                      f"-> corte {s['ini']:.2f}-{s['fim_clipe']:.2f}s ({s['fim'] - s['inicio']:.1f}s)  {s['clima']}")
            elif s["tipo"] == "cartela":
                print(f"  {s['inicio']:6.1f}s  cartela '{s['texto']}' ({s['fim'] - s['inicio']:.1f}s)")
            else:
                print(f"  {s['inicio']:6.1f}s  cartela final '{titulo}' ({s['fim'] - s['inicio']:.1f}s)")
        if args.dry_run:
            continue
        destino.mkdir(exist_ok=True)
        saida = destino / f"parte_{n}.mp4"
        if saida.exists() and not args.sobrescrever:
            avisos.append(f"Parte {n}: {saida.name} já existe em {args.saida}/ (use --sobrescrever ou --saida)")
            continue
        garantir_sfx(ffmpeg)
        avisos += [f"Parte {n}: {a}" for a in montar_parte(ffmpeg, segs, total, trilhas, titulo, sub, saida)]
        textos_post(destino, parte, total_partes)
        print(f"  -> {pasta.name}/{args.saida}/{saida.name}")
    if args.dry_run:
        print("Dry-run: nada foi renderizado.")
    for a in avisos:
        print(f"  AVISO: {a}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
