"""
Etapa 1 da esteira: gera o roteiro de uma história em 3 partes.

Uso:
    python src/gerar_roteiro.py --arquetipo sogra
    python src/gerar_roteiro.py --arquetipo heranca --cta B
    python src/gerar_roteiro.py --arquetipo segredo --dry-run   # não chama a API

Saída:
    output/<data>-<slug>/roteiro.json   -> história completa (inclui "segmentos" por parte)
    output/<data>-<slug>/parte_1.txt    -> narração pura (vai para o TTS)
    output/<data>-<slug>/parte_2.txt
    output/<data>-<slug>/parte_3.txt
"""

import argparse
import json
import os
import re
import sys
import time
import unicodedata
from datetime import date
from pathlib import Path

from dotenv import load_dotenv

RAIZ = Path(__file__).resolve().parent.parent
BIBLE = RAIZ / "bible.md"
OUTPUT = RAIZ / "output"

ARQUETIPOS = {
    "heranca": "A Herança",
    "sogra": "A Sogra",
    "segredo": "O Segredo",
}

CTA = {
    "A": "A Parte {proxima} já está no perfil.",
    "B": "Comenta JUSTIÇA que eu posto a Parte {proxima}.",
}
FECHAMENTO = "Se você passou por algo parecido, comenta aqui."

TOTAL_PARTES = 3
MIN_CENAS, MAX_CENAS = 6, 9

# Limites valem para a narração final de cada parte (o que a voz fala, já com CTA e pergunta).
MIN_PALAVRAS, MAX_PALAVRAS = 170, 230
MIN_SEGUNDOS, MAX_SEGUNDOS = 60, 90
# Medido com pt-BR-FranciscaNeural a +0% em 2026-10-23 (2,78-2,81). Mudou voz/velocidade? Remeça.
PALAVRAS_POR_SEGUNDO = 2.8
MAX_PALAVRAS_HOOK = 9     # bíblia: hook com até 9 palavras (~3s)
MAX_SEGUNDOS_HOOK = 3.8   # tolerância na voz real: hooks de 9 palavras mediram 3,5-3,6s (com o silêncio do fim do trecho)
# O código acrescenta CTA + pergunta (~12 palavras); o modelo escreve o resto.
RESERVA_CTA = 12
# O modelo escreve sistematicamente abaixo do pedido (165-186 palavras pedindo 158-213) e < 60s
# não monetiza: o mínimo pedido tem folga de ~20 palavras acima do mínimo validado.
ALVO_MIN = MIN_PALAVRAS - RESERVA_CTA + 22
ALVO_MAX = int(min(MAX_PALAVRAS, MAX_SEGUNDOS * PALAVRAS_POR_SEGUNDO)) - RESERVA_CTA
ALVO_MEIO = (ALVO_MIN + ALVO_MAX) // 2

# Similaridade com roteiros anteriores. Chute inicial: calibrar quando houver roteiros reais.
LIMIAR_PREMISSA = 0.35   # Jaccard das palavras de título + logline
LIMIAR_TEXTO = 0.08      # Jaccard de trigramas da narração (frases reaproveitadas)
MAX_HISTORICO_PROMPT = 15
MAX_HISTORICO_NOMES = 10   # nomes das últimas N histórias não se repetem
JANELA_JUSTICA = 2         # bíblia: tipo de justiça diferente das 2 anteriores; polícia no máx. 1 a cada 3

BLOCOS = ["contexto", "escalada", "virada", "cliffhanger", "desfecho"]
MAX_PERSONAGENS_IMAGEM = 2
CRIANCAS = re.compile(r"\b(child|children|kid|kids|boy|boys|girl|girls|baby|toddler|teen|teenager)\b", re.I)
POLICIA = re.compile(r"pol[ií]cia|policia|delegad|viatura|pris[aã]o|algema", re.I)
PROVERBIO = re.compile(r"justiça (tarda|sempre|não falha)|mentira tem perna|aqui se faz", re.I)
# Personagem citado pelo parentesco no prompt sem estar em "personagens": sai sem referência, com outro rosto.
CITADO_SEM_FICHA = {
    "protagonista": re.compile(r"\b(his|the) wife\b|daughter-in-law|\bthe protagonist\b", re.I),
    "sogra": re.compile(r"mother-in-law", re.I),
    "marido": re.compile(r"\b(her|the) husband\b|\bson-in-law\b", re.I),
}
NAO_NOMES = {"Dona", "Seu", "Parte", "Deus", "Doutor", "Doutora"}

