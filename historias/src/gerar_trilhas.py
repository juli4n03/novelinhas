"""
Gera a biblioteca de trilhas instrumentais (uma vez), a partir da seção "Trilhas" da bíblia.

Cada clima vira assets/trilha/<id>.mp3; a montagem troca de clima conforme o bloco da cena.

Uso:
    python src/gerar_trilhas.py --dry-run      # o que falta e quanto custa
    python src/gerar_trilhas.py                # gera as que faltam (pergunta antes de gastar)
    python src/gerar_trilhas.py --sim

Custa dinheiro: Lyria não tem free tier. Usa GEMINI_API_KEY_IMAGEM (projeto com faturamento)
se existir. Trilhas que já existem nunca são refeitas; apague o arquivo para refazer.
"""

import argparse
import base64
import os
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

from gerar_roteiro import BIBLE, HTTP_INTERACTIONS, RAIZ, TENTATIVAS_API, codigo_http, erro_transitorio, ler_itens

PASTA = RAIZ / "assets" / "trilha"
MODELO = "lyria-3.5"
PRECO = 0.08   # US$ por música, página oficial de preços em 2026-10-23


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sim", action="store_true", help="não pergunta antes de gastar")
    ap.add_argument("--dry-run", action="store_true", help="não chama a API")
    args = ap.parse_args()

    load_dotenv(RAIZ / ".env")
    trilhas = ler_itens(BIBLE.read_text(encoding="utf-8"), "Trilhas")
    if not trilhas:
        print("bible.md sem seção 'Trilhas' no formato `id` esperado.", file=sys.stderr)
        return 1
    faltam = {k: v for k, v in trilhas.items() if not (PASTA / f"{k}.mp3").exists()}
    print(f"Trilhas: {len(trilhas)} na bíblia, {len(faltam)} a gerar -> US$ {len(faltam) * PRECO:.2f} ({MODELO})")
    for k, v in faltam.items():
        print(f"  {k}: {v[:90]}...")
    if args.dry_run or not faltam:
        return 0

    chave = os.environ.get("GEMINI_API_KEY_IMAGEM") or os.environ.get("GEMINI_API_KEY", "")
    if not chave or chave == "cole_sua_chave_aqui":
        print("Falta GEMINI_API_KEY_IMAGEM (ou GEMINI_API_KEY) no .env.", file=sys.stderr)
        return 1
    if not args.sim:
        try:
            resposta = input(f"Gerar {len(faltam)} trilhas (US$ {len(faltam) * PRECO:.2f})? [s/N] ")
        except EOFError:
            print("\nSem terminal para confirmar o gasto; rode de novo com --sim.", file=sys.stderr)
            return 1
        if resposta.strip().lower() != "s":
            print("Cancelado.")
            return 0

    from google import genai

    cliente = genai.Client(api_key=chave, http_options=HTTP_INTERACTIONS)
    PASTA.mkdir(parents=True, exist_ok=True)
    for k, prompt in faltam.items():
        print(f"  {k}...", flush=True)
        for tentativa in range(1, TENTATIVAS_API + 1):
            try:
                # Lyria usa a Interactions API (não generate_content); o padrão de saída é MP3 44,1 kHz estéreo.
                resultado = cliente.interactions.create(model=MODELO, input=prompt)
                break
            except Exception as e:   # erros da Interactions API não herdam de google.genai.errors.APIError
                if codigo_http(e) is None:
                    raise
                if not erro_transitorio(e) or tentativa == TENTATIVAS_API:
                    print(f"Erro da API ({codigo_http(e)}): {getattr(e, 'message', None) or e}", file=sys.stderr)
                    return 1
                time.sleep(30 * tentativa)
        audio = resultado.output_audio
        if not audio or not audio.data:
            print(f"  AVISO: {k}: a API não devolveu áudio", file=sys.stderr)
            continue
        (PASTA / f"{k}.mp3").write_bytes(base64.b64decode(audio.data))
        print(f"    -> {(PASTA / f'{k}.mp3').relative_to(RAIZ)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
