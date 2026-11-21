"""
Orquestrador: roda a esteira inteira para uma história, etapa por etapa.

Ordem: roteiro -> voz -> imagens -> [animar | lipsync] -> vídeo -> relatório. A voz (grátis) vem antes das imagens
(pagas) para problemas de duração aparecerem antes de gastar. Animar (image-to-video, pago) só roda com --animar.
Com `modo_animacao: lipsync` no config.yaml, a etapa lipsync (boca sincronizada nas falas em cena, pago) entra no lugar
de animar: antes das imagens sai uma estimativa única (imagens + lip-sync) contra o teto, com uma só confirmação.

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

from config import ler_config
from gerar_roteiro import ARQUETIPOS, CTA, FORMATOS, RAIZ, TEMAS, ultima_historia

ETAPAS = ["roteiro", "voz", "imagens", "animar", "lipsync", "video"]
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
    modo = ler_config()["modo_animacao"]
    if modo == "flow":
        ap.error("config.yaml está em modo_animacao: flow; esse modo ainda não passa pelo run.py: gere o roteiro e "
                 "rode src/plano_flow.py (vídeo gerado à mão no Google Flow)")
    if modo == "lipsync" and args.animar:
        ap.error("config.yaml está em modo_animacao: lipsync; --animar é do modo atual (escolha um)")
    if modo == "lipsync" and args.formato != "dialogo":
        ap.error("o modo lipsync é do formato diálogo (cada fala com seu tipo)")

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
    sim = args.sim
    passos = {
        "voz": ("gerar_voz.py", alvo),
        "imagens": ("gerar_imagens.py", alvo),
        "lipsync": ("lipsync_cenas.py", alvo),
        "animar": ("animar_cenas.py", alvo + ["--modo", args.animar or "hibrido"]),
        "video": ("montar_video.py", alvo),
    }
    if not args.animar:
        etapas = [e for e in etapas if e != "animar"]
    if modo != "lipsync":
        etapas = [e for e in etapas if e != "lipsync"]
    for etapa in etapas:
        script, extra = passos[etapa]
        if (etapa == "voz" and (pasta / "voz" / "tempos.json").exists()):
            print(f"\n=== {script}: voz/ já existe, pulando")
            continue
        if etapa == "imagens" and "lipsync" in etapas and not sim:
            # estimativa única antes do primeiro gasto: imagens + lip-sync contra o teto do config.yaml
            r = rodar("lipsync_cenas.py", *alvo, "--dry-run")
            if r != 0:
                print("\nParado antes de gastar: " + ("o previsto passa do teto (config.yaml)." if r == 2
                      else "a estimativa do lip-sync falhou."), file=sys.stderr)
                return 1
            if input("\nGastar o previsto acima (imagens + lip-sync)? [s/N] ").strip().lower() != "s":
                print("Cancelado; nada foi gasto.")
                return 0
            sim = True
        if etapa in ("imagens", "animar", "lipsync") and sim:
            extra = extra + ["--sim"]
        if rodar(script, *extra) != 0:
            print(f"\nParou na etapa '{etapa}'. Corrija e rode de novo com --pasta {pasta.name}",
                  file=sys.stderr)
            return 1
    if "video" in etapas:
        rodar("relatorio_custos.py", *alvo)
    print(f"\nPronto até '{args.ate}': {pasta.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
