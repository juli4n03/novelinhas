"""
Etapa 2 da esteira: uma imagem 9:16 por cena (mais a do hook), com rosto fixo por personagem.

O rosto fica igual entre cenas porque cada personagem da cena vai junto como imagem de referência
(assets/personagens/<papel>.png). As referências são geradas uma vez, a partir das fichas da bíblia.

Uso:
    python src/gerar_imagens.py --referencias --dry-run        # plano e custo das referências
    python src/gerar_imagens.py --referencias                  # gera as que faltam em assets/personagens/
    python src/gerar_imagens.py --dry-run                      # plano e custo da história mais recente
    python src/gerar_imagens.py --pasta output/<data>-<slug> --limite 3   # testa com 3 imagens
    python src/gerar_imagens.py --pasta output/<data>-<slug> --sim        # sem pergunta de confirmação

Saída (dentro da pasta da história):
    imagens/parte_N/cena_00.png   -> imagem do hook
    imagens/parte_N/cena_01.png   -> cena 1, ...
    imagens/imagens.json          -> o que foi gerado, com quais referências, e avisos

Custa dinheiro: a API não tem free tier para modelos de imagem. O custo estimado é impresso
e confirmado antes de qualquer chamada. Imagens que já existem nunca são refeitas.
"""

import argparse
import json
import os
import sys
import time
from datetime import date
from pathlib import Path

from dotenv import load_dotenv

from gerar_roteiro import (
    BIBLE, RAIZ, TEMAS, TENTATIVAS_API, erro_transitorio, imagens_da_parte, ler_estilos, ler_fichas,
    ultima_historia, validar_familias,
)

REFERENCIAS = RAIZ / "assets" / "personagens"   # tema realista; outros temas em subpastas (personagens/frutas/)
MODELO_PADRAO = "gemini-3.1-flash-lite-image"
TAMANHO = "1K"
# US$ por imagem 1K, página oficial de preços em 2026-10-23. Conferir antes de escalar.
PRECO_POR_IMAGEM = {
    "gemini-3.1-flash-lite-image": 0.0336,
    "gemini-3.1-flash-image": 0.067,
    "gemini-3-pro-image": 0.134,
}
# O sufixo de estilo das referências vem da bíblia (seção "Estilo de render", id `referencia[_<tema>]`).
ESTILO_TXT = "estilo.txt"   # na pasta de referências do tema: com que sufixo de render elas foram geradas


def pasta_referencias(tema: str) -> Path:
    return REFERENCIAS if tema == "realista" else REFERENCIAS / tema


def estilo_das_referencias(tema: str) -> str | None:
    """Sufixo de render com que as referências atuais do tema foram geradas (gravado por --referencias)."""
    arq = pasta_referencias(tema) / ESTILO_TXT
    return arq.read_text(encoding="utf-8").strip() if arq.exists() else None
EXTENSAO = {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp"}
EXTENSAO_MIME = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}


def papeis_por_texto(prompt: str, fichas: dict[str, str]) -> list[str]:
    """Roteiros antigos não listam os personagens da cena: reconhece pelo começo da ficha."""
    return [p for p, ficha in fichas.items() if ", ".join(ficha.split(", ")[:4]) in prompt]


def existente(pasta: Path, nome: str) -> Path | None:
    return next(iter(sorted(pasta.glob(f"{nome}.*"))), None)


def plano_historia(roteiro: dict, destino: Path, fichas: dict[str, str]) -> tuple[list[dict], list[str]]:
    plano, avisos = [], []
    for p in roteiro["partes"]:
        for i, papeis, prompt in imagens_da_parte(p):
            origem, chave = (p["cenas"][i - 1], "personagens") if i else (p, "personagens_hook")
            if chave not in origem:
                papeis = papeis_por_texto(prompt, fichas)
            pasta = destino / f"parte_{p['numero']}"
            plano.append({
                "parte": p["numero"], "cena": i, "papeis": papeis, "prompt": prompt,
                "pasta": pasta, "nome": f"cena_{i:02d}", "pronta": existente(pasta, f"cena_{i:02d}"),
            })
    if roteiro.get("formato") != "dialogo" and any("prompt_imagem_hook" not in p for p in roteiro["partes"]):
        avisos.append("roteiro em formato antigo: sem imagem própria do hook")
    if any("personagens" not in c for p in roteiro["partes"] for c in p["cenas"]):
        avisos.append("roteiro sem 'personagens' por cena: papéis reconhecidos pelo texto do prompt")
    return plano, avisos


