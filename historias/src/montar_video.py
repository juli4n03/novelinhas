"""
Etapa 4 da esteira: monta o vídeo 9:16 de cada parte (Ken Burns + narração + legendas + trilha opcional).

Lê o que as etapas anteriores deixaram na pasta da história:
    roteiro.json           -> bloco de cada cena (escolhe o movimento de câmera)
    voz/parte_N.mp3        -> narração
    voz/tempos.json        -> quando cada imagem entra e sai, e o tempo de cada palavra (legendas)
    imagens/parte_N/cena_XX.*

Uso:
    python src/montar_video.py                                   # história mais recente
    python src/montar_video.py --pasta output/<data>-<slug> --partes 1
    python src/montar_video.py --trilha assets/trilha/minha.mp3  # música de fundo baixinha
    python src/montar_video.py --dry-run                         # mostra as tomadas sem renderizar

Saída:
    video/parte_N.mp4      -> 1080x1920, 30 fps, H.264 + AAC, pronto para postar
    video/parte_N.ass      -> legendas (dá para corrigir à mão e remontar)
"""

import argparse
import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from gerar_roteiro import RAIZ, ultima_historia

LARGURA, ALTURA, FPS = 1080, 1920, 30
# TikTok só monetiza vídeo com 1 minuto ou mais: parte curta segura a última imagem (áudio com silêncio).
MIN_DURACAO_VIDEO = 61.0
ESCALA_KB = 2   # renderiza o zoom numa imagem 2x maior: sem isso o zoompan treme
VOLUME_TRILHA = 0.12
PALAVRAS_POR_LEGENDA = 4
PAUSA_QUEBRA = 0.35   # silêncio (s) entre palavras que força nova legenda
# Legenda não termina nessas palavras ("NO CHÃO DA" / "COZINHA"): elas passam para a legenda seguinte.
FRACAS = set("a o as os um uma de da do das dos em no na nos nas e que meu minha meus minhas seu sua "
             "pra para com por ao à se me te lhe nem mas ou".split())

# Movimento por bloco (tabela "Direção de câmera" da bíblia). z = zoom; p = progresso 0..1 da tomada.
MOVIMENTO = {
    "hook":        {"z": "1+0.20*p",               "x": "centro"},
    "contexto":    {"z": "1.12",                   "x": "pan"},
    "escalada":    {"z": "1+0.10*p",               "x": "centro"},
    "virada":      {"z": "1+0.15*p",               "x": "centro"},
    "cliffhanger": {"z": "1+0.12*min(1,p/0.4)",    "x": "centro"},
    "desfecho":    {"z": "1.15-0.15*p",            "x": "centro"},
    # Cliffhanger + CTA ficam sobre a imagem da última cena: corta para um enquadramento mais fechado
    # da mesma imagem (punch-in), senão a tomada final passa de 15s parada.
    "punch":       {"z": "1.25+0.10*min(1,p/0.4)", "x": "centro"},
    "punch_final": {"z": "1.30-0.15*p",            "x": "centro"},
}
FINAIS = {"cliffhanger", "cta", "pergunta", "fechamento"}

ESTILO_ASS = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {LARGURA}
PlayResY: {ALTURA}
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Legenda,Arial,92,&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,7,2,2,150,150,560,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def achar_ffmpeg() -> str | None:
    """PATH, variável FFMPEG ou a pasta do winget (o PATH de terminais abertos antes da instalação não muda)."""
    candidatos = [os.environ.get("FFMPEG"), shutil.which("ffmpeg")]
    local = os.environ.get("LOCALAPPDATA", "")
    candidatos.append(os.path.join(local, "Microsoft", "WinGet", "Links", "ffmpeg.exe"))
    candidatos += sorted(glob.glob(os.path.join(local, "Microsoft", "WinGet", "Packages", "Gyan.FFmpeg*", "*", "bin", "ffmpeg.exe")))
    return next((c for c in candidatos if c and os.path.isfile(c)), None)


def tomadas(roteiro_parte: dict, tempos_parte: dict) -> list[dict]:
    """Junta segmentos seguidos que usam a mesma imagem numa tomada só.

    Exceção: o cliffhanger abre uma tomada nova (punch-in) mesmo sendo a mesma imagem.
    """
    blocos = {i: c.get("bloco", "escalada") for i, c in enumerate(roteiro_parte["cenas"], start=1)}
    blocos[0] = "hook"
    lista = []
    for s in tempos_parte["segmentos"]:
        bloco = blocos.get(s["cena"], "escalada")
        final = s["tipo"] in FINAIS
        if final:
            bloco = "punch_final" if bloco == "desfecho" else "punch"
        if lista and lista[-1]["cena"] == s["cena"] and lista[-1]["final"] == final:
            lista[-1]["fim"] = s["fim"]
        else:
            lista.append({"cena": s["cena"], "inicio": s["inicio"], "fim": s["fim"], "bloco": bloco, "final": final})
    return lista