TENTATIVAS_API = 5
CODIGOS_TRANSITORIOS = {429, 500, 503}

HOOK_FRACO = re.compile(
    r"^(oi|olá|ola|oie|gente|hoje (eu )?vou|vou (te )?contar|deixa eu (te )?contar)\b"
)

STOPWORDS = set("""
a o as os um uma uns umas de do da dos das em no na nos nas por pelo pela pelos pelas para pra
com sem e ou mas que se ao aos eu ele ela eles elas me te lhe meu minha meus minhas seu sua seus
suas dele dela deles delas isso isto aquilo esse essa este esta foi era e ser estar estava tinha
ter nao sim mais muito ja quando como onde porque entao ate depois antes ainda so tambem tudo nada
""".split())

def secao_bible(bible: str, titulo: str) -> str:
    m = re.search(rf"^## {re.escape(titulo)}[^\n]*\n(.*?)(?=^## |\Z)", bible, re.M | re.S)
    return m.group(1) if m else ""


def ler_fichas(bible: str) -> dict[str, str]:
    """papel -> prompt visual fixo, da seção 'Fichas visuais' da bíblia."""
    return dict(re.findall(r'^- `(\w+)` — [^\n]+?:\s*\n\s+"([^"]+)"', secao_bible(bible, "Fichas visuais"), re.M))


def ler_tipos_justica(bible: str) -> list[str]:
    return re.findall(r"^- `(\w+)` — ", secao_bible(bible, "Tipos de justiça"), re.M)


def objeto(campos: dict) -> dict:
    """Objeto do esquema com todos os campos obrigatórios, na ordem em que foram declarados.

    propertyOrdering: sem ele a API gera as chaves em ordem alfabética (cliffhanger antes do hook).
    """
    return {"type": "object", "properties": campos, "required": list(campos), "propertyOrdering": list(campos)}


def montar_esquema(papeis: list[str], justicas: list[str]) -> dict:
    """Esquema JSON que o modelo é obrigado a seguir (structured output). Os enums vêm da bíblia."""
    texto = {"type": "string"}
    # Texto e não lista: uma lista dentro de cada cena (partes -> cenas -> lista) a API recusa
    # com 400 INVALID_ARGUMENT. O código converte para lista em normalizar_papeis().
    papeis_imagem = {
        "type": "string",
        "description": f"papéis das fichas que aparecem na imagem, separados por vírgula, no máximo "
                       f"{MAX_PERSONAGENS_IMAGEM}, entre: {', '.join(papeis)}. Vazio se nenhum.",
    }
    cena = objeto({
        "narracao": texto,
        "bloco": {"type": "string", "enum": BLOCOS},
        "personagens": papeis_imagem,
        "prompt_imagem": texto,
    })
    parte = objeto({
        "numero": {"type": "integer", "minimum": 1, "maximum": TOTAL_PARTES},
        "hook": texto,
        "personagens_hook": papeis_imagem,
        "prompt_imagem_hook": texto,
        "cenas": {"type": "array", "minItems": MIN_CENAS, "maxItems": MAX_CENAS, "items": cena},
        "cliffhanger": texto,
        "pergunta_engajamento": texto,
        "legenda_post": texto,
        "hashtags": {"type": "array", "minItems": 5, "maxItems": 8, "items": texto},
    })
    personagem = objeto({
        "papel": {"type": "string", "enum": papeis + ["figurante"]},
        "nome": texto,
    })
    # personagens, justiça e plano vêm antes das partes: o modelo fixa elenco e fatos e depois escreve.
    return objeto({
        "titulo": texto,
        "nome_protagonista": texto,
        "logline": texto,
        "personagens": {"type": "array", "minItems": 2, "items": personagem},
        "tipo_justica": {"type": "string", "enum": justicas},
        "envolve_policia": {"type": "boolean"},
        "plano_da_virada": texto,
        "partes": {"type": "array", "minItems": TOTAL_PARTES, "maxItems": TOTAL_PARTES, "items": parte},
    })


def erro_transitorio(e) -> bool:
    """Vale tentar de novo? 500/503 sim; 429 só se for limite por minuto.

    Cota zerada (free tier sem acesso ao modelo) ou cota diária esgotada não voltam esperando segundos.
    """
    if e.code not in CODIGOS_TRANSITORIOS:
        return False
    if e.code != 429:
        return True
    msg = str(e.message or "")
    return "limit: 0" not in msg and "PerDay" not in msg and not re.search(r"retry in \d+h", msg)


