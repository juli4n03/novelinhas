"""
Roteiro em etapas (2026-10-26): a escrita fica separada do formato.

O prompt único de antes gastava ~85 linhas em formato (contagem de palavras, marcação de falas, prompts de imagem)
e quase nada em ofício; o modelo acertava o JSON e escrevia a história no piloto automático (diagnóstico da
Dona Pimenta x referências transcritas no acervo). Agora:

    1. esqueleto  (modelo de escrita, JSON pequeno): segredo, motivo da vilã, uma virada por parte, pistas, justiça
    2. texto      (modelo de escrita, texto puro): as 3 partes como o público ouve, pelas "Regras de escrita" da bíblia
    3. revisão    (modelo de escrita, texto puro): crítica contra as regras e o texto reescrito
    4. conversão  (modelo rápido, JSON da esteira): cenas, [FALA], prompts de imagem, sem mudar o texto aprovado

O modelo de escrita é GEMINI_MODEL_ESCRITA (padrão gemini-pro-latest, free tier na chave de texto). Os textos das
etapas ficam em output/<história>/roteiro_etapas/ para conferir o raciocínio.

Com um modelo `claude-*` (ex.: `--modelo-escrita claude-opus-5-5`), as etapas 1–3 rodam no Claude Code sem interface
(`claude -p`) com o login da assinatura do dono (Claude Max): sem custo de API, mas gasta a cota do Max. A chamada roda
numa pasta vazia, sem ferramentas e sem CLAUDE.md, para o modelo ver só o prompt. A conversão (etapa 4) continua no
Gemini Flash.
"""
import difflib
import json
import os
import re
import subprocess
import tempfile
import time
import unicodedata

from gerar_roteiro import (
    ARQUETIPOS, BIBLE, CTA, MAX_FALAS, MAX_FALAS_PARTE, MAX_PALAVRAS_DIALOGO, MAX_PALAVRAS_FALA, MIN_FALAS,
    MIN_FALAS_PARTE, MIN_PALAVRAS_DIALOGO, ALVO_MAX, ALVO_MIN, TENTATIVAS_API, TOTAL_PARTES, ErroGeracao,
    bloco_historico, bloco_inspiracao, erro_transitorio, montar_prompt, montar_prompt_dialogo, nomes_citados, objeto,
    regra_nomes, secao_bible, secao_fichas,
)

MODELO_ESCRITA_PADRAO = "gemini-pro-latest"
ANUNCIO = re.compile(r"\b(vai|vou|vamos|irá|iria)\s+\w+", re.I)   # gancho final que anuncia em vez de revelar


# ---------------------------------------------------------------- chamadas

ESFORCO_CLAUDE = "high"   # o Opus 5.5 vem em "medium"; escrita pede mais
SISTEMA_CLAUDE = ("Você escreve roteiros de novela curta em português do Brasil. Responda só com o que o pedido "
                  "solicita, sem comentários sobre o processo.")


def e_claude(modelo: str) -> bool:
    return modelo.startswith("claude")


def esquema_claude(esquema):
    """JSON Schema padrão: tira o `propertyOrdering` (só o Gemini usa) e fecha os objetos."""
    if isinstance(esquema, list):
        return [esquema_claude(e) for e in esquema]
    if not isinstance(esquema, dict):
        return esquema
    out = {k: esquema_claude(v) for k, v in esquema.items() if k != "propertyOrdering"}
    if out.get("type") == "object":
        out["additionalProperties"] = False
    return out


def chamar_claude(prompt: str, modelo: str, esquema: dict | None = None):
    """`claude -p` com o login da assinatura: texto livre, ou o objeto validado contra `esquema`."""
    cmd = ["claude", "-p", "--model", modelo, "--effort", ESFORCO_CLAUDE, "--tools", "", "--setting-sources", "project",
           "--no-session-persistence", "--system-prompt", SISTEMA_CLAUDE, "--output-format", "json"]
    if esquema:
        cmd += ["--json-schema", json.dumps(esquema_claude(esquema), ensure_ascii=False)]
    env = {**os.environ, "CLAUDE_CODE_DISABLE_CLAUDE_MDS": "1", "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1"}
    for chave in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN"):   # nunca a API paga: só o login do Max
        env.pop(chave, None)
    for tentativa in range(1, TENTATIVAS_API + 1):
        with tempfile.TemporaryDirectory() as vazio:
            r = subprocess.run(cmd, input=prompt, capture_output=True, text=True, cwd=vazio, env=env, timeout=1800)
        try:
            d = json.loads(r.stdout)
        except json.JSONDecodeError:
            d = {"is_error": True, "result": (r.stderr or r.stdout)[-500:]}
        if not d.get("is_error"):
            uso = d.get("modelUsage", {}).get(modelo, {})
            print(f"      {modelo}: {uso.get('outputTokens', '?')} tokens de saída "
                  f"(equivalente de API US$ {d.get('total_cost_usd', 0):.2f}; na assinatura, sem cobrança)", flush=True)
            if esquema:
                if d.get("structured_output") is None:
                    raise ErroGeracao("o claude não devolveu o objeto do esquema")
                return d["structured_output"]
            if (d.get("result") or "").strip():
                return d["result"].strip()
        if tentativa == TENTATIVAS_API:
            raise ErroGeracao(f"claude -p falhou: {d.get('result') or d.get('subtype')}")
        print(f"    claude -p falhou ({str(d.get('result'))[:120]}); nova tentativa em {30 * tentativa}s...", flush=True)
        time.sleep(30 * tentativa)
    raise ErroGeracao("sem resposta")