def filtro_ken_burns(bloco: str, frames: int) -> str:
    mov = MOVIMENTO.get(bloco, MOVIMENTO["escalada"])
    p = f"(on/{max(frames - 1, 1)})"
    z = mov["z"].replace("p", p)
    x = f"(iw-iw/zoom)*{p}" if mov["x"] == "pan" else "iw/2-(iw/zoom/2)"
    w, h = LARGURA * ESCALA_KB, ALTURA * ESCALA_KB
    return (f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},"
            f"zoompan=z='{z}':x='{x}':y='ih/2-(ih/zoom/2)':d={frames}:s={LARGURA}x{ALTURA}:fps={FPS},"
            f"setsar=1,format=yuv420p")


def tempo_ass(t: float) -> str:
    cs = int(round(t * 100))
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def agrupar(palavras: list[dict]) -> list[list[dict]]:
    """Até 4 palavras por legenda; quebra em pausa longa; não termina em palavra fraca; sem palavra órfã no fim."""
    grupos, atual = [], []
    for w in palavras:
        pausa = bool(atual) and w["inicio"] - atual[-1]["fim"] > PAUSA_QUEBRA
        if atual and (len(atual) == PALAVRAS_POR_LEGENDA or pausa):
            sobra = []
            while not pausa and len(atual) > 1 and atual[-1]["texto"].lower() in FRACAS:
                sobra.insert(0, atual.pop())
            grupos.append(atual)
            atual = sobra
        atual.append(w)
    if atual:
        colado = grupos and atual[0]["inicio"] - grupos[-1][-1]["fim"] <= PAUSA_QUEBRA
        if len(atual) == 1 and colado and len(grupos[-1]) <= PALAVRAS_POR_LEGENDA:
            grupos[-1] += atual
        else:
            grupos.append(atual)
    return grupos


def legendas_ass(tempos_parte: dict) -> str:
    """Legendas por grupo de palavras; cada segmento (frase do roteiro) começa uma legenda nova."""
    grupos = [g for s in tempos_parte["segmentos"] for g in agrupar(s["palavras"])]
    linhas = []
    for k, g in enumerate(grupos):
        inicio = g[0]["inicio"]
        # Fica na tela até a próxima legenda (sem piscar), mas no máximo 0,6s além da última palavra.
        fim = min(grupos[k + 1][0]["inicio"], g[-1]["fim"] + 0.6) if k + 1 < len(grupos) else g[-1]["fim"] + 0.6
        texto = " ".join(w["texto"] for w in g).upper()
        linhas.append(f"Dialogue: 0,{tempo_ass(inicio)},{tempo_ass(fim)},Legenda,,0,0,0,,{texto}")
    return ESTILO_ASS + "\n".join(linhas) + "\n"


def imagem_da_cena(pasta: Path, parte: int, cena: int) -> Path | None:
    return next(iter(sorted((pasta / "imagens" / f"parte_{parte}").glob(f"cena_{cena:02d}.*"))), None)


def rodar(cmd: list[str], cwd: Path | None = None) -> None:
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise RuntimeError(f"ffmpeg falhou ({r.returncode}):\n{r.stderr[-1500:]}")