class ErroGeracao(Exception):
    """A API respondeu, mas sem um roteiro utilizável (bloqueio, corte, JSON inválido)."""


def slugify(texto: str) -> str:
    texto = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    texto = re.sub(r"[^a-zA-Z0-9]+", "-", texto).strip("-").lower()
    return texto[:40]


def contar_palavras(texto: str) -> int:
    return len(texto.split())


def palavras_normalizadas(texto: str) -> list[str]:
    texto = unicodedata.normalize("NFKD", texto.lower()).encode("ascii", "ignore").decode()
    return re.findall(r"[a-z]+", texto)


def historias_anteriores() -> list[dict]:
    """Roteiros reais já gerados em output/ (ignora dry-runs), do mais antigo ao mais novo."""
    roteiros = []
    # Ordem de criação (várias histórias no mesmo dia: o nome da pasta não diz qual veio antes).
    for arq in sorted(OUTPUT.glob("*/roteiro.json"), key=lambda a: a.stat().st_mtime):
        try:
            r = json.loads(arq.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            print(f"AVISO: não consegui ler {arq.relative_to(RAIZ)}; fica fora da comparação")
            continue
        if not r.get("dry_run"):
            r["_pasta"] = arq.parent.name
            roteiros.append(r)
    return roteiros


def ultima_historia() -> Path | None:
    """Pasta do roteiro mais recente em output/ (padrão das etapas 2 e 3)."""
    roteiros = sorted(OUTPUT.glob("*/roteiro.json"), key=lambda p: p.stat().st_mtime)
    return roteiros[-1].parent if roteiros else None


def nomes_citados(texto: str) -> set[str]:
    """Nomes próprios na narração (palavra capitalizada fora do início da frase).

    Só para roteiros antigos, sem o campo 'personagens'.
    """
    nomes = set()
    for frase in re.split(r"[.!?…]\s+|\n+", texto):
        nomes.update(re.findall(r"\b[A-ZÁÉÍÓÚÂÊÔÃÕ][a-záéíóúâêôãõç]+\b", frase)[1:])
    return nomes - NAO_NOMES


def nomes_de(r: dict) -> set[str]:
    if "personagens" in r:
        nomes = {p["nome"].strip() for p in r["personagens"]}
    else:
        nomes = nomes_citados(texto_historia(r))
    return {n for n in nomes | {r["nome_protagonista"].strip()} if n}


def usou_policia(r: dict) -> bool:
    if "envolve_policia" in r:
        return bool(r["envolve_policia"])
    return bool(POLICIA.search(texto_historia(r)))


def bloco_historico(anteriores: list[dict]) -> str:
    if not anteriores:
        return ""
    linhas = [
        f'- "{r["titulo"]}" ({ARQUETIPOS.get(r.get("arquetipo"), "?")}, '
        f'protagonista {r["nome_protagonista"]}): {r["logline"]}'
        + (f' Virada: {r["plano_da_virada"]}' if r.get("plano_da_virada") else "")
        + (f' Justiça: {r["tipo_justica"]}.' if r.get("tipo_justica") else "")
        for r in anteriores[-MAX_HISTORICO_PROMPT:]
    ]
    nomes = sorted(set().union(*(nomes_de(r) for r in anteriores[-MAX_HISTORICO_NOMES:])))
    recentes = anteriores[-JANELA_JUSTICA:]
    justicas = sorted({r["tipo_justica"] for r in recentes if r.get("tipo_justica")})
    restricoes = [f"- Nomes já usados (NÃO use nenhum, para nenhum personagem): {', '.join(nomes)}."]
    if justicas:
        restricoes.append(f"- tipo_justica proibido nesta história (usado nas últimas): {', '.join(justicas)}.")
    if any(usou_policia(r) for r in recentes):
        restricoes.append("- Polícia/prisão PROIBIDA nesta história (já apareceu numa das 2 últimas); envolve_policia = false.")
    return (
        "\nHistórias que o canal já produziu. A nova NÃO pode repetir a premissa, a virada,\n"
        "os nomes nem o cenário principal de nenhuma delas:\n"
        + "\n".join(linhas) + "\n"
        + "\nRestrições por causa do histórico:\n" + "\n".join(restricoes) + "\n"
    )


def montar_prompt(arquetipo: str, cta: str, anteriores: list[dict]) -> str:
    bible = BIBLE.read_text(encoding="utf-8")
    exemplo_cta = CTA[cta].format(proxima=2)
    return f"""Você é o roteirista do canal "Histórias que Ninguém Conta".
Siga rigorosamente a bíblia do canal abaixo. Ela não é sugestão, é regra.

=== BÍBLIA DO CANAL ===
{bible}
=== FIM DA BÍBLIA ===
{bloco_historico(anteriores)}
TAREFA: escreva UMA história original do arquétipo "{ARQUETIPOS[arquetipo]}", em {TOTAL_PARTES} partes.

Regras de saída:
- Narração em primeira pessoa ("eu"), português do Brasil, frases curtas.
- Cada parte tem entre {ALVO_MIN} e {ALVO_MAX} palavras de narração no total, mirando em
  {ALVO_MEIO} (somando hook + todas as cenas + cliffhanger). Abaixo de {ALVO_MIN} o vídeo fica
  com menos de 60 segundos e não monetiza; a Parte {TOTAL_PARTES} também precisa desse tamanho.
  Para acertar, use 8 cenas com cerca de 22 palavras cada (2 a 3 frases), hook com até
  {MAX_PALAVRAS_HOOK} palavras e cliffhanger com até 20 palavras.
- "personagens": todos os personagens com nome na história, cada um com o "papel" da ficha
  visual da bíblia (ou "figurante" para autoridades e personagens sem ficha) e o "nome".
- "tipo_justica": o tipo principal de justiça (lista da bíblia); "envolve_policia": se há
  polícia, delegado ou prisão em qualquer parte.
- Cada parte tem de {MIN_CENAS} a {MAX_CENAS} cenas. Cada cena tem:
    "narracao": o texto falado daquela cena,
    "bloco": o bloco da estrutura a que a cena pertence ({", ".join(BLOCOS)}),
    "personagens": os papéis (ids das fichas, ex.: "protagonista, sogra") que APARECEM na imagem,
      separados por vírgula, no máximo {MAX_PERSONAGENS_IMAGEM}; texto vazio quando a imagem mostra
      só objeto ou cenário. Nunca nomes de pessoas aqui, só os ids das fichas,
    "prompt_imagem": prompt em INGLÊS para gerar a imagem da cena. Começa com a ficha visual
      de cada papel em "personagens", copiada EXATAMENTE da bíblia e na mesma ordem; depois o
      enquadramento do bloco (tabela "Direção de câmera"); depois a ação e o cenário; termina
      com "vertical 9:16, cinematic realistic photo, warm natural light, no text, no logos, no signs or banners".
      Nunca descreva no prompt um personagem com ficha de outro jeito que não a ficha.
      Depois das fichas, a ação diz QUEM faz o quê ("the man throws..., while the woman in the
      light-blue blouse watches in shock"): com dois personagens, sem sujeito o modelo de imagem
      dá a ação para a pessoa errada. A expressão da ficha é só a padrão: se a cena pede outra
      emoção, escreva-a ("now humiliated, heads down"). Todo prompt repete o cenário principal da
      história (ex.: "humble rural house"), para as imagens não mudarem de lugar.
- Cada prompt_imagem ilustra exatamente a narração da PRÓPRIA cena, nunca a da cena anterior
  ou seguinte. O hook tem imagem própria em "prompt_imagem_hook" (mesmas regras de prompt,
  com "personagens_hook" e o enquadramento do Hook), mostrando o momento descrito no hook:
  é o primeiro quadro do vídeo. A imagem da última cena continua na tela durante o
  cliffhanger e o CTA (bloco "cliffhanger" nas Partes 1 e 2, "desfecho" na Parte 3).
- Nenhuma imagem mostra criança.
- "plano_da_virada" (não é narrado): em 2 a 4 frases, o segredo, a prova e como a justiça
  acontece. Escreva-o antes das partes e mantenha os MESMOS fatos nas 3 partes: a Parte 3
  resolve com o que foi plantado nas Partes 1 e 2, sem trocar a natureza do golpe ou do segredo.
- O "hook" é a primeira frase da parte, seguindo as regras de hook da bíblia.
  Na Parte 2 e 3, o hook retoma o cliffhanger anterior sem recapitular tudo.
  A narração da cena 1 continua a partir do hook; não repita o hook nela.
- O "cliffhanger" das partes 1 e 2 corta no pior momento. Na parte {TOTAL_PARTES} é o desfecho
  com a virada/justiça.
- "pergunta_engajamento": uma pergunta de opinião curta para os comentários.
- "legenda_post": texto da descrição do post (1 a 2 linhas), sem hashtags.
- "hashtags": 5 a 8 hashtags em pt-BR, sem o símbolo #.
- NÃO inclua o CTA dentro da narração. Depois do cliffhanger o código acrescenta
  "{exemplo_cta}" e a pergunta de engajamento; na última parte, "{FECHAMENTO}".
- Nomes de personagens brasileiros comuns. Nada de marcas, famosos ou novelas reais.
"""


def gerar_com_gemini(prompt: str, modelo: str, esquema: dict) -> dict:
    from google import genai
    from google.genai import errors, types

    cliente = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    config = types.GenerateContentConfig(
        response_mime_type="application/json",
        response_schema=esquema,
        temperature=1.0,
    )
    for tentativa in range(1, TENTATIVAS_API + 1):
        try:
            resposta = cliente.models.generate_content(model=modelo, contents=prompt, config=config)
            break
        except errors.APIError as e:
            if not erro_transitorio(e) or tentativa == TENTATIVAS_API:
                raise
            espera = 30 * tentativa
            print(f"API respondeu {e.code} ({e.status}); nova tentativa em {espera}s...")
            time.sleep(espera)

    motivo = resposta.candidates[0].finish_reason if resposta.candidates else None
    if not resposta.text:
        raise ErroGeracao(
            f"resposta vazia (finish_reason={motivo}, prompt_feedback={resposta.prompt_feedback})"
        )
    try:
        return json.loads(resposta.text)
    except json.JSONDecodeError as e:
        raise ErroGeracao(f"JSON inválido (finish_reason={motivo}): {e}") from e


def exemplo_dry_run(arquetipo: str, fichas: dict[str, str]) -> dict:
    """Roteiro com tamanho realista para testar a esteira sem gastar chamada de API."""
    prompt = (f"{fichas['protagonista']}, wide establishing shot of the setting, "
              "standing in a small countryside kitchen, vertical 9:16, cinematic "
              "realistic photo, warm natural light, no text, no logos")
    narracoes = [
        "Era sábado de manhã e eu estava na cozinha terminando o bolo quando ela entrou sem bater, olhando tudo de cima a baixo.",
        "Ela passou o dedo na cobertura, fez cara de nojo e disse que filho dela merecia coisa melhor do que doce de pobre.",
        "Eu fiquei quieta. Doze anos de casamento me ensinaram que responder só piorava, e o Marcos nunca tomava partido de ninguém.",
        "No almoço, com a família toda na varanda, ela levantou o copo e brindou à mulher que o filho devia ter escolhido.",
        "Todo mundo riu. Minha cunhada filmou. Eu servi o arroz com a mão tremendo e engoli o choro na frente das crianças.",
        "Mais tarde, lavando a louça, eu achei no lixo um envelope do cartório com o nome dela e a data de ontem.",
        "Dentro tinha uma escritura da casa onde a gente mora, passada para o nome dela, com a assinatura do meu marido.",
    ]
    partes = []
    for n in range(1, TOTAL_PARTES + 1):
        partes.append({
            "numero": n,
            "hook": "Minha sogra jogou meu bolo de casamento no lixo.",
            "personagens_hook": ["protagonista"],
            "prompt_imagem_hook": prompt,
            "cenas": [
                {"narracao": t, "bloco": "escalada", "personagens": ["protagonista"], "prompt_imagem": prompt}
                for t in narracoes
            ],
            "cliffhanger": "Quando eu mostrei o papel na mesa, meu marido abriu a boca e disse uma coisa que ninguém esperava.",
            "pergunta_engajamento": "Você perdoaria?",
            "legenda_post": f"Parte {n} — o que ela fez eu nunca vou esquecer.",
            "hashtags": ["novelinha", "historiasreais", "sogra", "familia", "drama"],
        })
    return {
        "titulo": f"[DRY RUN] {ARQUETIPOS[arquetipo]}",
        "nome_protagonista": "Rosana",
        "logline": "Teste da esteira sem API.",
        "personagens": [{"papel": "protagonista", "nome": "Rosana"}, {"papel": "marido", "nome": "Marcos"}],
        "tipo_justica": "prova_documental",
        "envolve_policia": False,
        "plano_da_virada": "Teste da esteira sem API.",
        "partes": partes,
    }


def normalizar_partes(roteiro: dict) -> list[str]:
    """Confere a estrutura e renumera as partes pela ordem, para os arquivos não se sobrescreverem."""
    avisos = []
    partes = roteiro["partes"]
    if len(partes) != TOTAL_PARTES:
        avisos.append(f"{len(partes)} partes (alvo {TOTAL_PARTES})")
    numeros = [p.get("numero") for p in partes]
    esperado = list(range(1, len(partes) + 1))
    if numeros != esperado:
        avisos.append(f"partes numeradas {numeros}; renumeradas para {esperado}")
        for n, p in zip(esperado, partes):
            p["numero"] = n
    return avisos


def normalizar_papeis(roteiro: dict, papeis: list[str]) -> list[str]:
    """Converte 'personagens'/'personagens_hook' de texto ("protagonista, sogra") para lista de papéis."""
    avisos = []
    for p in roteiro["partes"]:
        alvos = [(p, "personagens_hook", f"Parte {p['numero']} hook")]
        alvos += [(c, "personagens", f"Parte {p['numero']} cena {i}") for i, c in enumerate(p["cenas"], start=1)]
        for obj, chave, onde in alvos:
            valor = obj.get(chave, [])
            itens = valor if isinstance(valor, list) else re.split(r"[,;]", valor)
            itens = [s.strip().lower() for s in itens if s.strip()]
            desconhecidos = [s for s in itens if s not in papeis]
            if desconhecidos:
                avisos.append(f"{onde}: papéis fora das fichas ignorados: {', '.join(desconhecidos)}")
            validos = list(dict.fromkeys(s for s in itens if s in papeis))
            if len(validos) > MAX_PERSONAGENS_IMAGEM:
                avisos.append(f"{onde}: {len(validos)} personagens na imagem; mantidos os {MAX_PERSONAGENS_IMAGEM} primeiros")
                validos = validos[:MAX_PERSONAGENS_IMAGEM]
            obj[chave] = validos
    return avisos


def montar_segmentos(parte: dict, cta: str, total_partes: int) -> list[dict]:
    """Cada trecho falado com a cena cuja imagem fica na tela enquanto ele é narrado.

    cena 0 = imagem própria do hook (prompt_imagem_hook); cliffhanger e CTA usam a da última cena.
    """
    ultima = len(parte["cenas"])
    segmentos = [{"tipo": "hook", "texto": parte["hook"], "cena": 0}]
    segmentos += [
        {"tipo": "cena", "texto": c["narracao"], "cena": i}
        for i, c in enumerate(parte["cenas"], start=1)
    ]
    segmentos.append({"tipo": "cliffhanger", "texto": parte["cliffhanger"], "cena": ultima})
    if parte["numero"] < total_partes:
        segmentos.append({"tipo": "cta", "texto": CTA[cta].format(proxima=parte["numero"] + 1), "cena": ultima})
        segmentos.append({"tipo": "pergunta", "texto": parte["pergunta_engajamento"], "cena": ultima})
    else:
        segmentos.append({"tipo": "fechamento", "texto": FECHAMENTO, "cena": ultima})
    return segmentos


def montar_narracao(parte: dict) -> str:
    """Texto final que vai para o TTS: todos os segmentos, na ordem."""
    return "\n\n".join(s["texto"] for s in parte["segmentos"])


def validar(roteiro: dict) -> list[str]:
    avisos = []
    for p in roteiro["partes"]:
        n = contar_palavras(montar_narracao(p))
        segundos = n / PALAVRAS_POR_SEGUNDO
        if not (MIN_PALAVRAS <= n <= MAX_PALAVRAS):
            avisos.append(f"Parte {p['numero']}: {n} palavras (alvo {MIN_PALAVRAS}-{MAX_PALAVRAS})")
        if not (MIN_SEGUNDOS <= segundos <= MAX_SEGUNDOS):
            avisos.append(f"Parte {p['numero']}: ~{segundos:.0f}s estimados (alvo {MIN_SEGUNDOS}-{MAX_SEGUNDOS}s)")
        if not (MIN_CENAS <= len(p["cenas"]) <= MAX_CENAS):
            avisos.append(f"Parte {p['numero']}: {len(p['cenas'])} cenas (alvo {MIN_CENAS}-{MAX_CENAS})")
        inicio = p["hook"].strip().lstrip("\"'“—-– ").lower()
        if HOOK_FRACO.match(inicio):
            avisos.append(f"Parte {p['numero']}: hook fraco -> {p['hook'][:60]}")
        palavras_hook = contar_palavras(p["hook"])
        if palavras_hook > MAX_PALAVRAS_HOOK:
            avisos.append(f"Parte {p['numero']}: hook com {palavras_hook} palavras (bíblia: até {MAX_PALAVRAS_HOOK})")
    return avisos


def imagens_da_parte(p: dict) -> list[tuple[int, list[str], str]]:
    """(número da cena, papéis na imagem, prompt); cena 0 = hook (roteiros antigos não têm)."""
    imagens = [(0, p.get("personagens_hook", []), p["prompt_imagem_hook"])] if "prompt_imagem_hook" in p else []
    imagens +=[(i, c.get("personagens", []), c["prompt_imagem"]) for i, c in enumerate(p["cenas"], start=1)]
    return imagens


def validar_regras(roteiro: dict, fichas: dict[str, str], anteriores: list[dict]) -> list[str]:
    """Regras da bíblia que dependem das fichas e do histórico."""
    avisos = []
    for p in roteiro["partes"]:
        for i, papeis, prompt in imagens_da_parte(p):
            onde = f"Parte {p['numero']} cena {i}" if i else f"Parte {p['numero']} hook"
            for papel in papeis:
                if fichas.get(papel) and fichas[papel] not in prompt:
                    avisos.append(f"{onde}: prompt de imagem sem a ficha exata de '{papel}'")
            if CRIANCAS.search(prompt):
                avisos.append(f"{onde}: imagem com criança ({CRIANCAS.search(prompt).group(0)})")
            for papel, padrao in CITADO_SEM_FICHA.items():
                m = padrao.search(prompt)
                if m and papel not in papeis:
                    avisos.append(f"{onde}: prompt cita '{m.group(0)}' mas '{papel}' não está em personagens (sai com outro rosto)")
    final = roteiro["partes"][-1]["cliffhanger"]
    if PROVERBIO.search(final):
        avisos.append(f"Parte {roteiro['partes'][-1]['numero']}: desfecho em provérbio -> {final[:60]}")

    recentes = anteriores[-JANELA_JUSTICA:]
    tipo = roteiro.get("tipo_justica")
    usados = [r["_pasta"] for r in recentes if r.get("tipo_justica") == tipo]
    if tipo and usados:
        avisos.append(f"tipo de justiça '{tipo}' repetido de {', '.join(usados)}")
    if usou_policia(roteiro) and any(usou_policia(r) for r in recentes):
        avisos.append("polícia/prisão de novo (bíblia: no máximo 1 a cada 3 histórias)")

    nomes_novos = nomes_de(roteiro)
    for r in anteriores[-MAX_HISTORICO_NOMES:]:
        repetidos = nomes_novos & nomes_de(r)
        if repetidos:
            avisos.append(f"nomes repetidos de {r['_pasta']}: {', '.join(sorted(repetidos))}")
    return avisos


def texto_historia(roteiro: dict) -> str:
    return " ".join(
        " ".join([p["hook"], *[c["narracao"] for c in p["cenas"]], p["cliffhanger"]])
        for p in roteiro["partes"]
    )


def jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0


def comparar_com_anteriores(roteiro: dict, anteriores: list[dict]) -> tuple[list[str], str | None]:
    """Avisa se o roteiro novo ficou parecido demais com algum anterior (premissa ou frases).

    Nomes repetidos ficam em validar_regras, que olha todos os personagens.
    """
    def premissa(r):
        return {w for w in palavras_normalizadas(f"{r['titulo']} {r['logline']} {r.get('plano_da_virada', '')}")
                if len(w) > 2 and w not in STOPWORDS}

    def trigramas(r):
        w = palavras_normalizadas(texto_historia(r))
        return set(zip(w, w[1:], w[2:]))

    avisos, mais_parecido = [], None
    prem_novo, tri_novo = premissa(roteiro), trigramas(roteiro)
    for r in anteriores:
        sp = jaccard(prem_novo, premissa(r))
        st = jaccard(tri_novo, trigramas(r))
        if sp > LIMIAR_PREMISSA:
            avisos.append(f"premissa parecida com {r['_pasta']} (similaridade {sp:.2f})")
        if st > LIMIAR_TEXTO:
            avisos.append(f"frases reaproveitadas de {r['_pasta']} (similaridade {st:.2f})")
        if mais_parecido is None or max(sp, st) > mais_parecido[0]:
            mais_parecido = (max(sp, st), r["_pasta"], sp, st)
    resumo = None
    if mais_parecido:
        _, pasta, sp, st = mais_parecido
        resumo = f"Mais parecido: {pasta} (premissa {sp:.2f}, frases {st:.2f})"
    return avisos, resumo


def pasta_livre(base: Path) -> Path:
    """Nunca sobrescreve: se a pasta já existe, usa -2, -3..."""
    pasta, n = base, 2
    while pasta.exists():
        pasta = base.with_name(f"{base.name}-{n}")
        n += 1
    return pasta


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--arquetipo", choices=ARQUETIPOS, required=True)
    ap.add_argument("--cta", choices=CTA, default="A")
    ap.add_argument("--modelo", default=None, help="padrão: GEMINI_MODEL do .env ou gemini-3.8-flash")
    ap.add_argument("--dry-run", action="store_true", help="não chama a API; usa um roteiro de exemplo")
    args = ap.parse_args()

    load_dotenv(RAIZ / ".env")
    modelo = args.modelo or os.environ.get("GEMINI_MODEL", "gemini-3.8-flash")
    anteriores = historias_anteriores()
    bible = BIBLE.read_text(encoding="utf-8")
    fichas, justicas = ler_fichas(bible), ler_tipos_justica(bible)
    if "protagonista" not in fichas or not justicas:
        print("bible.md sem fichas visuais ou tipos de justiça no formato `id` esperado.", file=sys.stderr)
        return 1

    if args.dry_run:
        roteiro = exemplo_dry_run(args.arquetipo, fichas)
        roteiro["dry_run"] = True
    else:
        if os.environ.get("GEMINI_API_KEY", "cole_sua_chave_aqui") == "cole_sua_chave_aqui":
            print("Falta GEMINI_API_KEY no .env (veja .env.example).", file=sys.stderr)
            return 1
        from google.genai import errors
        print(f"Gerando com {modelo} ({len(anteriores)} histórias anteriores no contexto)...")
        try:
            roteiro = gerar_com_gemini(
                montar_prompt(args.arquetipo, args.cta, anteriores), modelo,
                montar_esquema(list(fichas), justicas),
            )
        except errors.APIError as e:
            print(f"Erro da API ({e.code} {e.status}): {e.message}", file=sys.stderr)
            return 1
        except ErroGeracao as e:
            print(f"Erro na geração: {e}", file=sys.stderr)
            return 1
        roteiro["modelo"] = modelo

    roteiro["arquetipo"] = args.arquetipo
    roteiro["cta"] = args.cta
    roteiro["data"] = date.today().isoformat()

    avisos = normalizar_partes(roteiro)
    avisos += normalizar_papeis(roteiro, list(fichas))
    total = len(roteiro["partes"])
    for p in roteiro["partes"]:
        p["segmentos"] = montar_segmentos(p, args.cta, total)
    avisos += validar(roteiro)
    avisos += validar_regras(roteiro, fichas, anteriores)
    avisos_sim, resumo_sim = comparar_com_anteriores(roteiro, anteriores)
    avisos += avisos_sim
    roteiro["avisos"] = avisos

    pasta = pasta_livre(OUTPUT / f"{roteiro['data']}-{slugify(roteiro['titulo'])}")
    pasta.mkdir(parents=True)

    (pasta / "roteiro.json").write_text(json.dumps(roteiro, ensure_ascii=False, indent=2), encoding="utf-8")
    for p in roteiro["partes"]:
        (pasta / f"parte_{p['numero']}.txt").write_text(montar_narracao(p), encoding="utf-8")

    print(f"Título: {roteiro['titulo']}")
    print(f"Pasta:  {pasta.relative_to(RAIZ)}")
    for p in roteiro["partes"]:
        n = contar_palavras(montar_narracao(p))
        print(f"  Parte {p['numero']}: {n} palavras (~{n / PALAVRAS_POR_SEGUNDO:.0f}s), {len(p['cenas'])} cenas")
        print(f"    hook: {p['hook']}")
        print(f"    cliffhanger: {p['cliffhanger']}")
    if resumo_sim:
        print(f"  {resumo_sim}")
    for a in avisos:
        print(f"  AVISO: {a}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