def gerar_json(prompt: str, modelo: str, esquema: dict) -> dict:
    """Etapa com JSON (esqueleto) no modelo de escrita."""
    from gerar_roteiro import gerar_com_gemini

    return chamar_claude(prompt, modelo, esquema) if e_claude(modelo) else gerar_com_gemini(prompt, modelo, esquema)


def gerar_texto(prompt: str, modelo: str) -> str:
    """Texto livre, em streaming: respostas longas sem stream caíam ("Server disconnected") em 2026-10-25."""
    if e_claude(modelo):
        return chamar_claude(prompt, modelo)

    from google import genai
    from google.genai import errors

    cliente = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    for tentativa in range(1, TENTATIVAS_API + 1):
        try:
            texto = "".join(c.text or "" for c in cliente.models.generate_content_stream(model=modelo, contents=prompt))
            if texto.strip():
                return texto.strip()
            raise ErroGeracao("resposta vazia")
        except errors.APIError as e:
            if not erro_transitorio(e) or tentativa == TENTATIVAS_API:
                raise
            espera = 30 * tentativa
        except Exception:   # noqa: BLE001 - resposta vazia ou conexão caída no meio do stream
            if tentativa == TENTATIVAS_API:
                raise
            espera = 15 * tentativa
        print(f"    nova tentativa em {espera}s...", flush=True)
        time.sleep(espera)
    raise ErroGeracao("sem resposta")


# ---------------------------------------------------------------- 1. esqueleto

def esquema_esqueleto(papeis: list[str], justicas: list[str]) -> dict:
    texto = {"type": "string"}
    personagem = objeto({"papel": {"type": "string", "enum": papeis + ["figurante"]}, "nome": texto,
                         "jeito_de_falar": texto})
    parte = objeto({"numero": {"type": "integer"}, "virada": texto, "pista_plantada": texto, "gancho_final": texto})
    return objeto({
        "titulo": texto, "logline": texto, "premissa": texto, "o_que_esta_em_jogo": texto,
        "segredo": texto, "motivo_vila": texto, "mecanismo_justica": texto,
        "tipo_justica": {"type": "string", "enum": justicas}, "envolve_policia": {"type": "boolean"},
        "personagens": {"type": "array", "items": personagem},
        "partes": {"type": "array", "items": parte},
    })


def prompt_esqueleto(arquetipo: str, tema: str, anteriores: list[dict], inspiracao: str) -> str:
    bible = BIBLE.read_text(encoding="utf-8")
    return f"""Você é o roteirista-chefe do canal "Histórias que Ninguém Conta" (novelinhas em 3 partes no TikTok).
Antes de escrever qualquer frase, monte o ESQUELETO de uma história original do arquétipo "{ARQUETIPOS[arquetipo]}",
com o elenco da seção "{secao_fichas(tema)}" da bíblia. A bíblia é regra; leia com atenção as "Regras de escrita".

=== BÍBLIA DO CANAL ===
{bible}
=== FIM DA BÍBLIA ===
{bloco_historico(anteriores, tema)}{bloco_inspiracao(inspiracao)}
O esqueleto (em português):
- "premissa": o gancho da história em 1 ou 2 frases. {"No tema frutas, ela nasce de uma característica da fruta ou do legume (Regras de escrita)." if tema == "frutas" else ""}
- "o_que_esta_em_jogo": o que a protagonista perde se perder, com número (reais, prazo, casa, renda).
- "segredo": o que está escondido do público e da protagonista até a virada final.
- "motivo_vila": por que a vilã faz o que faz (inveja, dívida, medo, ganância) e qual é o plano dela.
- "mecanismo_justica": como a protagonista vira o jogo na Parte 3 usando uma pista plantada antes (nada de "pasta de
  documentos" aparecendo do nada).
- "personagens": todos os personagens com nome, com o papel da ficha (ou "figurante") e o "jeito_de_falar" de cada um.
- "partes": exatamente {TOTAL_PARTES}. Em cada uma: "virada" (o fato NOVO daquela parte, que muda o que se achava),
  "pista_plantada" (o detalhe mostrado nela que só faz sentido depois) e "gancho_final" (o fato novo que fecha a parte:
  nas Partes 1 e 2 piora tudo ou vira o jogo; na Parte 3 é a justiça).
- Nada de polícia, a não ser que a bíblia permita ("Tipos de justiça"). {regra_nomes(tema)}
Seja surpreendente: a primeira ideia que vem é a que todo canal já fez."""