def plano_referencias(fichas: dict[str, str], tema: str, estilo_referencia: str) -> list[dict]:
    refs = pasta_referencias(tema)
    return [{
        "papel": papel, "prompt": f"{ficha}, {estilo_referencia}", "papeis": [],
        "pasta": refs, "nome": papel, "pronta": existente(refs, papel),
    } for papel, ficha in fichas.items()]


def conferir_imagem(dados: bytes, mime: str, refs: list[tuple[str, Path]], sem_humanos: bool) -> dict:
    """Confere a imagem gerada com o Gemini de texto (free tier). Devolve só o que deu problema:

    - "texto": palavras legíveis (o modelo de imagem escreve palavras reais em documentos e placas; bíblia: sem texto);
    - "humanos": pessoa, rosto ou mão humana (tema frutas: todo personagem é fruta/legume);
    - "divergentes": personagens que não batem com a imagem de referência (espécie, cores, topo da cabeça, roupa).
    Sem chave ou com erro, não confere (devolve {}).
    """
    chave = os.environ.get("GEMINI_API_KEY", "")
    if not chave or chave == "cole_sua_chave_aqui":
        return {}
    from google import genai
    from google.genai import errors, types

    texto = {"type": "string"}
    esquema = {"type": "object", "properties": {
        "tem_texto": {"type": "boolean"}, "palavras": texto,
        "tem_humano": {"type": "boolean"}, "humanos": texto,
        "divergentes": texto,
    }, "required": ["tem_texto", "palavras", "tem_humano", "humanos", "divergentes"]}
    partes = [types.Part.from_bytes(data=dados, mime_type=mime)]
    pedido = ["Image 1 is a scene from an animated series.",
              "1) Does it contain legible words (any language) a viewer could read? Ignore scribbles and signatures; "
              "return the words you can read."]
    if sem_humanos:
        pedido.append("2) In this series every character is an anthropomorphic fruit or vegetable: a fruit/vegetable "
                      "HEAD on a human-like body with human-like hands. That is allowed and is NOT a human. Flag only: "
                      "a person with a human head or face (also children and people in the background crowd), a hand "
                      "or arm that does not belong to a visible fruit/vegetable character, or human faces in pictures "
                      "on the wall that are large enough to notice. Describe briefly where.")
    else:
        pedido.append("2) Answer tem_humano=false (humans are allowed here).")
    for k, (papel, arq) in enumerate(refs, start=2):
        partes.append(types.Part.from_bytes(data=arq.read_bytes(), mime_type=EXTENSAO_MIME.get(arq.suffix, "image/jpeg")))
        pedido.append(f"Image {k} is the reference for the character '{papel}'.")
    if refs:
        pedido.append("3) In 'divergentes', list each character (by its name above) whose look in image 1 does NOT "
                      "match its reference: different species/head, colors, head top (e.g. human hair where the "
                      "reference has none), glasses, clothes. Format 'name: what differs'; empty if all match.")
    else:
        pedido.append("3) Leave 'divergentes' empty.")
    cliente = genai.Client(api_key=chave)   # em variável: um Client sem referência é fechado antes da chamada
    try:
        r = cliente.models.generate_content(
            model=os.environ.get("GEMINI_MODEL", "gemini-3.8-flash"), contents=partes + ["\n".join(pedido)],
            config=types.GenerateContentConfig(response_mime_type="application/json", response_schema=esquema))
        res = json.loads(r.text or "{}")
    except (errors.APIError, json.JSONDecodeError):
        return {}
    achados = {}
    if res.get("tem_texto"):
        achados["texto"] = res.get("palavras") or "sim"
    if sem_humanos and res.get("tem_humano"):
        achados["humanos"] = res.get("humanos") or "sim"
    if (res.get("divergentes") or "").strip():
        achados["divergentes"] = res["divergentes"].strip()
    return achados


