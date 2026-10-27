"""
Orquestrador: roda a esteira inteira para uma história, etapa por etapa.

Ordem: roteiro -> voz -> imagens -> [animar] -> vídeo. A voz (grátis) vem antes das imagens (pagas) para
problemas de duração aparecerem antes de gastar. Animar (image-to-video, pago) só roda com --animar.

Uso:
    python src/run.py --arquetipo segredo --ate voz              # só o que é grátis
    python src/run.py --arquetipo heranca --cta B                # tudo; pergunta antes de gastar com imagem
    python src/run.py --arquetipo sogra --sim                    # tudo, sem pergunta (gasto autorizado)
    python src/run.py --arquetipo sogra --formato dialogo --tema frutas --ate voz   # diálogo com frutas 3D
    python src/run.py --pasta output/<data>-<slug> --sim         # continua uma história já começada
    python src/run.py --pasta output/<data>-<slug> --animar hibrido --sim   # + clipes no hook, virada e final

Cada etapa é o próprio script (src/gerar_*.py, src/montar_video.py); o orquestrador só passa a pasta
adiante e para no primeiro erro. Etapas já feitas são puladas pelos próprios scripts.
"""

import argparse
import subprocess
import sys
from pathlib import Path

from gerar_roteiro import ARQUETIPOS, CTA, FORMATOS, RAIZ, TEMAS, ultima_historia

ETAPAS = ["roteiro", "voz", "imagens", "animar", "video"]
SRC = Path(__file__).resolve().parent


def rodar(script: str, *args: str) -> int:
    cmd = [sys.executable, str(SRC / script), *args]
    print(f"\n=== {script} {' '.join(args)}", flush=True)
    return subprocess.run(cmd, cwd=RAIZ).returncode


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--arquetipo", choices=ARQUETIPOS, help="gera um roteiro novo deste arquétipo")
    ap.add_argument("--cta", choices=CTA, default="A")
    ap.add_argument("--formato", choices=FORMATOS, default="dialogo")   # decisão do dono, 2026-10-26
    ap.add_argument("--tema", choices=TEMAS, default="realista")
    ap.add_argument("--pasta", type=Path, help="continua uma história existente (pula o roteiro)")
    ap.add_argument("--ate", choices=ETAPAS, default="video", help="última etapa a rodar")
    ap.add_argument("--animar", choices=["hibrido", "tudo"], help="anima cenas com image-to-video (pago; sem isto, Ken Burns)")
    ap.add_argument("--sim", action="store_true", help="autoriza o gasto com imagens (e clipes) sem perguntar")
    args = ap.parse_args()
    if bool(args.arquetipo) == bool(args.pasta):
        ap.error("use --arquetipo (história nova) ou --pasta (continuar uma existente)")

    etapas = ETAPAS[: ETAPAS.index(args.ate) + 1]
    if args.pasta:
        pasta = args.pasta.resolve()
        etapas = [e for e in etapas if e != "roteiro"]
    else:
        antes = ultima_historia()
        if rodar("gerar_roteiro.py", "--arquetipo", args.arquetipo, "--cta", args.cta,
                 "--formato", args.formato, "--tema", args.tema) != 0:
            return 1
        pasta = ultima_historia()
        if pasta is None or pasta == antes:
            print("Não achei a pasta do roteiro novo.", file=sys.stderr)
            return 1
        etapas = etapas[1:]

    alvo = ["--pasta", str(pasta)]
    passos = {
        "voz": ("gerar_voz.py", alvo),
        "imagens": ("gerar_imagens.py", alvo + (["--sim"] if args.sim else [])),
        "animar": ("animar_cenas.py", alvo + ["--modo", args.animar or "hibrido"] + (["--sim"] if args.sim else [])),
        "video": ("montar_video.py", alvo),
    }
    if not args.animar:
        etapas = [e for e in etapas if e != "animar"]
    for etapa in etapas:
        script, extra = passos[etapa]
        if (etapa == "voz" and (pasta / "voz" / "tempos.json").exists()):
            print(f"\n=== {script}: voz/ já existe, pulando")
            continue
        if rodar(script, *extra) != 0:
            print(f"\nParou na etapa '{etapa}'. Corrija e rode de novo com --pasta {pasta.name}",
                  file=sys.stderr)
            return 1
    print(f"\nPronto até '{args.ate}': {pasta.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