# ---------------------------------------------------------------- 2. texto

def regras_formato(formato: str, cta: str) -> str:
    if formato == "dialogo":
        return f"""FORMATO DIÁLOGO (seção "Formato diálogo" da bíblia): sem narradora. Cada linha é uma fala:
PAPEL (emoção curta em inglês): fala
O PAPEL é o id da ficha em MAIÚSCULAS (PROTAGONISTA, SOGRA, MARIDO...) ou FIGURANTE. Passagem de tempo é uma linha
"CARTELA: TEXTO EM MAIÚSCULAS" antes da fala. De {MIN_FALAS} a {MAX_FALAS} falas por parte, cada uma com 4 a
{MAX_PALAVRAS_FALA} palavras, {MIN_PALAVRAS_DIALOGO} a {MAX_PALAVRAS_DIALOGO} palavras por parte (menos que isso o
vídeo fica com menos de 60 s e não monetiza). A primeira fala de cada parte é o hook; a última é o gancho final.
Ninguém fala CTA ("parte 2 no perfil")."""
    return f"""FORMATO NARRAÇÃO COM FALAS: a protagonista narra em primeira pessoa; os outros personagens falam com a
própria voz (seção "Regras de fala"). Uma frase por linha. Linha de narração: só o texto. Linha de fala:
PAPEL: fala
com o PAPEL em MAIÚSCULAS (SOGRA, MARIDO, ALIADA...). De {MIN_FALAS_PARTE} a {MAX_FALAS_PARTE} falas por parte, cada uma
com até {MAX_PALAVRAS_FALA} palavras, nunca duas falas seguidas, no máximo 30% das palavras em falas; nunca cite
fala entre aspas na narração. Cada parte tem de {ALVO_MIN} a {ALVO_MAX} palavras CONTANDO as falas (menos que isso
o vídeo fica com menos de 60 s e não monetiza). A primeira linha de cada parte é o hook (até 9 palavras; pode ser
fala da vilã); a última é o gancho final (Partes 1 e 2: fato novo, de preferência fala de outro personagem; Parte 3:
a justiça). Não escreva o CTA: o código acrescenta "{CTA[cta].format(proxima=2)}" depois do gancho."""


def prompt_texto(esqueleto: dict, formato: str, tema: str, cta: str) -> str:
    bible = BIBLE.read_text(encoding="utf-8")
    return f"""Você é o roteirista do canal "Histórias que Ninguém Conta". Escreva o TEXTO das {TOTAL_PARTES} partes
da história abaixo, exatamente como o público vai ouvir. Obedeça às "Regras de escrita" e às "Regras de hook" da
bíblia; o "Exemplo de ritmo" mostra o nível esperado (não copie fatos, objetos, nomes nem falas dele).

=== BÍBLIA DO CANAL ===
{bible}
=== FIM DA BÍBLIA ===

=== ESQUELETO APROVADO ===
{json.dumps(esqueleto, ensure_ascii=False, indent=1)}
=== FIM DO ESQUELETO ===

{regras_formato(formato, cta)}

Use as fichas da seção "{secao_fichas(tema)}" (os papéis) e EXATAMENTE os nomes do esqueleto (apelido só se for
um pedaço do nome, como "Chu" para Chuchu); nenhum nome do exemplo de ritmo. Cada parte cumpre a "virada", mostra
a "pista_plantada" sem explicar e fecha no "gancho_final". Nenhuma frase de sentimento genérico: mostre com ação,
objeto, número e silêncio. Responda SÓ com o texto, neste formato:
### PARTE 1
(linhas)
### PARTE 2
(linhas)
### PARTE 3
(linhas)"""