def descrever_achados(onde: str, arquivo: str, achados: dict) -> list[str]:
    nomes = {"texto": "texto legível", "humanos": "humano em cena de frutas", "divergentes": "personagem fora da referência"}
    return [f"{onde}: {nomes[k]} ({v[:80]}); apague {arquivo} e refaça" for k, v in achados.items()]


def gerar_imagem(cliente, modelo: str, prompt: str, referencias: list[tuple[str, Path]],
                 proporcao: str) -> tuple[bytes, str] | None:
    """Uma chamada ao modelo. Devolve (bytes, mime) ou None se o modelo não devolveu imagem."""
    from google.genai import errors, types

    conteudo = []
    for k, (papel, arq) in enumerate(referencias, start=1):
        conteudo.append(types.Part.from_bytes(data=arq.read_bytes(), mime_type=f"image/{arq.suffix[1:].replace('jpg', 'jpeg')}"))
        conteudo.append(f"Reference image {k}: the character '{papel}'. "
                        "Keep exactly this face, hair, skin tone and outfit.")
    conteudo.append(prompt)
    config = types.GenerateContentConfig(
        response_modalities=["IMAGE"],
        image_config=types.ImageConfig(aspect_ratio=proporcao, image_size=TAMANHO),
    )
    for tentativa in range(1, TENTATIVAS_API + 1):
        try:
            resposta = cliente.models.generate_content(model=modelo, contents=conteudo, config=config)
            break
        except errors.APIError as e:
            if not erro_transitorio(e) or tentativa == TENTATIVAS_API:
                raise
            espera = 30 * tentativa
            print(f"    API respondeu {e.code} ({e.status}); nova tentativa em {espera}s...")
            time.sleep(espera)
    for cand in resposta.candidates or []:
        for parte in (cand.content.parts if cand.content else None) or []:
            if parte.inline_data and parte.inline_data.data:
                return parte.inline_data.data, parte.inline_data.mime_type or "image/png"
    return None


