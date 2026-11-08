"""
Etapa 1 da esteira: gera o roteiro de uma história em 2 partes (motor de ironia dramática, bíblia).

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
import subprocess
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

# Final enxuto (bíblia, "CTA"): voz curta depois do cliffhanger; a pergunta vai no post e no comentário fixado.
CTA = {
    "A": "Parte {proxima} no perfil.",
    "B": "Comenta JUSTIÇA pra Parte {proxima}.",
}
CARTELA_CTA = {"A": "PARTE {proxima} NO PERFIL", "B": "COMENTA JUSTIÇA"}
FECHAMENTO = "Se você passou por algo parecido, comenta aqui."

TOTAL_PARTES = 2   # bíblia, "Estrutura" (2026-11-08; antes 3 partes, tag biblia-misterio-v1)
MIN_CENAS, MAX_CENAS = 6, 9

# Limites valem para a narração final de cada parte (o que a voz fala, já com CTA e pergunta).
MIN_PALAVRAS, MAX_PALAVRAS = 195, 260   # narração (alternativa): 75 a 100 s a ~2,6 palavras/s
MIN_SEGUNDOS, MAX_SEGUNDOS = 75, 100
# Narração com falas (2026-10-25): 2,55-2,77 palavras/s medidas (pausas em volta das falas e vozes mais lentas;
# só a Francisca dava 2,78-2,81). Mudou voz/velocidade? Remeça.
PALAVRAS_POR_SEGUNDO = 2.6
MAX_PALAVRAS_HOOK = 9     # bíblia: hook com até 9 palavras (~3s)
MAX_SEGUNDOS_HOOK = 3.8
MIN_FIDELIDADE_CONVERSAO = 0.9   # roteiro em etapas: a conversão para JSON não pode reescrever o texto aprovado
MAX_PALAVRAS_PERGUNTA_TELA = 6   # bíblia: pergunta do hook no alto da tela   # tolerância na voz real: hooks de 9 palavras mediram 3,5-3,6s (com o silêncio do fim do trecho)
# O código acrescenta só o CTA curto depois do cliffhanger; o modelo escreve o resto.
RESERVA_CTA = 4   # final enxuto: só "Parte 2 no perfil." depois do cliffhanger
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
TIPOS_FALA = ["em_cena", "contraplano", "aparte"]   # bíblia, "Formato diálogo" (decide a imagem e o lip-sync)
TEMAS = ["realista", "frutas"]          # fichas visuais na bíblia: "Fichas visuais" / "Fichas visuais frutas"
FORMATOS = ["narracao", "dialogo"]      # bíblia: "Formato diálogo"

# Formato diálogo: uma fala por cena (= uma troca de imagem). A voz com emoção do Gemini TTS fala devagar
# (~1,5 palavra/s medido em 2026-10-23), por isso bem menos palavras que a narração.
# Motor de ironia dramática (bíblia, "Formato diálogo", 2026-11-08): 20 a 28 falas, 75 a 100 s por parte a ~1,9
# palavra/s (Gemini TTS medido em 2026-10-26: 1,8-2,3).
MIN_FALAS, MAX_FALAS = 20, 28
MIN_PALAVRAS_DIALOGO, MAX_PALAVRAS_DIALOGO = 150, 190
MAX_PALAVRAS_FALA_DIALOGO = 15
MIN_PALAVRAS_APARTE, MAX_PALAVRAS_APARTE = 20, 35   # abertura da Parte 1 em aparte (exceção do hook)
ALVO_FALA_EM_CENA = 0.6   # fração das falas que mostram quem fala (padrão; config.yaml sobrepõe)
MAX_PALAVRAS_FALA = 12    # formato narração: falas curtas entre a narração ("Regras de fala")
MAX_FRACAO_FALA = 0.30   # bíblia, "Regras de fala": no máximo 30% das palavras de cada parte em falas
MIN_FALAS_PARTE, MAX_FALAS_PARTE = 3, 5   # bíblia: de 3 a 5 falas por parte
CITACAO = re.compile(r"[\"“”]|(?<!\w)'[^']{3,}'")   # fala entre aspas dentro da narração (sairia na voz da narradora)
MARCA_FALA = "[FALA]"    # na narração da cena, onde entra cada fala (formato narração)
MAX_PERSONAGENS_IMAGEM = 2
CRIANCAS = re.compile(r"\b(child|children|kid|kids|boy|boys|girl|girls|baby|toddler|teen|teenager)\b", re.I)
SEM_CRIANCAS = re.compile(r"\bno (child|children|kids|babies|toddlers|teens|teenagers)\b", re.I)
POLICIA = re.compile(r"pol[ií]cia|policia|delegad|viatura|pris[aã]o|algema", re.I)
PROVERBIO = re.compile(r"justiça (tarda|sempre|não falha)|mentira tem perna|aqui se faz", re.I)
# O canal é animação 3D: prompt pedindo foto ou realismo sai fora da identidade visual.
# ("photograph" sozinho fica de fora: a ficha do patriarca é um porta-retrato, "old framed photograph".)
FOTOREALISTA = re.compile(r"photo-?realistic|realistic photo|cinematic photo|\bDSLR\b|\b35 ?mm\b|film grain", re.I)
# Personagem citado pelo parentesco no prompt sem estar em "personagens": sai sem referência, com outro rosto.
CITADO_SEM_FICHA = {
    "protagonista": re.compile(r"\b(his|the) wife\b|daughter-in-law|\bthe protagonist\b", re.I),
    "sogra": re.compile(r"mother-in-law", re.I),
    "marido": re.compile(r"\b(her|the) husband\b|\bson-in-law\b", re.I),
}
NAO_NOMES = {"Dona", "Seu", "Parte", "Deus", "Doutor", "Doutora"}

TENTATIVAS_API = 5
CODIGOS_TRANSITORIOS = {429, 500, 503}
# Interactions API (TTS, Lyria): o SDK refaz 429 sozinho e dorme o Retry-After inteiro, sem teto (horas, quando
# a cota diária acaba; medido em 2026-10-24). Só 500/503 ficam com o SDK; 429 sobe para o nosso retry.
HTTP_INTERACTIONS = {"timeout": 120_000, "retry_options": {"attempts": 1, "http_status_codes": [500, 503]}}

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


def ler_itens(bible: str, secao: str) -> dict[str, str]:
    """id -> texto entre aspas, de uma seção da bíblia no formato `- \\`id\\` — Nome (...):` + "texto"."""
    return dict(re.findall(r'^- `(\w+)` — [^\n]+?:\s*\n\s+"([^"]+)"', secao_bible(bible, secao), re.M))


def secao_fichas(tema: str = "realista") -> str:
    return "Fichas visuais" if tema == "realista" else f"Fichas visuais {tema}"


def ler_fichas(bible: str, tema: str = "realista") -> dict[str, str]:
    """papel -> prompt visual fixo, da seção 'Fichas visuais' (ou 'Fichas visuais <tema>') da bíblia."""
    return ler_itens(bible, secao_fichas(tema))


def ler_estilos(bible: str, tema: str = "realista") -> dict[str, str]:
    """'cena' e 'referencia' -> sufixo de render do tema, da seção 'Estilo de render' da bíblia."""
    itens = ler_itens(bible, "Estilo de render")
    fim = "" if tema == "realista" else f"_{tema}"
    return {chave: itens[chave + fim] for chave in ("cena", "referencia") if chave + fim in itens}


def ler_vozes(bible: str) -> dict[str, tuple[str, str, str]]:
    """papel -> (voz, rate, pitch) do edge-tts, da seção 'Vozes (elenco fixo)' da bíblia."""
    vozes = {}
    for papel, texto in ler_itens(bible, "Vozes (elenco fixo)").items():
        campos = [c.strip() for c in texto.split("|")]
        if len(campos) == 3:
            vozes[papel] = tuple(campos)
    return vozes


def ler_cores_falas(bible: str) -> dict[str, str]:
    """papel -> cor #RRGGBB da legenda das falas, da seção 'Cores das falas' da bíblia."""
    return {p: c for p, c in ler_itens(bible, "Cores das falas").items() if re.fullmatch(r"#[0-9A-Fa-f]{6}", c)}