# ---------------------------------------------------------------- 3. revisão

def prompt_revisao(texto: str, esqueleto: dict, formato: str, tema: str, cta: str) -> str:
    regras = secao_bible(BIBLE.read_text(encoding="utf-8"), "Regras de escrita")
    return f"""Você é o editor-chefe do canal. Critique sem dó o roteiro abaixo e depois REESCREVA-O inteiro, melhor.

=== REGRAS DE ESCRITA (régua da crítica) ===
{regras}
=== FIM DAS REGRAS ===

{regras_formato(formato, cta)}

=== ESQUELETO ===
{json.dumps(esqueleto, ensure_ascii=False, indent=1)}

=== ROTEIRO ===
{texto}
=== FIM DO ROTEIRO ===

Na crítica, aponte por parte, com a frase exata: frase de sentimento ou clichê; trecho que resume em vez de encenar;
falta de número ou de detalhe concreto; jargão (empresa, banco, lei, máquina) ou frase com mais de um detalhe; trecho
difícil de entender ouvindo uma vez; cena centrada em processo em vez de pessoas; virada sem pista plantada; gancho
final que anuncia em vez de revelar; vilã sem motivo; fala sem personalidade; trecho que não avança a história; ponta
solta na justiça (algo que a protagonista perdeu e não volta); parte fora do tamanho. Depois reescreva
corrigindo TUDO, mantendo os fatos do esqueleto, os papéis, o formato de linhas e o tamanho de cada parte.
Responda neste formato:
### CRÍTICA
(lista)
### TEXTO REVISADO
### PARTE 1
(linhas)
### PARTE 2
(linhas)
### PARTE 3
(linhas)"""


def separar_partes(texto: str) -> dict[int, list[str]]:
    """'### PARTE N' -> linhas não vazias (sem marcas de lista e de negrito)."""
    partes, atual = {}, None
    for linha in texto.splitlines():
        m = re.match(r"^\s*#+\s*PARTE\s+(\d+)", linha, re.I)
        if m:
            atual = int(m.group(1))
            partes[atual] = []
        elif atual is not None and linha.strip() and not linha.strip().startswith("```"):
            partes[atual].append(re.sub(r"^\s*[-*]\s+|\*\*", "", linha).strip())
    return partes


def texto_revisado(resposta: str) -> tuple[str, str]:
    """(crítica, texto) da resposta da revisão."""
    m = re.search(r"#+\s*TEXTO REVISADO", resposta, re.I)
    if not m:
        raise ErroGeracao("a revisão não trouxe '### TEXTO REVISADO'")
    critica = re.sub(r"^#+\s*CR[IÍ]TICA\s*", "", resposta[:m.start()].strip(), flags=re.I)
    return critica.strip(), resposta[m.end():].strip()


# ---------------------------------------------------------------- 4. conversão

def prompt_conversao(texto: str, esqueleto: dict, formato: str, tema: str, cta: str, arquetipo: str,
                     anteriores: list[dict], estilo_cena: str) -> str:
    base = (montar_prompt_dialogo(arquetipo, anteriores, tema, estilo_cena) if formato == "dialogo"
            else montar_prompt(arquetipo, cta, anteriores, estilo_cena, tema))
    if formato == "dialogo":
        como = """Cada linha "PAPEL (emoção): fala" vira UMA cena, na mesma ordem: "falante" = papel em minúsculas,
"fala" = o texto da fala, "emocao" = a emoção entre parênteses. Uma linha "CARTELA: ..." vai em "cartela_antes" da
cena seguinte."""
    else:
        como = """A primeira linha de cada parte é o "hook" (se for "PAPEL: fala", "falante_hook" = papel em
minúsculas e o hook é só a fala); a última linha é o "cliffhanger" (mesma regra para "falante_cliffhanger"). As linhas
do meio se dividem em cenas na ordem (uma cena por imagem: junte linhas seguidas que mostram o mesmo momento). Linha
de narração vai para "narracao"; linha "PAPEL: fala" vai para "falas" da cena ("papel: texto") com [FALA] no ponto
exato da narração."""
    return f"""{base}

=== O TEXTO JÁ FOI ESCRITO E APROVADO ===
Converta o texto abaixo para o JSON pedido, SEM MUDAR NENHUMA PALAVRA: não reescreva, não resuma, não acrescente,
não corte. Se uma regra de tamanho parecer não bater, mantenha o texto assim mesmo. Os fatos, o título, a logline, os
personagens, o tipo de justiça e o "plano_da_virada" vêm do esqueleto. Sua tarefa é só a estrutura: {como}
Os prompts de imagem, "bloco", "personagens", "pergunta_tela", "pergunta_engajamento", "legenda_post" e "hashtags"
você escreve seguindo as regras acima.

=== ESQUELETO ===
{json.dumps(esqueleto, ensure_ascii=False, indent=1)}

=== TEXTO APROVADO ===
{texto}
=== FIM DO TEXTO ==="""