def conferir_existentes(plano: list[dict], tema: str, pasta: Path) -> int:
    """--conferir: passa as imagens já geradas pela mesma conferência das novas (grátis) e lista o que refazer."""
    prontas = [item for item in plano if item["pronta"]]
    print(f"Conferindo {len(prontas)} imagens (texto legível"
          f"{', humanos' if tema == 'frutas' else ''}, semelhança com as referências)...")
    problemas = []
    for item in prontas:
        onde = f"parte {item['parte']} cena {item['cena']:02d}"
        refs = [(p, arq) for p in item["papeis"] if (arq := existente(pasta_referencias(tema), p))]
        arq = item["pronta"]
        achados = conferir_imagem(arq.read_bytes(), EXTENSAO_MIME.get(arq.suffix, "image/jpeg"), refs, tema == "frutas")
        problemas += descrever_achados(onde, arq.name, achados)
    for p in problemas:
        print(f"  AVISO: {p}")
    print(f"{len(problemas)} problemas em {len(prontas)} imagens" + (" — tudo certo" if not problemas else ""))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pasta", type=Path, help="pasta da história em output/ (padrão: a mais recente)")
    ap.add_argument("--referencias", action="store_true", help="gera as referências dos personagens, não a história")
    ap.add_argument("--tema", choices=TEMAS, default="realista", help="tema das referências (com --referencias)")
    ap.add_argument("--modelo", default=None, help=f"padrão: IMAGEM_MODEL do .env ou {MODELO_PADRAO}")
    ap.add_argument("--limite", type=int, help="gera no máximo N imagens nesta rodada (para testar)")
    ap.add_argument("--cenas", nargs="+", metavar="PARTE:CENA",
                    help="só estas imagens, ex.: 1:1 2:0 (cena 0 = hook); para testar casos escolhidos")
    ap.add_argument("--sim", action="store_true", help="não pergunta antes de gastar")
    ap.add_argument("--conferir", action="store_true",
                    help="não gera: confere as imagens que já existem (texto, humanos no tema frutas, referência)")
    ap.add_argument("--forcar", action="store_true", help="gera mesmo com parentesco incoerente com as famílias")
    ap.add_argument("--dry-run", action="store_true", help="não chama a API; mostra o plano e o custo")
    args = ap.parse_args()

    load_dotenv(RAIZ / ".env")
    modelo = args.modelo or os.environ.get("IMAGEM_MODEL", MODELO_PADRAO)
    bible = BIBLE.read_text(encoding="utf-8")
    avisos: list[str] = []

    tema = args.tema
    if not args.referencias:
        pasta = args.pasta.resolve() if args.pasta else ultima_historia()
        if pasta is None or not (pasta / "roteiro.json").exists():
            print("Nenhum roteiro.json encontrado (rode a etapa 1 ou passe --pasta).", file=sys.stderr)
            return 1
        roteiro = json.loads((pasta / "roteiro.json").read_text(encoding="utf-8"))
        tema = roteiro.get("tema", "realista")
    fichas, estilos = ler_fichas(bible, tema), ler_estilos(bible, tema)
    if "cena" not in estilos or "referencia" not in estilos:
        print(f"bible.md sem o estilo de render do tema {tema} (seção 'Estilo de render').", file=sys.stderr)
        return 1
    estilo_refs = estilo_das_referencias(tema)
    refs_de_outro_estilo = estilo_refs != estilos["referencia"] and any(existente(pasta_referencias(tema), p) for p in fichas)

    if args.referencias:
        plano, proporcao, relatorio = plano_referencias(fichas, tema, estilos["referencia"]), "3:4", None
        print(f"Referências de personagens ({tema}) em {pasta_referencias(tema).relative_to(RAIZ)}")
        if refs_de_outro_estilo:
            avisos.append(f"as referências existentes são de outro estilo de render (ou anteriores ao registro de estilo): "
                          f"apague {pasta_referencias(tema).relative_to(RAIZ)}/* e rode de novo, senão o elenco fica misto")
    else:
        destino = pasta / "imagens"
        plano, avisos = plano_historia(roteiro, destino, fichas)
        proporcao, relatorio = "9:16", destino / "imagens.json"
        print(f"História: {roteiro['titulo']}  ({pasta.name}, tema {tema})")
        faltam_refs = sorted({p for item in plano for p in item["papeis"] if not existente(pasta_referencias(tema), p)})
        if faltam_refs:
            avisos.append(f"sem referência para {', '.join(faltam_refs)} (rode --referencias --tema {tema}): rosto não fica fixo")
        estilo_historia = roteiro.get("estilo_render")
        if estilo_historia and estilo_historia != estilos["cena"]:
            avisos.append("o roteiro foi gerado com outro sufixo de render; as imagens vão sair no estilo do roteiro, "
                          "não no da bíblia atual (gere um roteiro novo se quiser o estilo atual)")
        if refs_de_outro_estilo:
            avisos.append(f"as referências em {pasta_referencias(tema).relative_to(RAIZ)}/ são de outro estilo de render "
                          f"(ou anteriores ao registro de estilo): apague-as e rode --referencias --tema {tema} antes de gerar cenas")
        erros_familia = validar_familias(bible, tema, roteiro)
        if erros_familia and not (args.forcar or args.conferir or args.dry_run):
            print("Parentesco incoerente com as famílias das fichas (bíblia, \"Parentescos\"): imagens não geradas.",
                  file=sys.stderr)
            for e in erros_familia:
                print(f"  ERRO: {e}", file=sys.stderr)
            print("Corrija a bíblia ou o roteiro; --forcar gera assim mesmo.", file=sys.stderr)
            return 1
        avisos += [f"parentesco: {e}" for e in erros_familia]
        if args.conferir:
            return conferir_existentes(plano, tema, pasta)

    pendentes = [item for item in plano if not item["pronta"]]
    if args.cenas and not args.referencias:
        escolhidas = {tuple(int(x) for x in c.split(":")) for c in args.cenas}
        pendentes = [item for item in pendentes if (item["parte"], item["cena"]) in escolhidas]
    if args.limite is not None:
        pendentes = pendentes[:args.limite]
    preco = PRECO_POR_IMAGEM.get(modelo)
    custo = f"US$ {len(pendentes) * preco:.2f}" if preco else "preço desconhecido para este modelo"
    print(f"Modelo: {modelo} ({TAMANHO}, {proporcao})")
    print(f"Imagens: {len(plano)} no total, {len(plano) - sum(1 for i in plano if not i['pronta'])} prontas, "
          f"{len(pendentes)} a gerar agora -> custo estimado {custo}")
    for a in avisos:
        print(f"  AVISO: {a}")

    if args.dry_run:
        for item in pendentes:
            onde = item.get("papel") or f"parte {item['parte']} cena {item['cena']:02d}"
            refs = f" [refs: {', '.join(item['papeis'])}]" if item["papeis"] else ""
            print(f"  {onde}{refs}: {item['prompt'][:90]}...")
        return 0
    if not pendentes:
        print("Nada a gerar.")
        return 0

    # Chave própria para imagem (projeto com faturamento) deixa a GEMINI_API_KEY do texto no free tier.
    chave = os.environ.get("GEMINI_API_KEY_IMAGEM") or os.environ.get("GEMINI_API_KEY", "cole_sua_chave_aqui")
    if chave == "cole_sua_chave_aqui":
        print("Falta GEMINI_API_KEY (ou GEMINI_API_KEY_IMAGEM) no .env (veja .env.example).", file=sys.stderr)
        return 1
    if not args.sim:
        try:
            resposta = input(f"Gerar {len(pendentes)} imagens ({custo})? [s/N] ")
        except EOFError:
            print("\nSem terminal para confirmar o gasto; rode de novo com --sim.", file=sys.stderr)
            return 1
        if resposta.strip().lower() != "s":
            print("Cancelado.")
            return 0

    from google import genai
    from google.genai import errors

    cliente = genai.Client(api_key=chave)
    registros = json.loads(relatorio.read_text(encoding="utf-8")) if relatorio and relatorio.exists() else {"imagens": []}
    geradas = 0
    for item in pendentes:
        onde = item.get("papel") or f"parte {item['parte']} cena {item['cena']:02d}"
        refs = [(p, existente(pasta_referencias(tema), p)) for p in item["papeis"]]
        refs = [(p, arq) for p, arq in refs if arq]
        print(f"  {onde}" + (f" (refs: {', '.join(p for p, _ in refs)})" if refs else "") + "...")
        try:
            resultado = gerar_imagem(cliente, modelo, item["prompt"], refs, proporcao)
        except errors.APIError as e:
            print(f"Erro da API ({e.code} {e.status}): {e.message}", file=sys.stderr)
            if e.code == 429 and "free_tier" in str(e.message):
                print("O projeto da chave está no free tier, que não inclui imagem. Ative o faturamento em "
                      "https://aistudio.google.com/api-keys (coluna Billing Tier > Set up billing).", file=sys.stderr)
            elif e.code == 402:
                print("Saldo pré-pago zerado: compre créditos em https://aistudio.google.com/billing.", file=sys.stderr)
            print(f"{geradas} imagens geradas antes do erro; rode de novo para continuar de onde parou.", file=sys.stderr)
            return 1
        if resultado is None:
            avisos.append(f"{onde}: o modelo não devolveu imagem (bloqueio ou recusa); ajuste o prompt")
            continue
        dados, mime = resultado
        item["pasta"].mkdir(parents=True, exist_ok=True)
        arq = item["pasta"] / f"{item['nome']}{EXTENSAO.get(mime, '.png')}"
        arq.write_bytes(dados)
        geradas += 1
        achados = conferir_imagem(dados, mime, refs, tema == "frutas") if relatorio else {}
        avisos += descrever_achados(onde, arq.name, achados)
        if relatorio:
            registros["imagens"].append({
                "parte": item["parte"], "cena": item["cena"], "arquivo": str(arq.relative_to(relatorio.parent)),
                "referencias": [p for p, _ in refs], "modelo": modelo, "data": date.today().isoformat(),
                "prompt": item["prompt"], "texto_legivel": achados.get("texto"), "conferencia": achados,
            })

    if relatorio:
        registros["avisos"] = avisos
        relatorio.parent.mkdir(parents=True, exist_ok=True)
        relatorio.write_text(json.dumps(registros, ensure_ascii=False, indent=2), encoding="utf-8")
    elif geradas:
        (pasta_referencias(tema) / ESTILO_TXT).write_text(estilos["referencia"] + "\n", encoding="utf-8")
    print(f"{geradas} imagens geradas" + (f" (~US$ {geradas * preco:.2f})" if preco else ""))
    for a in avisos:
        print(f"  AVISO: {a}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