def ler_familias(bible: str, tema: str = "realista") -> dict[str, str]:
    """papel -> família, do cabeçalho das fichas do tema ("(família pimenta; ...)"). Vazio se o tema não tem."""
    return dict(re.findall(r"^- `(\w+)` — [^(\n]*\(família (\w+)", secao_bible(bible, secao_fichas(tema)), re.M))


RELACAO = re.compile(r"\b([A-ZÀ-Ú][\w-]*(?: [A-ZÀ-Ú][\w-]*)?) (?:é|era) (?:a |o )?(mãe|pai|filho|filha|irmão|irmã)"
                     r" d[aoe]s? ([A-ZÀ-Ú][\w-]*(?: [A-ZÀ-Ú][\w-]*)?)")


def validar_familias(bible: str, tema: str, roteiro: dict | None = None) -> list[str]:
    """Parentesco coerente com a família das fichas (seção "Parentescos"). Erros, não avisos: param a esteira.

    1) Bíblia: cada parentesco fixo pelos papéis liga fichas da mesma família.
    2) Roteiro: frases "X é mãe/pai/filho/irmão de Y" com personagens de famílias diferentes.
    """
    familias = ler_familias(bible, tema)
    if not familias:
        return []
    erros = []
    for papel, parentes in ler_itens(bible, "Parentescos (fixos pelos papéis)").items():
        for parente in (p.strip() for p in parentes.split(",") if p.strip()):
            if familias.get(papel) != familias.get(parente):
                erros.append(f"bíblia: '{papel}' ({familias.get(papel)}) e '{parente}' ({familias.get(parente)}) são "
                             f"parentes pelos papéis, mas de famílias diferentes")
    if roteiro:
        papel_do_nome = {p["nome"].lower(): p["papel"] for p in roteiro.get("personagens", [])}
        textos = [s["texto"] for p in roteiro["partes"] for s in p.get("segmentos", [])]
        for texto in textos:
            for a, relacao, b in RELACAO.findall(texto):
                pa, pb = papel_do_nome.get(a.lower()), papel_do_nome.get(b.lower())
                if pa and pb and familias.get(pa, "nenhuma") != familias.get(pb, "nenhuma"):
                    erros.append(f"roteiro: \"{a} é {relacao} de {b}\", mas {pa} é da família "
                                 f"{familias.get(pa, 'nenhuma')} e {pb} da família {familias.get(pb, 'nenhuma')}")
    return erros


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
    # Falas da cena também em texto (mesmo motivo): "cunhada: texto || aliada: texto"; o código converte em
    # normalizar_falas(). A narração marca com [FALA] onde cada fala entra.
    falas = {
        "type": "string",
        "description": f"falas de outros personagens nesta cena, na ordem, no formato 'papel: texto' separadas por "
                       f"' || ' (papéis: {', '.join(papeis + ['figurante'])}). Vazio se não houver fala.",
    }
    # Texto e não enum: enum dentro de cada parte + minItems/maxItems na lista de partes dá 400 genérico (armadilha
    # do CLAUDE.md); normalizar_falas() confere o papel.
    falante = {"type": "string", "description": f"quem diz: protagonista (a narradora) ou um destes papéis: "
                                                f"{', '.join(papeis + ['figurante'])}"}
    cena = objeto({
        "narracao": texto,
        "falas": falas,
        "bloco": {"type": "string", "enum": BLOCOS},
        "personagens": papeis_imagem,
        "prompt_imagem": texto,
    })
    parte = objeto({
        "numero": {"type": "integer", "minimum": 1, "maximum": TOTAL_PARTES},
        "hook": texto,
        "falante_hook": falante,
        "personagens_hook": papeis_imagem,
        "prompt_imagem_hook": texto,
        # Sem minItems/maxItems: com "pergunta_tela" o esquema passou de novo do limite de complexidade (400 genérico;
        # bisseção de 2026-10-25). A quantidade (MIN_CENAS a MAX_CENAS) vai no prompt e em validar().
        "cenas": {"type": "array", "items": cena},
        "cliffhanger": texto,
        "falante_cliffhanger": falante,
        "pergunta_tela": texto,
        "pergunta_engajamento": texto,
        "legenda_post": texto,
        # Sem minItems/maxItems: com o campo "falas" o esquema passou do limite de complexidade da API (400 genérico;
        # tirar os limites de qualquer lista resolve, 2026-10-25). A quantidade (5 a 8) vai no prompt.
        "hashtags": {"type": "array", "items": texto},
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


def montar_esquema_dialogo(papeis: list[str], justicas: list[str]) -> dict:
    """Formato diálogo: cada cena é uma fala, com sua imagem ou o reuso da imagem de uma fala anterior."""
    texto = {"type": "string"}
    papeis_imagem = {
        "type": "string",
        "description": f"papéis das fichas que aparecem na imagem, separados por vírgula, no máximo "
                       f"{MAX_PERSONAGENS_IMAGEM}, entre: {', '.join(papeis)}. Vazio se nenhum.",
    }
    cena = objeto({
        "cartela_antes": {"type": "string", "description": "passagem de tempo antes da fala, ex.: '3 SEMANAS DEPOIS'; vazio se não há"},
        "falante": {"type": "string", "enum": papeis + ["figurante"]},
        "fala": texto,
        "emocao": {"type": "string", "description": "entrega da fala em inglês curto, ex.: 'mocking, condescending'"},
        "tipo": {"type": "string", "enum": TIPOS_FALA,
                 "description": "em_cena: a imagem mostra quem fala; contraplano: mostra quem reage; aparte: a protagonista olhando para a câmera"},
        "reage": {"type": "string", "description": "papel de quem reage no contraplano; vazio nos outros tipos"},
        "bloco": {"type": "string", "enum": BLOCOS},
        "reusar_imagem": {"type": "integer", "minimum": 0,
                          "description": "número de uma cena ANTERIOR desta parte cuja imagem se repete (plano e contraplano); 0 = imagem nova"},
        "personagens": papeis_imagem,
        "prompt_imagem": {"type": "string", "description": "vazio quando reusar_imagem > 0"},
    })
    parte = objeto({
        "numero": {"type": "integer", "minimum": 1, "maximum": TOTAL_PARTES},
        # Sem minItems/maxItems aqui: com 16-22 itens x os enums da cena a API recusa o esquema
        # (400 INVALID_ARGUMENT genérico; bisseção em 2026-10-23). A quantidade é pedida no prompt
        # e conferida em validar_dialogo().
        "cenas": {"type": "array", "items": cena},
        "pergunta_tela": texto,
        "pergunta_engajamento": texto,
        "legenda_post": texto,
        "hashtags": {"type": "array", "minItems": 5, "maxItems": 8, "items": texto},
    })
    personagem = objeto({
        "papel": {"type": "string", "enum": papeis + ["figurante"]},
        "nome": texto,
    })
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


def codigo_http(e) -> int | None:
    """Status HTTP do erro: `code` em google.genai.errors, `status_code` nos erros da Interactions API."""
    codigo = getattr(e, "code", None) or getattr(e, "status_code", None)
    return codigo if isinstance(codigo, int) else None


def cota_diaria_esgotada(e) -> bool:
    msg = str(getattr(e, "message", None) or e)
    return codigo_http(e) == 429 and bool(re.search(r"per day|PerDay|retry in \d+h", msg))


def erro_transitorio(e) -> bool:
    """Vale tentar de novo? 500/503 sim; 429 só se for limite por minuto.

    Cota zerada (free tier sem acesso ao modelo) ou cota diária esgotada não voltam esperando segundos.
    """
    codigo = codigo_http(e)
    if codigo not in CODIGOS_TRANSITORIOS:
        return False
    if codigo != 429:
        return True
    msg = str(getattr(e, "message", None) or e)
    return "limit: 0" not in msg and not cota_diaria_esgotada(e)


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


def bloco_historico(anteriores: list[dict], tema: str = "realista") -> str:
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
    # No tema frutas o elenco é fixo (Dona Pimenta, Chuchu...): nomes se repetem de propósito.
    restricoes = [] if tema == "frutas" else [
        f"- Nomes já usados (NÃO use nenhum, para nenhum personagem): {', '.join(nomes)}."]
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


def regra_nomes(tema: str) -> str:
    return ('Os personagens são chamados pelo nome da fruta/legume da ficha ("Dona Pimenta", "Chuchu").'
            if tema == "frutas" else "Nomes de personagens brasileiros comuns.")


def bloco_inspiracao(inspiracao: str) -> str:
    if not inspiracao.strip():
        return ""
    return (
        "\nESTRUTURA DE REFERÊNCIA (de um vídeo de sucesso do nicho). Use as MESMAS batidas, o mesmo tipo de\n"
        "conflito e o mesmo tipo de virada, mas com fatos, objetos, cenários, nomes e falas NOSSOS: nada de\n"
        "copiar frases, situações específicas ou detalhes reconhecíveis (risco de conteúdo não original).\n"
        f"=== REFERÊNCIA ===\n{inspiracao.strip()}\n=== FIM DA REFERÊNCIA ===\n"
    )


def montar_prompt(arquetipo: str, cta: str, anteriores: list[dict], estilo_cena: str, tema: str = "realista",
                  inspiracao: str = "") -> str:
    bible = BIBLE.read_text(encoding="utf-8")
    exemplo_cta = CTA[cta].format(proxima=2)
    return f"""Você é o roteirista do canal "Histórias que Ninguém Conta".
Siga rigorosamente a bíblia do canal abaixo. Ela não é sugestão, é regra.

=== BÍBLIA DO CANAL ===
{bible}
=== FIM DA BÍBLIA ===
{bloco_historico(anteriores, tema)}{bloco_inspiracao(inspiracao)}
TAREFA: escreva UMA história original do arquétipo "{ARQUETIPOS[arquetipo]}", em {TOTAL_PARTES} partes,
com as fichas da seção "{secao_fichas(tema)}".

Regras de saída:
- Narração em primeira pessoa ("eu"), português do Brasil, frases curtas.
- Cada parte tem entre {ALVO_MIN} e {ALVO_MAX} palavras de narração no total, mirando em
  {ALVO_MEIO} (somando hook + todas as cenas + cliffhanger). Abaixo de {ALVO_MIN} o vídeo fica
  com menos de 60 segundos e não monetiza; a Parte {TOTAL_PARTES} também precisa desse tamanho.
  O total INCLUI as falas. Para acertar, use 8 cenas com cerca de 17 palavras de narração cada (2 frases)
  mais {MIN_FALAS_PARTE} a {MAX_FALAS_PARTE} falas curtas na parte, hook com até {MAX_PALAVRAS_HOOK} palavras e cliffhanger com até
  20 palavras. Passar de {ALVO_MAX} palavras deixa o vídeo com mais de 90 segundos.
- "personagens": todos os personagens com nome na história, cada um com o "papel" da ficha
  visual da bíblia (ou "figurante" para autoridades e personagens sem ficha) e o "nome".
- "tipo_justica": o tipo principal de justiça (lista da bíblia); "envolve_policia": se há
  polícia, delegado ou prisão em qualquer parte.
- FALAS (seção "Vozes (elenco fixo)" da bíblia): a protagonista narra, mas os outros personagens falam
  com a própria voz nos momentos de humilhação, acusação e revelação. Siga as "Regras de fala": DE
  {MIN_FALAS_PARTE} A {MAX_FALAS_PARTE} FALAS POR PARTE (cerca de 15% a 25% das palavras); cada fala com até {MAX_PALAVRAS_FALA} palavras; nunca duas
  falas seguidas sem narração entre elas; no máximo {int(MAX_FRACAO_FALA * 100)}% das palavras em falas; contexto e
  transição sempre narrados; CTA e pergunta nunca são fala. Nas Partes 1 e 2, o hook OU o cliffhanger é
  dito pela vilã. Tudo o que um personagem diz é fala: NUNCA cite ninguém entre aspas na narração
  ("ele disse: '...'"), porque a narração sai na voz da protagonista. A narração não pode contradizer a
  fala (se ela conta que o marido ficou calado, ele não fala naquela cena). Em cada cena:
    "falas": as falas da cena no formato "papel: texto", separadas por " || " (vazio se não houver);
    na "narracao", marque com [FALA] o ponto exato em que cada fala entra, na mesma ordem.
  Exemplo de cena: "narracao": "Ela entrou na cozinha sem bater e olhou o bolo. [FALA] Eu engoli o choro
  e continuei mexendo a panela.", "falas": "sogra: Isso aí é doce de pobre, minha filha."
  Quem fala aparece na imagem: inclua o falante em "personagens" da cena (de preferência em close).
  "falante_hook" e "falante_cliffhanger": quem diz o hook e o cliffhanger ("protagonista" quando é a
  narradora; pode ser a vilã abrindo a parte com a frase cruel).
- Cada parte tem de {MIN_CENAS} a {MAX_CENAS} cenas. Cada cena tem:
    "narracao": o texto narrado daquela cena (com [FALA] onde entram as falas),
    "bloco": o bloco da estrutura a que a cena pertence ({", ".join(BLOCOS)}),
    "personagens": os papéis (ids das fichas, ex.: "protagonista, sogra") que APARECEM na imagem,
      separados por vírgula, no máximo {MAX_PERSONAGENS_IMAGEM}; texto vazio quando a imagem mostra
      só objeto ou cenário. Nunca nomes de pessoas aqui, só os ids das fichas,
    "prompt_imagem": prompt em INGLÊS para gerar a imagem da cena. Começa com a ficha visual
      de cada papel em "personagens", copiada EXATAMENTE da seção "{secao_fichas(tema)}" da bíblia e na mesma ordem; depois o
      enquadramento do bloco (tabela "Direção de câmera"); depois a ação e o cenário; termina
      EXATAMENTE com o sufixo de render `cena` da bíblia:
      "{estilo_cena}".
      Nunca descreva no prompt um personagem com ficha de outro jeito que não a ficha. Nunca peça
      foto, "photorealistic" ou "realistic": o canal é animação 3D e o sufixo já define isso.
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
- Nenhuma imagem mostra criança. Quando a imagem mostra papel, documento, carta, tela de celular ou placa,
  o prompt diz "with illegible blurred text": sem isso o modelo de imagem escreve palavras reais.
  Quando o documento é o assunto da imagem, mostre-o dobrado ou virado (verso), com selo ou carimbo em foco,
  e nunca peça nome ou título escrito nele. Carros e caminhonetes: "generic, no badges, no emblems".
- Close de objeto ("insert shot of the object"): o objeto sozinho, apoiado numa superfície, e o prompt diz
  "no hands, no people": mão segurando o objeto sai humana, e o modelo de vídeo inventa a pessoa dona da mão.
- Cena de multidão ou feira: diga que a multidão é de personagens do tema (no tema frutas, frutas e legumes
  adultos), nunca "people" ou "crowd" sozinho.
- "plano_da_virada" (não é narrado): em 2 a 4 frases, o segredo, a prova e como a justiça
  acontece. Escreva-o antes das partes e mantenha os MESMOS fatos nas 3 partes: a Parte 3
  resolve com o que foi plantado nas Partes 1 e 2, sem trocar a natureza do golpe ou do segredo.
- O "hook" é a primeira frase da parte, seguindo as regras de hook da bíblia.
  Na Parte 2 e 3, o hook retoma o cliffhanger anterior sem recapitular tudo.
  A narração da cena 1 continua a partir do hook; não repita o hook nela.
- O "cliffhanger" das partes 1 e 2 corta no pior momento. Na parte {TOTAL_PARTES} é o desfecho
  com a virada/justiça.
- "pergunta_tela": a pergunta que fica no alto da tela nos 3 primeiros segundos (regras de hook da bíblia):
  até {MAX_PALAVRAS_PERGUNTA_TELA} palavras, termina em "?", é a dúvida que o hook abre, sem entregar a resposta.
- "pergunta_engajamento": uma pergunta de opinião curta para os comentários.
- "legenda_post": texto da descrição do post (1 a 2 linhas), sem hashtags.
- "hashtags": 5 a 8 hashtags em pt-BR, sem o símbolo #.
- NÃO inclua o CTA dentro da narração. O cliffhanger é a ÚLTIMA fala da parte: depois dele o código só
  acrescenta a voz curta "{exemplo_cta}" (na última parte, nada). A pergunta de engajamento não é falada:
  vai na legenda do post e no comentário fixado.
- {regra_nomes(tema)} Nada de marcas, famosos ou novelas reais.
"""


def montar_prompt_dialogo(arquetipo: str, anteriores: list[dict], tema: str, estilo_cena: str) -> str:
    bible = BIBLE.read_text(encoding="utf-8")
    return f"""Você é o roteirista do canal "Histórias que Ninguém Conta".
Siga rigorosamente a bíblia do canal abaixo. Ela não é sugestão, é regra.

=== BÍBLIA DO CANAL ===
{bible}
=== FIM DA BÍBLIA ===
{bloco_historico(anteriores, tema)}
TAREFA: escreva UMA história original do arquétipo "{ARQUETIPOS[arquetipo]}", em {TOTAL_PARTES} partes,
no FORMATO DIÁLOGO da bíblia (sem narradora) e com as fichas da seção "{secao_fichas(tema)}".

Regras de saída:
- Cada cena é UMA fala: "falante" (papel da ficha ou "figurante"), "fala" (português do Brasil coloquial,
  4 a {MAX_PALAVRAS_FALA} palavras) e "emocao" (entrega em inglês curto). {MIN_FALAS} a {MAX_FALAS} falas por parte,
  {MIN_PALAVRAS_DIALOGO} a {MAX_PALAVRAS_DIALOGO} palavras de fala por parte no total. Abaixo disso o vídeo fica com menos
  de 60 segundos e não monetiza.
- A história inteira se entende só pelas falas: os personagens se chamam pelo nome, reagem, interrompem,
  revelam. Ninguém narra. Sem fala de "pensamento".
- Motor de ironia dramática ("Motor da história" e "Estrutura" da bíblia): a Parte 1 abre com o APARTE da
  protagonista contando o segredo para a câmera e fecha com outro aparte (pergunta + "comenta parte dois pra ver...");
  a Parte 2 abre retomando a tensão em 1 fala e termina no pagamento e na imagem de vitória.
- "tipo" de cada fala: "em_cena" (a imagem mostra quem fala), "contraplano" (a imagem mostra quem escuta reagindo;
  "reage" = papel de quem reage) ou "aparte" (só a protagonista, olhando para a câmera). Nos outros tipos, "reage" = "".
- "cartela_antes": só quando o tempo pula ("3 SEMANAS DEPOIS", "NAQUELA NOITE"), em maiúsculas; senão "".
- Imagem pelo tipo: "em_cena" mostra QUEM FALA, de frente ou três-quartos, boca visível (close ou plano médio);
  "contraplano" mostra QUEM REAGE ("personagens" = o papel de "reage"; quem fala fica fora da imagem); "aparte" é
  close-up da protagonista olhando direto para a câmera ("close-up, she looks straight into the camera"). Para o vai e
  volta, "reusar_imagem" = número de uma cena ANTERIOR da mesma parte cuja imagem se repete (aí "prompt_imagem" fica
  vazio): reuse quando o mesmo personagem volta no mesmo plano; imagem nova (0) quando muda o enquadramento, o lugar
  ou a ação. Mire em 10 a 14 imagens novas por parte.
- "personagens": ids das fichas que APARECEM na imagem, separados por vírgula, no máximo {MAX_PERSONAGENS_IMAGEM}.
- "prompt_imagem" (INGLÊS): começa com a ficha visual de cada papel em "personagens", copiada EXATAMENTE
  da seção "{secao_fichas(tema)}" e na mesma ordem; depois o enquadramento do bloco (tabela "Direção de câmera");
  depois QUEM faz o quê e a emoção da cena (a expressão da ficha é só a padrão); depois o cenário principal
  da história, repetido em todo prompt; termina EXATAMENTE com o sufixo de render da bíblia: "{estilo_cena}".
  Nunca peça foto, "photorealistic" ou "realistic": o canal é animação 3D e o sufixo já define isso.
  Nenhuma imagem mostra criança. Papel, documento, carta, tela de celular ou placa: "with illegible blurred
  text" no prompt (sem isso o modelo de imagem escreve palavras reais). Documento como assunto da imagem:
  dobrado ou virado, selo em foco, nunca nome ou título escrito. Veículos: "generic, no badges, no emblems".
- "bloco": o bloco da estrutura a que a fala pertence ({", ".join(BLOCOS)}).
- "personagens" (da história): todos os personagens que falam ou são citados, com "papel" e "nome".
  "tipo_justica" (lista da bíblia) e "envolve_policia" como na bíblia.
- "plano_da_virada" (não é falado): em 2 a 4 frases, o segredo do público, o gatilho, a revelação e como cada
  vilão paga. Mantenha os MESMOS fatos nas {TOTAL_PARTES} partes.
- "bloco" pela "Estrutura" da bíblia: Parte 1 = abertura "contexto", escada "escalada", gatilho "virada", fecho
  "cliffhanger"; Parte 2 = retomada e degrau "escalada", revelação "virada", pagamento e vitória "desfecho".
- "pergunta_tela": pergunta de até {MAX_PALAVRAS_PERGUNTA_TELA} palavras, terminada em "?", que fica no alto da tela
  nos 3 primeiros segundos: a dúvida que a primeira fala abre, sem entregar a resposta (regras de hook da bíblia).
- "pergunta_engajamento": pergunta de opinião curta para os comentários (vai na legenda do post).
- "legenda_post": texto da descrição do post (1 a 2 linhas), sem hashtags. "hashtags": 5 a 8, sem #.
- {regra_nomes(tema)} Nada de marcas, famosos ou novelas reais.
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


def exemplo_dry_run(arquetipo: str, fichas: dict[str, str], estilo_cena: str) -> dict:
    """Roteiro com tamanho realista para testar a esteira sem gastar chamada de API."""
    prompt = (f"{fichas['protagonista']}, wide establishing shot of the setting, "
              f"standing in a small countryside kitchen, {estilo_cena}")
    # (narração, falas no formato do modelo, personagens): duas cenas com fala, para testar o contrato
    cenas = [
        ("Era sábado de manhã e eu estava na cozinha terminando o bolo quando ela entrou sem bater, olhando tudo de cima a baixo.", "", "protagonista"),
        ("Ela passou o dedo na cobertura e fez cara de nojo. [FALA] Eu fiquei quieta, com a colher parada no ar.",
         "sogra: Isso aí é doce de pobre, minha filha.", "protagonista, sogra"),
        ("Doze anos de casamento me ensinaram que responder só piorava, e o Marcos nunca tomava partido de ninguém.", "", "protagonista"),
        ("No almoço, com a família toda na varanda, ela levantou o copo para todo mundo ouvir. [FALA] Todo mundo riu.",
         "sogra: Um brinde à mulher que meu filho devia ter escolhido.", "sogra"),
        ("Minha cunhada filmou. Eu servi o arroz com a mão tremendo e engoli o choro na frente das crianças.", "", "protagonista"),
        ("Mais tarde, lavando a louça, eu achei no lixo um envelope do cartório com o nome dela e a data de ontem.", "", "protagonista"),
        ("Dentro tinha uma escritura da casa onde a gente mora, passada para o nome dela, com a assinatura do meu marido.", "", "protagonista"),
    ]
    partes = []
    for n in range(1, TOTAL_PARTES + 1):
        partes.append({
            "numero": n,
            "hook": "Minha sogra jogou meu bolo de casamento no lixo.",
            "falante_hook": "protagonista",
            "personagens_hook": ["protagonista"],
            "prompt_imagem_hook": prompt,
            "cenas": [
                {"narracao": t, "falas": f, "bloco": "escalada", "personagens": ps, "prompt_imagem": prompt}
                for t, f, ps in cenas
            ],
            "cliffhanger": "Você nunca vai ser dona de nada aqui.",
            "falante_cliffhanger": "sogra",
            "pergunta_tela": "POR QUE ELA FEZ ISSO?",
            "pergunta_engajamento": "Você perdoaria?",
            "legenda_post": f"Parte {n} — o que ela fez eu nunca vou esquecer.",
            "hashtags": ["novelinha", "historiasreais", "sogra", "familia", "drama"],
        })
    return {
        "titulo": f"[DRY RUN] {ARQUETIPOS[arquetipo]}",
        "nome_protagonista": "Rosana",
        "logline": "Teste da esteira sem API.",
        "personagens": [{"papel": "protagonista", "nome": "Rosana"}, {"papel": "marido", "nome": "Marcos"},
                        {"papel": "sogra", "nome": "Dona Cida"}],
        "tipo_justica": "prova_documental",
        "envolve_policia": False,
        "plano_da_virada": "Teste da esteira sem API.",
        "partes": partes,
    }


def exemplo_dry_run_dialogo(arquetipo: str, fichas: dict[str, str], estilo_cena: str) -> dict:
    """Roteiro de diálogo de exemplo (sem API): 18 falas por parte, com plano e contraplano."""
    fim = estilo_cena
    falas = [
        ("sogra", "Comida de pobre não entra na minha mesa, querida.", "mocking, condescending"),
        ("protagonista", "Eu cozinhei pra família inteira desde as seis da manhã.", "hurt, holding back tears"),
        ("sogra", "E alguém te pediu? <laugh>", "cruel laugh"),
        ("marido", "Mãe, deixa ela... é só um almoço.", "weak, avoiding conflict"),
        ("sogra", "Fica quieto, Batata. Quem manda nessa casa sou eu.", "authoritative"),
        ("protagonista", "Doze anos e você nunca me defendeu.", "crying, voice breaking"),
        ("cunhada", "Ai, que drama. Grava isso, gente!", "mocking, amused"),
        ("aliada", "Psiu! Menina, vem cá no muro. Agora!", "whispering urgently"),
        ("protagonista", "O que foi, Dona Abóbora?", "confused, worried"),
        ("aliada", "Eu vi sua sogra mexendo na sua bolsa.", "whispering, alarmed"),
        ("protagonista", "Na minha bolsa? Pra quê?", "shocked"),
        ("aliada", "Ela escondeu uma caixinha de veludo lá dentro.", "serious, low voice"),
        ("protagonista", "As joias da família... ela quer me acusar.", "realizing, horrified"),
        ("sogra", "Gente! Sumiram as joias da minha mãe!", "fake panic, theatrical"),
        ("cunhada", "Eu vi quem foi. Revista a bolsa dela!", "accusing, smug"),
        ("marido", "Amor... abre a bolsa, por favor.", "doubtful, nervous"),
        ("protagonista", "Você acredita nelas, Batata?", "betrayed, quiet"),
        ("sogra", "Abre agora, ou eu chamo todo mundo!", "furious, shouting"),
    ]
    partes = []
    for n in range(1, TOTAL_PARTES + 1):
        cenas, primeira_de = [], {}
        for i, (falante, fala, emocao) in enumerate(falas, start=1):
            reusar = primeira_de.get(falante, 0) if i > 4 else 0
            primeira_de.setdefault(falante, i)
            ficha = fichas.get(falante, "")
            cenas.append({
                "cartela_antes": "NAQUELA NOITE" if i == 8 else "", "falante": falante, "fala": fala,
                "emocao": emocao, "bloco": "escalada" if i < 8 else "virada", "reusar_imagem": reusar,
                "tipo": "contraplano" if i % 4 == 0 else "em_cena", "reage": "protagonista" if i % 4 == 0 else "",
                "personagens": falante if ficha else "",
                "prompt_imagem": "" if reusar else f"{ficha}, medium close-up, speaking, humble rural house kitchen, {fim}",
            })
        partes.append({"numero": n, "cenas": cenas, "pergunta_tela": "O QUE TEM NA BOLSA?",
                       "pergunta_engajamento": "Você abriria a bolsa?",
                       "legenda_post": f"Parte {n} — a sogra armou e eu descobri.",
                       "hashtags": ["novelinha", "sogra", "familia", "drama", "novelinhadefrutas"]})
    return {
        "titulo": f"[DRY RUN] {ARQUETIPOS[arquetipo]} (diálogo)",
        "nome_protagonista": "Chuchu",
        "logline": "Teste da esteira sem API.",
        "personagens": [{"papel": "protagonista", "nome": "Chuchu"}, {"papel": "sogra", "nome": "Dona Pimenta"}],
        "tipo_justica": "propria_armadilha",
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


def resolver_reuso(roteiro: dict) -> list[str]:
    """Formato diálogo: cena["imagem"] = número da cena cuja imagem aparece (a própria, ou a reusada).

    Reuso inválido (cena posterior, inexistente, ou que aponta para cena sem imagem) vira imagem nova, com aviso.
    """
    avisos = []
    for p in roteiro["partes"]:
        for i, c in enumerate(p["cenas"], start=1):
            r = int(c.get("reusar_imagem") or 0)
            if r and (r >= i or r < 1):
                avisos.append(f"Parte {p['numero']} cena {i}: reusar_imagem={r} inválido; vira imagem nova")
                r = 0
            if r:
                c["imagem"] = p["cenas"][r - 1]["imagem"]
                # a cena reusada herda quem aparece na imagem (para as referências e os closes)
                c["personagens"] = p["cenas"][r - 1]["personagens"]
            else:
                c["imagem"] = i
                if not c.get("prompt_imagem", "").strip():
                    avisos.append(f"Parte {p['numero']} cena {i}: imagem nova sem prompt_imagem")
    return avisos


def montar_segmentos_dialogo(parte: dict) -> list[dict]:
    """Formato diálogo: cada fala é um segmento, sobre a imagem da própria cena ou da reusada."""
    return [{"tipo": "fala", "texto": c["fala"], "cena": c["imagem"], "falante": c["falante"],
             "emocao": c.get("emocao", ""), "cartela": c.get("cartela_antes", "").strip(),
             # motor de ironia: em_cena / contraplano / aparte (sem o campo: roteiro antigo, tratado como em_cena)
             "tipo_fala": c.get("tipo") or "em_cena", "reage": c.get("reage") or ""}
            for c in parte["cenas"]]


def normalizar_falas(roteiro: dict, papeis: list[str]) -> list[str]:
    """Formato narração: 'falas' de texto ("sogra: ... || aliada: ...") vira lista [{falante, texto}].

    Também confere falante_hook/falante_cliffhanger (padrão protagonista).
    """
    avisos = []
    validos = set(papeis) | {"figurante"}
    for p in roteiro["partes"]:
        for chave in ("falante_hook", "falante_cliffhanger"):
            if p.get(chave, "protagonista") not in validos:
                avisos.append(f"Parte {p['numero']}: {chave}={p[chave]!r} sem ficha; vira protagonista")
                p[chave] = "protagonista"
        for i, c in enumerate(p["cenas"], start=1):
            valor = c.get("falas") or []
            if isinstance(valor, str):
                itens = []
                for trecho in (t.strip() for t in valor.split("||") if t.strip()):
                    papel, _, texto = trecho.partition(":")
                    papel = papel.strip().lower()
                    if not texto.strip() or papel not in validos:
                        avisos.append(f"Parte {p['numero']} cena {i}: fala sem papel válido ignorada: {trecho[:50]}")
                        continue
                    itens.append({"falante": papel, "texto": texto.strip().strip('"“”')})
                valor = itens
            c["falas"] = valor
    return avisos


def segmentos_da_cena(cena: dict, numero: int) -> list[dict]:
    """Narração da cena cortada em [FALA], com cada fala no seu lugar; falas sem marca vão para o fim."""
    trechos = cena["narracao"].split(MARCA_FALA)
    falas = list(cena.get("falas") or [])
    segmentos = []
    for k, trecho in enumerate(trechos):
        if trecho.strip():
            segmentos.append({"tipo": "cena", "texto": trecho.strip(), "cena": numero, "falante": "protagonista"})
        if k < len(trechos) - 1 and falas:
            f = falas.pop(0)
            segmentos.append({"tipo": "fala", "texto": f["texto"], "cena": numero, "falante": f["falante"]})
    segmentos += [{"tipo": "fala", "texto": f["texto"], "cena": numero, "falante": f["falante"]} for f in falas]
    return segmentos


def montar_segmentos(parte: dict, cta: str, total_partes: int) -> list[dict]:
    """Cada trecho falado com a cena cuja imagem fica na tela e com quem fala (falante, padrão protagonista).

    cena 0 = imagem própria do hook (prompt_imagem_hook); cliffhanger e CTA usam a da última cena. Falas de
    outros personagens viram segmentos tipo "fala"; CTA, pergunta e fechamento são sempre a narradora.
    """
    ultima = len(parte["cenas"])
    segmentos = [{"tipo": "hook", "texto": parte["hook"], "cena": 0,
                  "falante": parte.get("falante_hook") or "protagonista"}]
    for i, c in enumerate(parte["cenas"], start=1):
        segmentos += segmentos_da_cena(c, i)
    segmentos.append({"tipo": "cliffhanger", "texto": parte["cliffhanger"], "cena": ultima,
                      "falante": parte.get("falante_cliffhanger") or "protagonista"})
    # Final enxuto: o cliffhanger é a última fala; depois, só a voz curta do CTA (a pergunta e o fechamento vão
    # para o post e o comentário fixado, em montar_video). A última parte termina no desfecho.
    if parte["numero"] < total_partes:
        segmentos.append({"tipo": "cta", "texto": CTA[cta].format(proxima=parte["numero"] + 1), "cena": ultima,
                          "falante": "protagonista"})
    return segmentos


def e_fala(segmento: dict) -> bool:
    """Trecho dito por um personagem (não pela narração): fala direta ou hook/cliffhanger de outro papel."""
    return segmento["tipo"] == "fala" or segmento.get("falante", "protagonista") != "protagonista"


def montar_narracao(parte: dict) -> str:
    """Texto final que vai para o TTS: todos os segmentos, na ordem, com quem fala em cada fala."""
    return "\n\n".join(f"{s['falante'].upper()}: {s['texto']}" if e_fala(s) else s["texto"]
                       for s in parte["segmentos"])


def validar_falas(roteiro: dict, vozes: dict) -> list[str]:
    """Regras de fala da bíblia (AVISO, não trava)."""
    avisos = []
    elenco = {p["papel"] for p in roteiro.get("personagens", [])} | {"protagonista"}
    for p in roteiro["partes"]:
        segs = p["segmentos"]
        total = sum(contar_palavras(s["texto"]) for s in segs)
        em_fala = sum(contar_palavras(s["texto"]) for s in segs if e_fala(s))
        if total and em_fala / total > MAX_FRACAO_FALA:
            avisos.append(f"Parte {p['numero']}: {em_fala / total:.0%} das palavras em fala "
                          f"(bíblia: até {MAX_FRACAO_FALA:.0%})")
        n_falas = sum(1 for s in segs if e_fala(s))
        if n_falas < MIN_FALAS_PARTE:
            avisos.append(f"Parte {p['numero']}: só {n_falas} falas (bíblia: {MIN_FALAS_PARTE} a {MAX_FALAS_PARTE})")
        for s in segs:
            if not e_fala(s) and CITACAO.search(s["texto"]):
                avisos.append(f"Parte {p['numero']} cena {s['cena']}: fala entre aspas dentro da narração "
                              f"(sai na voz da narradora) -> {s['texto'][:60]}")
        for k, s in enumerate(segs):
            if not e_fala(s):
                continue
            onde = f"Parte {p['numero']} cena {s['cena']}"
            n = contar_palavras(s["texto"])
            if n > MAX_PALAVRAS_FALA:
                avisos.append(f"{onde}: fala com {n} palavras (bíblia: até {MAX_PALAVRAS_FALA}) -> {s['texto'][:50]}")
            if k and e_fala(segs[k - 1]):
                avisos.append(f"{onde}: duas falas seguidas sem narração entre elas")
            if s["falante"] not in vozes:
                avisos.append(f"{onde}: falante '{s['falante']}' sem voz na bíblia (usa a da narradora)")
            if s["falante"] not in elenco and s["falante"] != "figurante":
                avisos.append(f"{onde}: fala de '{s['falante']}', que não está nos personagens da história")
        for i, c in enumerate(p["cenas"], start=1):
            marcas = c["narracao"].count(MARCA_FALA)
            if marcas != len(c.get("falas") or []):
                avisos.append(f"Parte {p['numero']} cena {i}: {marcas} marcas {MARCA_FALA} e "
                              f"{len(c.get('falas') or [])} falas (as sobras vão para o fim da cena)")
            sem_imagem = {f["falante"] for f in c.get("falas") or []} - set(c.get("personagens", [])) - {"figurante"}
            if sem_imagem:
                avisos.append(f"Parte {p['numero']} cena {i}: quem fala ({', '.join(sorted(sem_imagem))}) "
                              f"não aparece na imagem")
    return avisos


def validar_dialogo(roteiro: dict) -> list[str]:
    avisos = validar_pergunta_tela(roteiro)
    for p in roteiro["partes"]:
        palavras = sum(contar_palavras(re.sub(r"<[^>]+>", "", c["fala"])) for c in p["cenas"])
        if not (MIN_PALAVRAS_DIALOGO <= palavras <= MAX_PALAVRAS_DIALOGO):
            avisos.append(f"Parte {p['numero']}: {palavras} palavras de fala (alvo {MIN_PALAVRAS_DIALOGO}-{MAX_PALAVRAS_DIALOGO})")
        if not (MIN_FALAS <= len(p["cenas"]) <= MAX_FALAS):
            avisos.append(f"Parte {p['numero']}: {len(p['cenas'])} falas (alvo {MIN_FALAS}-{MAX_FALAS})")
        for i, c in enumerate(p["cenas"], start=1):
            n = contar_palavras(re.sub(r"<[^>]+>", "", c["fala"]))
            limite = MAX_PALAVRAS_APARTE if c.get("tipo") == "aparte" else MAX_PALAVRAS_FALA_DIALOGO
            if n > limite:
                avisos.append(f"Parte {p['numero']} fala {i}: {n} palavras (bíblia: até {limite})")
        if HOOK_FRACO.match(p["cenas"][0]["fala"].strip().lstrip("\"'“—-– ").lower()):
            avisos.append(f"Parte {p['numero']}: hook fraco -> {p['cenas'][0]['fala'][:60]}")
    return avisos


def validar_pergunta_tela(roteiro: dict) -> list[str]:
    """Bíblia (regras de hook): pergunta curta no alto da tela, terminada em "?"."""
    avisos = []
    for p in roteiro["partes"]:
        pergunta = (p.get("pergunta_tela") or "").strip()
        if not pergunta:
            avisos.append(f"Parte {p['numero']}: sem pergunta_tela (o hook fica sem pergunta na tela)")
        elif contar_palavras(pergunta) > MAX_PALAVRAS_PERGUNTA_TELA or not pergunta.endswith("?"):
            avisos.append(f"Parte {p['numero']}: pergunta_tela fora da regra (até {MAX_PALAVRAS_PERGUNTA_TELA} "
                          f"palavras, termina em ?) -> {pergunta[:60]}")
    return avisos


def validar(roteiro: dict) -> list[str]:
    avisos = validar_pergunta_tela(roteiro)
    for p in roteiro["partes"]:
        n = sum(contar_palavras(s["texto"]) for s in p["segmentos"])   # sem os "PAPEL:" do texto do TTS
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
    # no diálogo, cena que reusa a imagem de outra não gera imagem própria
    imagens += [(i, c.get("personagens", []), c["prompt_imagem"]) for i, c in enumerate(p["cenas"], start=1)
                if c.get("imagem", i) == i]
    return imagens


def validar_regras(roteiro: dict, fichas: dict[str, str], anteriores: list[dict], estilo_cena: str = "") -> list[str]:
    """Regras da bíblia que dependem das fichas, do estilo de render e do histórico."""
    avisos = []
    for p in roteiro["partes"]:
        for i, papeis, prompt in imagens_da_parte(p):
            onde = f"Parte {p['numero']} cena {i}" if i else f"Parte {p['numero']} hook"
            for papel in papeis:
                if fichas.get(papel) and fichas[papel] not in prompt:
                    avisos.append(f"{onde}: prompt de imagem sem a ficha exata de '{papel}'")
            if estilo_cena and estilo_cena not in prompt:
                avisos.append(f"{onde}: prompt sem o sufixo de render da bíblia (estilo pode sair fora do padrão)")
            if FOTOREALISTA.search(prompt):
                avisos.append(f"{onde}: prompt pede '{FOTOREALISTA.search(prompt).group(0)}' (canal é animação 3D)")
            # "no children" do sufixo de render das frutas é a proibição, não uma criança na cena
            crianca = CRIANCAS.search(SEM_CRIANCAS.sub("", prompt))
            if crianca:
                avisos.append(f"{onde}: imagem com criança ({crianca.group(0)})")
            for papel, padrao in CITADO_SEM_FICHA.items():
                m = padrao.search(prompt)
                if m and papel not in papeis:
                    avisos.append(f"{onde}: prompt cita '{m.group(0)}' mas '{papel}' não está em personagens (sai com outro rosto)")
    ultima = roteiro["partes"][-1]
    final = ultima.get("cliffhanger") or ultima["cenas"][-1].get("fala", "")
    if PROVERBIO.search(final):
        avisos.append(f"Parte {roteiro['partes'][-1]['numero']}: desfecho em provérbio -> {final[:60]}")

    recentes = anteriores[-JANELA_JUSTICA:]
    tipo = roteiro.get("tipo_justica")
    usados = [r["_pasta"] for r in recentes if r.get("tipo_justica") == tipo]
    if tipo and usados:
        avisos.append(f"tipo de justiça '{tipo}' repetido de {', '.join(usados)}")
    if usou_policia(roteiro) and any(usou_policia(r) for r in recentes):
        avisos.append("polícia/prisão de novo (bíblia: no máximo 1 a cada 3 histórias)")

    # tema frutas: elenco fixo, nome repetido é o esperado
    nomes_novos = set() if roteiro.get("tema") == "frutas" else nomes_de(roteiro)
    for r in anteriores[-MAX_HISTORICO_NOMES:]:
        repetidos = nomes_novos & nomes_de(r)
        if repetidos:
            avisos.append(f"nomes repetidos de {r['_pasta']}: {', '.join(sorted(repetidos))}")
    return avisos


def texto_parte(p: dict) -> str:
    if "hook" not in p:   # formato diálogo
        return " ".join(c["fala"] for c in p["cenas"])
    return " ".join([p["hook"], *[c["narracao"] for c in p["cenas"]], p["cliffhanger"]])


def texto_historia(roteiro: dict) -> str:
    return " ".join(texto_parte(p) for p in roteiro["partes"])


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


def resegmentar(pasta: Path) -> int:
    """Refaz partes[].segmentos e parte_N.txt de um roteiro existente (sem API, sem mudar a história).

    Serve para aplicar uma regra nova de montagem dos segmentos (ex.: final enxuto) numa história já gerada; fica
    registrado em `correcoes`. Voz, imagens e montagem precisam ser refeitas depois.
    """
    arq = pasta / "roteiro.json"
    roteiro = json.loads(arq.read_text(encoding="utf-8"))
    if roteiro.get("formato") == "dialogo":
        print("formato diálogo: os segmentos já são as falas; nada a refazer.")
        return 0
    total, antes = len(roteiro["partes"]), sum(len(p["segmentos"]) for p in roteiro["partes"])
    for p in roteiro["partes"]:
        p["segmentos"] = montar_segmentos(p, roteiro.get("cta") or "A", total)
        (pasta / f"parte_{p['numero']}.txt").write_text(montar_narracao(p), encoding="utf-8")
    depois = sum(len(p["segmentos"]) for p in roteiro["partes"])
    roteiro.setdefault("correcoes", []).append({"data": date.today().isoformat(), "resegmentado": True,
                                                "motivo": f"regras atuais de segmentos ({antes} -> {depois} segmentos)"})
    arq.write_text(json.dumps(roteiro, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{pasta.name}: {antes} -> {depois} segmentos; refaça voz, imagens (se mudou) e montagem")
    return 0


def gerar_em_etapas(args, modelo: str, anteriores: list[dict], fichas: dict[str, str], justicas: list[str],
                    estilo_cena: str, esquema: dict, inspiracao: str) -> tuple[dict, dict]:
    """Esqueleto -> texto -> revisão (modelo de escrita) -> conversão para o JSON da esteira (modelo rápido)."""
    import roteiro_etapas as re_

    escrita = args.modelo_escrita or os.environ.get("MODELO_ESCRITA") or re_.MODELO_ESCRITA_PADRAO
    reserva = os.environ.get("GEMINI_MODEL_ESCRITA", re_.MODELO_ESCRITA_RESERVA)
    if re_.e_claude(escrita) and not re_.claude_disponivel():
        print(f"AVISO: `claude` não está instalado ou logado (claude auth login); escrita na reserva {reserva}")
        escrita = reserva
    from config import ler_config

    alvo = ler_config()["alvo_fala_em_cena"]   # config.yaml: fração das falas [EM CENA]
    print(f"Roteiro em etapas ({args.formato}, tema {args.tema}): escrita {escrita}, conversão {modelo}, "
          f"alvo {alvo:.0%} em cena")
    usados = {}

    def escrever(etapa: str, gerar, prompt: str, *extra):
        """Roda a etapa no modelo de escrita; se o Claude falhar (cota do Max, sem login), passa para a reserva."""
        nonlocal escrita
        try:
            resultado = gerar(prompt, escrita, *extra)
        except (ErroGeracao, OSError, subprocess.SubprocessError) as e:
            if not re_.e_claude(escrita):
                raise
            print(f"AVISO: {escrita} falhou na etapa {etapa} ({str(e)[:120]}); segue na reserva {reserva}")
            escrita = reserva
            resultado = gerar(prompt, escrita, *extra)
        usados[etapa] = escrita
        return resultado

    if args.esqueleto:
        esqueleto = json.loads(args.esqueleto.read_text(encoding="utf-8"))
        print(f"  1/4 esqueleto reaproveitado de {args.esqueleto.parent.parent.name}")
    else:
        print("  1/4 esqueleto...", flush=True)
        esqueleto = escrever("esqueleto", re_.gerar_json,
                             re_.prompt_esqueleto(args.arquetipo, args.tema, anteriores, inspiracao),
                             re_.esquema_esqueleto(list(fichas), justicas))
    print(f"      {esqueleto['titulo']}: {esqueleto.get('premissa_uma_frase') or esqueleto.get('premissa', '')}")
    print("  2/4 texto...", flush=True)
    texto_v1 = escrever("texto", re_.gerar_texto, re_.prompt_texto(esqueleto, args.formato, args.tema, args.cta, alvo))
    print("  3/4 revisão...", flush=True)
    revisao = escrever("revisao", re_.gerar_texto,
                       re_.prompt_revisao(texto_v1, esqueleto, args.formato, args.tema, args.cta, alvo))
    critica, texto = re_.texto_revisado(revisao)
    if len(re_.separar_partes(texto)) != TOTAL_PARTES:
        print(f"      AVISO: a revisão não devolveu as {TOTAL_PARTES} partes; segue com o primeiro texto")
        texto = texto_v1
    for aviso in re_.avisos_texto(texto, args.formato, alvo):   # o que o código confere sozinho no texto aprovado
        print(f"      AVISO (texto): {aviso}")
    print("  4/4 conversão para o formato da esteira...", flush=True)
    prompt = re_.prompt_conversao(texto, esqueleto, args.formato, args.tema, args.cta, args.arquetipo, anteriores,
                                  estilo_cena)
    roteiro = gerar_com_gemini(prompt, modelo, esquema)
    roteiro["modelo_escrita"] = escrita
    if len(set(usados.values())) > 1:   # o Claude caiu no meio: registra quem escreveu cada etapa
        roteiro["modelos_escrita"] = usados
    roteiro["esqueleto"] = esqueleto
    return roteiro, {"esqueleto.json": esqueleto, "texto_v1.md": texto_v1, "revisao.md": critica,
                     "texto_final.md": texto}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--arquetipo", choices=ARQUETIPOS, required=False)
    ap.add_argument("--cta", choices=CTA, default="A")
    ap.add_argument("--formato", choices=FORMATOS, default="dialogo",
                    help="dialogo (só falas; padrão desde 2026-10-26) ou narracao (1ª pessoa com falas)")
    ap.add_argument("--tema", choices=TEMAS, default="realista", help="fichas visuais: realista ou frutas (3D)")
    ap.add_argument("--modelo", default=None, help="padrão: GEMINI_MODEL do .env ou gemini-3.8-flash")
    ap.add_argument("--inspiracao", type=Path, default=None,
                    help="arquivo .md com a estrutura de um vídeo de referência (batidas, não fatos)")
    ap.add_argument("--direto", action="store_true",
                    help="gera num prompt só, como antes de 2026-10-26 (sem esqueleto, texto e revisão)")
    ap.add_argument("--modelo-escrita", default=None,
                    help="modelo das etapas de escrita (padrão: MODELO_ESCRITA do .env ou claude-opus-5-5, pelo "
                         "`claude -p` com o login da assinatura; reserva: GEMINI_MODEL_ESCRITA ou gemini-pro-latest)")
    ap.add_argument("--esqueleto", type=Path, default=None,
                    help="reaproveita o esqueleto de outra história (roteiro_etapas/esqueleto.json), ex.: comparar formatos")
    ap.add_argument("--dry-run", action="store_true", help="não chama a API; usa um roteiro de exemplo")
    ap.add_argument("--resegmentar", type=Path, metavar="PASTA",
                    help="não gera: refaz os segmentos de um roteiro existente pelas regras atuais (ex.: final enxuto)")
    args = ap.parse_args()
    if args.resegmentar:
        return resegmentar(args.resegmentar)
    if not args.arquetipo:
        ap.error("--arquetipo é obrigatório para gerar um roteiro")

    load_dotenv(RAIZ / ".env")
    inspiracao = args.inspiracao.read_text(encoding="utf-8") if args.inspiracao else ""
    modelo = args.modelo or os.environ.get("GEMINI_MODEL", "gemini-3.8-flash")
    anteriores = historias_anteriores()
    bible = BIBLE.read_text(encoding="utf-8")
    fichas, justicas, estilos = ler_fichas(bible, args.tema), ler_tipos_justica(bible), ler_estilos(bible, args.tema)
    if "protagonista" not in fichas or not justicas or "cena" not in estilos:
        print(f"bible.md sem fichas visuais, tipos de justiça ou estilo de render de cena do tema {args.tema} "
              "no formato `id` esperado.", file=sys.stderr)
        return 1
    estilo_cena = estilos["cena"]
    dialogo = args.formato == "dialogo"

    etapas = {}
    if args.dry_run:
        roteiro = (exemplo_dry_run_dialogo(args.arquetipo, fichas, estilo_cena) if dialogo
                   else exemplo_dry_run(args.arquetipo, fichas, estilo_cena))
        roteiro["dry_run"] = True
    else:
        if os.environ.get("GEMINI_API_KEY", "cole_sua_chave_aqui") == "cole_sua_chave_aqui":
            print("Falta GEMINI_API_KEY no .env (veja .env.example).", file=sys.stderr)
            return 1
        from google.genai import errors
        esquema = montar_esquema_dialogo(list(fichas), justicas) if dialogo else montar_esquema(list(fichas), justicas)
        try:
            if args.direto:
                print(f"Gerando com {modelo} num prompt só ({args.formato}, tema {args.tema}, "
                      f"{len(anteriores)} histórias anteriores no contexto)...")
                prompt = (montar_prompt_dialogo(args.arquetipo, anteriores, args.tema, estilo_cena) if dialogo
                          else montar_prompt(args.arquetipo, args.cta, anteriores, estilo_cena, args.tema, inspiracao))
                roteiro = gerar_com_gemini(prompt, modelo, esquema)
            else:
                roteiro, etapas = gerar_em_etapas(args, modelo, anteriores, fichas, justicas, estilo_cena, esquema,
                                                  inspiracao)
        except errors.APIError as e:
            print(f"Erro da API ({e.code} {e.status}): {e.message}", file=sys.stderr)
            return 1
        except ErroGeracao as e:
            print(f"Erro na geração: {e}", file=sys.stderr)
            return 1
        roteiro["modelo"] = modelo

    roteiro["arquetipo"] = args.arquetipo
    roteiro["cta"] = None if dialogo else args.cta   # no diálogo o CTA é a cartela final
    roteiro["formato"] = args.formato
    roteiro["tema"] = args.tema
    roteiro["estilo_render"] = estilo_cena   # registra com que estilo a história foi feita
    roteiro["data"] = date.today().isoformat()
    if args.inspiracao:
        roteiro["inspiracao"] = args.inspiracao.name   # de qual referência veio a estrutura

    avisos = normalizar_partes(roteiro)
    avisos += normalizar_papeis(roteiro, list(fichas))
    total = len(roteiro["partes"])
    if dialogo:
        avisos += resolver_reuso(roteiro)
    else:
        avisos += normalizar_falas(roteiro, list(fichas))
    for p in roteiro["partes"]:
        p["segmentos"] = montar_segmentos_dialogo(p) if dialogo else montar_segmentos(p, args.cta, total)
    avisos += validar_dialogo(roteiro) if dialogo else validar(roteiro) + validar_falas(roteiro, ler_vozes(bible))
    avisos += validar_regras(roteiro, fichas, anteriores, estilo_cena)
    from roteiro_etapas import avisos_de_escrita, falado, fidelidade, nomes_fora_do_elenco, separar_partes
    falado_por_parte = {p["numero"]: falado(p) for p in roteiro["partes"]}
    avisos += avisos_de_escrita(roteiro, bible, falado_por_parte)
    if roteiro.get("esqueleto"):
        avisos += nomes_fora_do_elenco(roteiro["esqueleto"], falado_por_parte)
    if etapas.get("texto_final.md"):
        aprovado = separar_partes(etapas["texto_final.md"])
        for p in roteiro["partes"]:
            f = fidelidade(aprovado.get(p["numero"], []), falado(p))
            if f < MIN_FIDELIDADE_CONVERSAO:
                avisos.append(f"Parte {p['numero']}: a conversão mudou o texto aprovado ({f:.0%} igual)")
    avisos_sim, resumo_sim = comparar_com_anteriores(roteiro, anteriores)
    avisos += avisos_sim
    avisos = list(dict.fromkeys(avisos))   # o texto e o JSON conferem coisas em comum: sem aviso repetido
    roteiro["avisos"] = avisos

    pasta = pasta_livre(OUTPUT / f"{roteiro['data']}-{slugify(roteiro['titulo'])}")
    pasta.mkdir(parents=True)

    (pasta / "roteiro.json").write_text(json.dumps(roteiro, ensure_ascii=False, indent=2), encoding="utf-8")
    if etapas:   # o raciocínio de cada etapa, para conferir (esqueleto, 1º texto, crítica, texto final)
        (pasta / "roteiro_etapas").mkdir()
        for nome, conteudo in etapas.items():
            (pasta / "roteiro_etapas" / nome).write_text(
                conteudo if isinstance(conteudo, str) else json.dumps(conteudo, ensure_ascii=False, indent=2),
                encoding="utf-8")
    for p in roteiro["partes"]:
        (pasta / f"parte_{p['numero']}.txt").write_text(montar_narracao(p), encoding="utf-8")

    print(f"Título: {roteiro['titulo']}")
    print(f"Pasta:  {pasta.name}")
    for p in roteiro["partes"]:
        if dialogo:
            n = sum(contar_palavras(re.sub(r"<[^>]+>", "", c["fala"])) for c in p["cenas"])
            novas = len(imagens_da_parte(p))
            print(f"  Parte {p['numero']}: {len(p['cenas'])} falas, {n} palavras, {novas} imagens novas")
            print(f"    hook: {p['cenas'][0]['falante']}: {p['cenas'][0]['fala']}")
            print(f"    corte: {p['cenas'][-1]['falante']}: {p['cenas'][-1]['fala']}")
            continue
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
