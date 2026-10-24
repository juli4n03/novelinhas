"""
Etapa 2b da esteira (opcional, paga): anima cenas com image-to-video.

A imagem pronta da cena (etapa 2) vira o primeiro quadro de um clipe de ~10 s em que os personagens se mexem;
o rosto continua o da referência. O prompt é a descrição da cena (prompt_imagem do roteiro) mais a direção
de movimento do bloco (seção "Movimento por bloco" da bíblia). O clipe sai com áudio do modelo, que a
montagem descarta: a voz é a nossa. A montagem (etapa 4) usa o clipe quando ele existe e o Ken Burns quando não.

Uso:
    python src/animar_cenas.py --dry-run                       # plano e custo (modo híbrido) da história mais recente
    python src/animar_cenas.py --pasta output/<data>-<slug>    # hook + virada + cena final de cada parte
    python src/animar_cenas.py --modo tudo --dry-run           # todas as cenas com imagem própria
    python src/animar_cenas.py --cenas 1:0 2:4 --sim           # só estas (PARTE:CENA; cena 0 = hook)

Saída (dentro da pasta da história):
    clipes/parte_N/cena_XX.mp4   -> clipe 720x1280, 24 fps
    clipes/clipes.json           -> prompt, modelo, tokens e custo de cada clipe

Custa dinheiro (sem free tier): o custo estimado é impresso e confirmado antes de qualquer chamada.
Clipes que já existem nunca são refeitos; para refazer um, apague o arquivo.
"""

import argparse
import base64
import json
import os
import sys
import time
from datetime import date
from pathlib import Path

from dotenv import load_dotenv

from gerar_imagens import existente
from gerar_roteiro import (
    BIBLE, HTTP_INTERACTIONS, RAIZ, TENTATIVAS_API, codigo_http, erro_transitorio, imagens_da_parte, ler_itens,
    ultima_historia,
)

MODELO_PADRAO = "gemini-omni-1.1-flash"   # Veo 3.1 preview saiu da Gemini API em 2026-10-22; o Omni é o substituto
RESOLUCAO = "720p"
# US$ por milhão de tokens (página de preços, 2026-10-24). Um clipe 720p de 10 s deu 57.920 tokens de vídeo.
PRECO_TOKENS = {"gemini-omni-1.1-flash": {"entrada": 1.50, "texto": 9.00, "video": 17.50}}
TOKENS_VIDEO_POR_CLIPE = 58_000
TIMEOUT_CLIPE_MS = 600_000   # o clipe vem na resposta; levou ~40 s no teste
MIME = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}
INSTRUCOES = ("Keep every character's design, colors, clothes and the setting exactly as in the image; "
              "same framing, no camera cuts, no new characters, no text or logos. "
              "No dialogue and no lip movement: only natural body motion and ambient sound.")


def custo_estimado(modelo: str, n: int) -> float | None:
    preco = PRECO_TOKENS.get(modelo)
    return n * TOKENS_VIDEO_POR_CLIPE * preco["video"] / 1e6 if preco else None


def custo_real(modelo: str, uso) -> float | None:
    preco = PRECO_TOKENS.get(modelo)
    if not preco or uso is None:
        return None
    video = sum(m.tokens for m in (uso.output_tokens_by_modality or []) if m.modality == "video")
    texto = (uso.total_output_tokens or 0) - video + (uso.total_thought_tokens or 0)
    return ((uso.total_input_tokens or 0) * preco["entrada"] + texto * preco["texto"] + video * preco["video"]) / 1e6


def bloco_da_cena(parte: dict, cena: int) -> str:
    return "hook" if cena == 0 else parte["cenas"][cena - 1].get("bloco", "escalada")


def escolher_cenas(parte: dict, modo: str) -> list[int]:
    """Cenas com imagem própria a animar. Híbrido: hook, 1ª virada e a imagem que fica no cliffhanger/desfecho.

    Só cenas com personagem: no close de um objeto o modelo inventa uma pessoa segurando o objeto (bíblia).
    """
    com_personagem = [i for i, papeis, _ in imagens_da_parte(parte) if papeis]
    if modo == "tudo":
        return com_personagem
    ultima = parte["cenas"][-1].get("imagem", len(parte["cenas"]))   # no diálogo a última fala pode reusar imagem
    virada = next((i for i in com_personagem if i and bloco_da_cena(parte, i) == "virada"), None)
    return [i for i in com_personagem if i in (0, virada, ultima)]