def montar_parte(ffmpeg: str, pasta: Path, roteiro_parte: dict, tempos_parte: dict,
                 trilha: Path | None, destino: Path) -> list[str]:
    n = roteiro_parte["numero"]
    avisos = []
    lista = tomadas(roteiro_parte, tempos_parte)
    duracao = max(tempos_parte["duracao"], MIN_DURACAO_VIDEO)
    if tempos_parte["duracao"] < MIN_DURACAO_VIDEO:
        lista[-1]["fim"] = duracao
        avisos.append(f"Parte {n}: narração com {tempos_parte['duracao']:.1f}s; última imagem estendida até "
                      f"{duracao:.0f}s para passar de 1 minuto")
    with tempfile.TemporaryDirectory(prefix=f"montagem_p{n}_") as tmp:
        tmp = Path(tmp)
        clipes = []
        for k, t in enumerate(lista):
            img = imagem_da_cena(pasta, n, t["cena"])
            if img is None:
                raise RuntimeError(f"Parte {n}: falta imagens/parte_{n}/cena_{t['cena']:02d} (rode a etapa 2)")
            # Frames pela posição absoluta, para a soma das tomadas não escorregar em relação ao áudio.
            frames = round(t["fim"] * FPS) - round(t["inicio"] * FPS)
            clipe = tmp / f"tomada_{k:02d}.mp4"
            rodar([ffmpeg, "-y", "-loglevel", "error", "-i", str(img), "-vf", filtro_ken_burns(t["bloco"], frames),
                   "-frames:v", str(frames), "-c:v", "libx264", "-preset", "veryfast", "-crf", "14", str(clipe)])
            clipes.append(clipe)
        (tmp / "lista.txt").write_text("".join(f"file '{c.name}'\n" for c in clipes), encoding="utf-8")
        ass = destino / f"parte_{n}.ass"
        ass.write_text(legendas_ass(tempos_parte), encoding="utf-8")
        shutil.copy(ass, tmp / "legendas.ass")   # caminho relativo: o filtro subtitles não lida bem com "C:\"

        audio = pasta / "voz" / f"parte_{n}.mp3"
        cmd = [ffmpeg, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", "lista.txt", "-i", str(audio)]
        # apad completa a narração com silêncio quando a última imagem foi estendida; -t corta no tamanho certo.
        if trilha:
            cmd += ["-stream_loop", "-1", "-i", str(trilha), "-filter_complex",
                    f"[0:v]subtitles=legendas.ass[v];[1:a]apad[n];[2:a]volume={VOLUME_TRILHA}[t];"
                    f"[n][t]amix=inputs=2:duration=first:normalize=0[a]", "-map", "[v]", "-map", "[a]"]
        else:
            cmd += ["-filter_complex", "[0:v]subtitles=legendas.ass[v];[1:a]apad[a]", "-map", "[v]", "-map", "[a]"]
        saida = destino / f"parte_{n}.mp4"
        cmd += ["-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p", "-r", str(FPS),
                "-c:a", "aac", "-b:a", "192k", "-t", f"{duracao:.3f}", "-movflags", "+faststart", str(saida.resolve())]
        rodar(cmd, cwd=tmp)
    if not trilha:
        avisos.append(f"Parte {n}: sem trilha (passe --trilha ou ponha um .mp3 em assets/trilha/)")
    print(f"  Parte {n}: {len(lista)} tomadas, {duracao:.1f}s -> {saida.relative_to(RAIZ)}")
    return avisos


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pasta", type=Path, help="pasta da história em output/ (padrão: a mais recente)")
    ap.add_argument("--partes", type=int, nargs="+", help="só estas partes (padrão: todas)")
    ap.add_argument("--trilha", type=Path, help="mp3 de fundo (padrão: o primeiro de assets/trilha/, se houver)")
    ap.add_argument("--sobrescrever", action="store_true", help="refaz vídeos que já existem")
    ap.add_argument("--dry-run", action="store_true", help="mostra as tomadas e não renderiza")
    args = ap.parse_args()

    pasta = args.pasta.resolve() if args.pasta else ultima_historia()
    if pasta is None or not (pasta / "roteiro.json").exists():
        print("Nenhum roteiro.json encontrado (rode a etapa 1 ou passe --pasta).", file=sys.stderr)
        return 1
    if not (pasta / "voz" / "tempos.json").exists():
        print("Falta voz/tempos.json (rode a etapa 3: gerar_voz.py).", file=sys.stderr)
        return 1
    roteiro = json.loads((pasta / "roteiro.json").read_text(encoding="utf-8"))
    tempos = {p["numero"]: p for p in json.loads((pasta / "voz" / "tempos.json").read_text(encoding="utf-8"))["partes"]}
    trilha = args.trilha or next(iter(sorted((RAIZ / "assets" / "trilha").glob("*.mp3"))), None)
    partes = [p for p in roteiro["partes"] if not args.partes or p["numero"] in args.partes]
    print(f"História: {roteiro['titulo']}  ({pasta.name})")

    if args.dry_run:
        for p in partes:
            for t in tomadas(p, tempos[p["numero"]]):
                img = imagem_da_cena(pasta, p["numero"], t["cena"])
                print(f"  Parte {p['numero']} cena {t['cena']:02d} {t['bloco']:<11} {t['inicio']:6.2f}-{t['fim']:6.2f}s "
                      f"{'OK' if img else 'FALTA IMAGEM'}")
        return 0

    ffmpeg = achar_ffmpeg()
    if not ffmpeg:
        print("ffmpeg não encontrado. Instale com: winget install Gyan.FFmpeg (ou defina FFMPEG no ambiente).",
              file=sys.stderr)
        return 1
    destino = pasta / "video"
    destino.mkdir(exist_ok=True)
    avisos = []
    for p in partes:
        if (destino / f"parte_{p['numero']}.mp4").exists() and not args.sobrescrever:
            print(f"  Parte {p['numero']}: video/parte_{p['numero']}.mp4 já existe (use --sobrescrever)")
            continue
        try:
            avisos += montar_parte(ffmpeg, pasta, p, tempos[p["numero"]], trilha, destino)
        except RuntimeError as e:
            print(str(e), file=sys.stderr)
            return 1
        # Texto do post pronto para copiar: legenda + hashtags do roteiro.
        hashtags = " ".join(f"#{h.lstrip('#')}" for h in p["hashtags"])
        (destino / f"post_parte_{p['numero']}.txt").write_text(
            f"{p['legenda_post']}\n\n{hashtags}\n", encoding="utf-8")
    for a in avisos:
        print(f"  AVISO: {a}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