def sem_acento(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto.lower()) if unicodedata.category(c) != "Mn")


def palavras(texto: str) -> list[str]:
    return re.findall(r"\w+", sem_acento(re.sub(r"^\s*[A-ZÁÉÍÓÚÇÃÕ_]+(\s*\([^)]*\))?\s*:", "", texto, flags=re.M)))


def fidelidade(texto_parte: list[str], falado: str) -> float:
    """Proporção de palavras do texto aprovado que chegaram iguais (e na ordem) ao que a voz vai falar."""
    a = palavras("\n".join(l for l in texto_parte if not l.upper().startswith("CARTELA:")))
    b = palavras(falado)
    return difflib.SequenceMatcher(a=a, b=b, autojunk=False).ratio() if a else 1.0


# ---------------------------------------------------------------- avisos de escrita

def ler_proibidas(bible: str) -> list[str]:
    secao = secao_bible(bible, "Regras de escrita")
    m = re.search(r"### Frases proibidas\n(.*?)(?=\n### |\Z)", secao, re.S)
    return [l[2:].strip() for l in (m.group(1) if m else "").splitlines() if l.startswith("- ")]


def falado(parte: dict) -> str:
    """O que a voz fala na parte, sem o CTA/pergunta/fechamento que o código acrescenta."""
    return "\n".join(f"{s['falante'].upper()}: {s['texto']}" if s["tipo"] == "fala" or s.get("falante", "protagonista")
                     != "protagonista" else s["texto"]
                     for s in parte["segmentos"] if s["tipo"] not in ("cta", "pergunta", "fechamento"))


def nomes_fora_do_elenco(esqueleto: dict, falado_por_parte: dict[int, str]) -> list[str]:
    """Nome próprio no texto que não é do elenco do esqueleto (ex.: o "Batata" do exemplo de ritmo vazou no diálogo de
    2026-10-26). Apelido que começa como o nome ("Chu", "Chuzinha" de Chuchu) passa."""
    elenco = {sem_acento(t) for p in esqueleto.get("personagens", []) for t in re.findall(r"\w+", p["nome"])}
    avisos = []
    for n, texto in falado_por_parte.items():
        estranhos = {nome for nome in nomes_citados(texto)
                     if not any(e[:3] == sem_acento(nome)[:3] for e in elenco)}   # apelido começa como o nome
        if estranhos:
            avisos.append(f"Parte {n}: nome fora do elenco do esqueleto: {', '.join(sorted(estranhos))}")
    return avisos


def avisos_de_escrita(roteiro: dict, bible: str, falado_por_parte: dict[int, str]) -> list[str]:
    """Frase proibida (clichê de sentimento) e gancho final que anuncia em vez de revelar."""
    avisos, proibidas = [], ler_proibidas(bible)
    for n, falado in falado_por_parte.items():
        plano = sem_acento(falado)
        for frase in proibidas:
            if re.search(rf"\b{re.escape(frase)}\b", plano):
                avisos.append(f"Parte {n}: frase proibida \"{frase}\" (Regras de escrita)")
    for p in roteiro["partes"]:
        if p["numero"] >= TOTAL_PARTES:
            continue
        # anúncio é a narradora/protagonista contando o que vai acontecer; ameaça da vilã ("você vai ver") é gancho
        if p.get("cliffhanger") is not None:
            gancho, quem = p["cliffhanger"], p.get("falante_cliffhanger") or "protagonista"
        else:
            gancho, quem = (p["cenas"][-1]["fala"], p["cenas"][-1]["falante"]) if p.get("cenas") else ("", "")
        if quem == "protagonista" and ANUNCIO.search(gancho) and "?" not in gancho:
            avisos.append(f"Parte {p['numero']}: gancho final anuncia em vez de revelar -> {gancho[:70]}")
        elif quem == "protagonista" and "?" not in gancho:
            # bíblia: gancho final é um fato novo, de preferência dito por outro personagem
            avisos.append(f"Parte {p['numero']}: gancho final na voz da protagonista; confira se é fato novo -> "
                          f"{gancho[:70]}")
    return avisos