def montar_prompt(prompt_imagem: str, direcao: str, regra_tema: str = "") -> str:
    return f"Animate this exact 3D animated film still. Scene: {prompt_imagem}. Motion: {direcao} {INSTRUCOES} {regra_tema}".strip()


def gerar_clipe(cliente, modelo: str, imagem: Path, prompt: str):
    """Uma chamada image-to-video. Devolve a interação (vídeo em base64 + uso de tokens)."""
    for tentativa in range(1, TENTATIVAS_API + 1):
        try:
            return cliente.interactions.create(
                model=modelo,
                input=[{"type": "image", "data": base64.b64encode(imagem.read_bytes()).decode(),
                        "mime_type": MIME.get(imagem.suffix.lower(), "image/png")},
                       {"type": "text", "text": prompt}],
                response_format={"type": "video", "aspect_ratio": "9:16", "resolution": RESOLUCAO},
            )
        except Exception as e:   # erros da Interactions API não herdam de google.genai.errors.APIError
            if codigo_http(e) is None or not erro_transitorio(e) or tentativa == TENTATIVAS_API:
                raise
            espera = 30 * tentativa
            print(f"    API respondeu {codigo_http(e)}; nova tentativa em {espera}s...", flush=True)
            time.sleep(espera)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pasta", type=Path, help="pasta da história em output/ (padrão: a mais recente)")
    ap.add_argument("--modo", choices=["hibrido", "tudo"], default="hibrido",
                    help="hibrido: hook + virada + cena final de cada parte; tudo: todas as cenas")
    ap.add_argument("--cenas", nargs="+", metavar="PARTE:CENA", help="só estas cenas, ex.: 1:0 2:4 (ignora --modo)")
    ap.add_argument("--modelo", default=None, help=f"padrão: VIDEO_MODEL do .env ou {MODELO_PADRAO}")
    ap.add_argument("--limite", type=int, help="gera no máximo N clipes nesta rodada")
    ap.add_argument("--sim", action="store_true", help="não pergunta antes de gastar")
    ap.add_argument("--dry-run", action="store_true", help="não chama a API; mostra o plano e o custo")
    args = ap.parse_args()

    load_dotenv(RAIZ / ".env")
    modelo = args.modelo or os.environ.get("VIDEO_MODEL", MODELO_PADRAO)
    pasta = args.pasta.resolve() if args.pasta else ultima_historia()
    if pasta is None or not (pasta / "roteiro.json").exists():
        print("Nenhum roteiro.json encontrado (rode a etapa 1 ou passe --pasta).", file=sys.stderr)
        return 1
    roteiro = json.loads((pasta / "roteiro.json").read_text(encoding="utf-8"))
    direcoes = ler_itens(BIBLE.read_text(encoding="utf-8"), "Movimento por bloco")
    if "hook" not in direcoes:
        print("bible.md sem a seção 'Movimento por bloco' no formato `id` esperado.", file=sys.stderr)
        return 1

    regra_tema = direcoes.get(roteiro.get("tema", "realista"), "")   # ex.: `frutas` (cabeça é a fruta, sem humanos)
    escolhidas = {tuple(int(x) for x in c.split(":")) for c in args.cenas} if args.cenas else None
    plano, avisos = [], []
    for p in roteiro["partes"]:
        n = p["numero"]
        prompts = {i: prompt for i, _, prompt in imagens_da_parte(p)}
        cenas = sorted(c for (q, c) in escolhidas if q == n) if escolhidas else escolher_cenas(p, args.modo)
        for i in cenas:
            imagem = existente(pasta / "imagens" / f"parte_{n}", f"cena_{i:02d}")
            if imagem is None or i not in prompts:
                avisos.append(f"Parte {n} cena {i}: sem imagem própria (rode a etapa 2); pulada")
                continue
            bloco = bloco_da_cena(p, i)
            destino = pasta / "clipes" / f"parte_{n}" / f"cena_{i:02d}.mp4"
            plano.append({"parte": n, "cena": i, "bloco": bloco, "imagem": imagem, "destino": destino,
                          "prompt": montar_prompt(prompts[i], direcoes.get(bloco, direcoes["escalada"]), regra_tema),
                          "pronto": destino.exists()})

    pendentes = [item for item in plano if not item["pronto"]]
    if args.limite is not None:
        pendentes = pendentes[:args.limite]
    estimado = custo_estimado(modelo, len(pendentes))
    custo = f"US$ {estimado:.2f}" if estimado is not None else "preço desconhecido para este modelo"
    print(f"História: {roteiro['titulo']}  ({pasta.name})")
    print(f"Modelo: {modelo} ({RESOLUCAO}, 9:16, ~10 s por clipe)")
    print(f"Clipes: {len(plano)} no plano, {sum(i['pronto'] for i in plano)} prontos, "
          f"{len(pendentes)} a gerar agora -> custo estimado {custo}")
    for a in avisos:
        print(f"  AVISO: {a}")

    if args.dry_run:
        for item in pendentes:
            print(f"  parte {item['parte']} cena {item['cena']:02d} [{item['bloco']}]: {item['prompt'][:110]}...")
        return 0
    if not pendentes:
        print("Nada a gerar.")
        return 0

    chave = os.environ.get("GEMINI_API_KEY_IMAGEM") or os.environ.get("GEMINI_API_KEY", "cole_sua_chave_aqui")
    if chave == "cole_sua_chave_aqui":
        print("Falta GEMINI_API_KEY (ou GEMINI_API_KEY_IMAGEM) no .env (veja .env.example).", file=sys.stderr)
        return 1
    if not args.sim:
        try:
            resposta = input(f"Gerar {len(pendentes)} clipes ({custo})? [s/N] ")
        except EOFError:
            print("\nSem terminal para confirmar o gasto; rode de novo com --sim.", file=sys.stderr)
            return 1
        if resposta.strip().lower() != "s":
            print("Cancelado.")
            return 0

    from google import genai

    cliente = genai.Client(api_key=chave, http_options={**HTTP_INTERACTIONS, "timeout": TIMEOUT_CLIPE_MS})
    relatorio = pasta / "clipes" / "clipes.json"
    registros = json.loads(relatorio.read_text(encoding="utf-8")) if relatorio.exists() else {"clipes": []}
    gasto, geradas = 0.0, 0
    for item in pendentes:
        onde = f"parte {item['parte']} cena {item['cena']:02d}"
        print(f"  {onde} [{item['bloco']}]...", flush=True)
        try:
            r = gerar_clipe(cliente, modelo, item["imagem"], item["prompt"])
        except Exception as e:
            if codigo_http(e) is None:
                raise
            print(f"Erro da API ({codigo_http(e)}): {getattr(e, 'message', None) or e}", file=sys.stderr)
            print(f"{geradas} clipes gerados antes do erro; rode de novo para continuar de onde parou.", file=sys.stderr)
            break
        video = getattr(r, "output_video", None)
        if not video or not video.data:
            avisos.append(f"{onde}: o modelo não devolveu vídeo (bloqueio ou recusa); ajuste o prompt")
            continue
        item["destino"].parent.mkdir(parents=True, exist_ok=True)
        item["destino"].write_bytes(base64.b64decode(video.data))
        valor = custo_real(modelo, getattr(r, "usage", None))
        gasto += valor or 0
        geradas += 1
        registros["clipes"].append({
            "parte": item["parte"], "cena": item["cena"], "bloco": item["bloco"],
            "arquivo": item["destino"].relative_to(relatorio.parent).as_posix(),
            "imagem": item["imagem"].name, "modelo": modelo, "data": date.today().isoformat(),
            "prompt": item["prompt"], "custo_usd": round(valor, 4) if valor is not None else None,
        })

    relatorio.parent.mkdir(parents=True, exist_ok=True)
    registros["avisos"] = avisos
    relatorio.write_text(json.dumps(registros, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{geradas} clipes gerados (US$ {gasto:.2f} pelos tokens usados)")
    for a in avisos:
        print(f"  AVISO: {a}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
