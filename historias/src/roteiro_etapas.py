"""
Roteiro em etapas (2026-10-26): a escrita fica separada do formato.

O prompt único de antes gastava ~85 linhas em formato (contagem de palavras, marcação de falas, prompts de imagem)
e quase nada em ofício; o modelo acertava o JSON e escrevia a história no piloto automático (diagnóstico da
Dona Pimenta x referências transcritas no acervo). Agora:

    1. esqueleto  (modelo de escrita, JSON pequeno): segredo do público, escada, fala-cova, gatilho, pagamentos
    2. texto      (modelo de escrita, texto puro): as 2 partes como o público ouve, com o tipo de cada fala
    3. revisão    (modelo de escrita, texto puro): crítica contra as regras e o texto reescrito
    4. conversão  (modelo rápido, JSON da esteira): cenas, [FALA], prompts de imagem, sem mudar o texto aprovado

O modelo de escrita padrão é o Claude Opus 5.5 (A/B cego de 2026-10-26: venceu as 3 histórias contra o Gemini Pro),
pelo Claude Code sem interface (`claude -p`) com o login da assinatura do dono (Claude Max): sem custo de API, gasta a
cota do Max, ~10–14 min por história. A chamada roda numa pasta vazia, sem ferramentas e sem CLAUDE.md, para o modelo
ver só o prompt. Reserva: GEMINI_MODEL_ESCRITA (padrão gemini-pro-latest, free tier), usada quando o `claude` não está
instalado/logado ou falha no meio (cota do Max). Outro modelo: `--modelo-escrita` ou MODELO_ESCRITA no .env. A
conversão (etapa 4) continua no Gemini Flash. Os textos das etapas ficam em output/<história>/roteiro_etapas/.
"""
import difflib
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import unicodedata

from gerar_roteiro import (
    ALVO_FALA_EM_CENA, ARQUETIPOS, BIBLE, CTA, MAX_FALAS, MAX_FALAS_PARTE, MAX_PALAVRAS_APARTE,
    MAX_PALAVRAS_DIALOGO, MAX_PALAVRAS_FALA, MAX_PALAVRAS_FALA_DIALOGO, MIN_FALAS, MIN_FALAS_PARTE,
    MIN_PALAVRAS_APARTE, MIN_PALAVRAS_DIALOGO, ALVO_MAX, ALVO_MIN, TENTATIVAS_API, TOTAL_PARTES, ErroGeracao,
    bloco_historico, bloco_inspiracao, erro_transitorio, montar_prompt, montar_prompt_dialogo, nomes_citados, objeto,
    regra_nomes, secao_bible, secao_fichas,
)

MODELO_ESCRITA_PADRAO = "claude-opus-5-5"
MODELO_ESCRITA_RESERVA = "gemini-pro-latest"
ANUNCIO = re.compile(r"\b(vai|vou|vamos|irá|iria)\s+\w+", re.I)   # gancho final que anuncia em vez de revelar


# ---------------------------------------------------------------- chamadas

ESFORCO_CLAUDE = "high"   # o Opus 5.5 vem em "medium"; escrita pede mais
SISTEMA_CLAUDE = ("Você escreve roteiros de novela curta em português do Brasil. Responda só com o que o pedido "
                  "solicita, sem comentários sobre o processo.")


def e_claude(modelo: str) -> bool:
    return modelo.startswith("claude")


def claude_disponivel() -> bool:
    """`claude` instalado e logado (o `--modelo-escrita claude-*` precisa da assinatura, não de chave)."""
    if not shutil.which("claude"):
        return False
    try:
        r = subprocess.run(["claude", "auth", "status"], capture_output=True, text=True, timeout=60)
        return bool(json.loads(r.stdout).get("loggedIn"))
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError):
        return False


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
    """Motor de ironia dramática (bíblia, 2026-11-08): o segredo é do público; escada, fala-cova, gatilho, pagamentos."""
    texto = {"type": "string"}
    papel = {"type": "string", "enum": papeis + ["figurante"]}
    personagem = objeto({"papel": papel, "nome": texto, "jeito_de_falar": texto})
    degrau = objeto({"degrau": {"type": "integer"}, "quem": papel, "humilhacao_principal": texto})
    pagamento = objeto({"quem": papel, "fala_cobrada": texto, "como_paga": texto})
    parte = objeto({"numero": {"type": "integer"}, "o_que_acontece": texto})
    return objeto({
        "titulo": texto, "logline": texto,
        "premissa_uma_frase": texto, "segredo_do_publico": texto, "teste_ou_promessa": texto,
        "natureza_da_fruta_usada": texto, "cenarios": texto,
        "personagens": {"type": "array", "items": personagem},
        "escada": {"type": "array", "items": degrau},
        "fala_cova": objeto({"quem": papel, "fala": texto}),
        "gatilho_anunciado": texto, "revelacao": texto,
        "pagamentos": {"type": "array", "items": pagamento},
        "imagem_final": texto,
        "tipo_justica": {"type": "string", "enum": justicas}, "envolve_policia": {"type": "boolean"},
        "partes": {"type": "array", "items": parte},
    })


def prompt_esqueleto(arquetipo: str, tema: str, anteriores: list[dict], inspiracao: str) -> str:
    bible = BIBLE.read_text(encoding="utf-8")
    fruta = ("No tema frutas, a aparência enganosa nasce da natureza da fruta ou do legume do elenco (\"Motor da "
             "história\"): diga qual e como." if tema == "frutas" else "Fora do tema frutas, deixe vazio.")
    return f"""Você é o roteirista-chefe do canal "Histórias que Ninguém Conta" (novelinhas em {TOTAL_PARTES} partes no TikTok).
Antes de escrever qualquer frase, monte o ESQUELETO de uma história original do arquétipo "{ARQUETIPOS[arquetipo]}",
com o elenco da seção "{secao_fichas(tema)}" da bíblia. A bíblia é regra: o motor é IRONIA DRAMÁTICA ("Motor da
história"), a forma é a da "Estrutura" e tudo passa pela "Simplicidade".

=== BÍBLIA DO CANAL ===
{bible}
=== FIM DA BÍBLIA ===
{bloco_historico(anteriores, tema)}{bloco_inspiracao(inspiracao)}
O esqueleto (em português):
- "premissa_uma_frase": a história inteira numa frase só.
- "segredo_do_publico": o valor ou poder escondido da protagonista, que ELA conta para a câmera nos primeiros ~10 s e
  que os outros personagens não sabem.
- "teste_ou_promessa": o que ela vai testar ou fazer, dito no aparte ("quero ver como eles tratam...").
- "natureza_da_fruta_usada": {fruta}
- "cenarios": 1 ou 2 lugares, em poucas palavras.
- "personagens": no máximo 4 com fala (a protagonista conta), com o papel da ficha e o "jeito_de_falar" de cada um.
- "escada": exatamente 3 degraus (1, 2, 3), cada um com "quem" humilha (do menos ao mais cruel e com mais
  autoridade) e a "humilhacao_principal" concreta e citável.
- "fala_cova": a fala em que um vilão zomba justamente da verdade secreta ("quem" e a "fala" exata).
- "gatilho_anunciado": o que, no fim da Parte 1, garante que a virada está a caminho (ligação, chegada, documento),
  sem mostrar a virada.
- "revelacao": como, na Parte 2, os vilões descobrem o segredo que o público já conhece.
- "pagamentos": um por vilão, do menor para o maior: a "fala_cobrada" (as palavras dele na Parte 1) e "como_paga"
  (a cobrança devolve essas palavras).
- "imagem_final": a imagem concreta de vitória que fecha a Parte 2, sem moral.
- "tipo_justica" e "envolve_policia" como na bíblia ("Tipos de justiça"). No máximo 1 valor em dinheiro na história.
- "partes": exatamente {TOTAL_PARTES}, cada uma com "o_que_acontece" em 2 ou 3 frases, seguindo a "Estrutura".
- {regra_nomes(tema)}
Seja surpreendente na situação e no segredo: a primeira ideia que vem é a que todo canal já fez."""


# ---------------------------------------------------------------- 2. texto

def regras_formato(formato: str, cta: str, alvo_em_cena: float = ALVO_FALA_EM_CENA) -> str:
    if formato == "dialogo":
        return f"""FORMATO DIÁLOGO (seção "Formato diálogo" da bíblia): sem narradora. Cada linha é uma fala, com o TIPO:
PAPEL (emoção) [EM CENA]: fala                  ← a imagem mostra quem fala
PAPEL (emoção) [CONTRAPLANO: QUEM_REAGE]: fala  ← a imagem mostra quem escuta reagindo (a voz de quem fala por cima)
PROTAGONISTA (emoção) [APARTE]: fala            ← a protagonista olhando para a câmera, em close
O PAPEL é o id da ficha em MAIÚSCULAS (PROTAGONISTA, SOGRA, MARIDO...) ou FIGURANTE; QUEM_REAGE também é um papel em
MAIÚSCULAS, diferente de quem fala. A emoção diz só como a voz soa, até 4 palavras ("smug", "crying, voice breaking");
nunca ação, gesto ou cenário no parêntese. Uma linha "CARTELA: TEXTO EM MAIÚSCULAS" antes da fala marca só tempo ou
lugar ("NAQUELA NOITE", "NA PORTA DA LOJA"), nunca ação, e nunca duas seguidas; a primeira linha da parte é fala.
TIPOS: mire em {alvo_em_cena:.0%} das falas [EM CENA]; [CONTRAPLANO] onde a reação importa mais que a boca (o
deboche batendo no rosto de quem é humilhado, o choque do vilão na revelação); [APARTE] só a protagonista e só na
abertura da Parte 1 (a 1ª linha), no fecho da Parte 1 (a última linha) e, opcional, na última linha da Parte 2.
TAMANHO: de {MIN_FALAS} a {MAX_FALAS} falas por parte, {MIN_PALAVRAS_DIALOGO} a {MAX_PALAVRAS_DIALOGO} palavras por
parte, cada fala com 4 a {MAX_PALAVRAS_FALA_DIALOGO} palavras e uma ideia só; a abertura em aparte tem
{MIN_PALAVRAS_APARTE} a {MAX_PALAVRAS_APARTE} palavras. Menos que isso o vídeo fica com menos de 75 s: CONTE as falas e os
tipos de cada parte antes de responder. Criança ou bebê só mencionado, nunca presente na cena."""
    return f"""FORMATO NARRAÇÃO COM FALAS (alternativo): a protagonista narra em primeira pessoa; os outros personagens
falam com a própria voz (seção "Regras de fala"). Uma frase por linha. Linha de narração: só o texto. Linha de fala:
PAPEL: fala
com o PAPEL em MAIÚSCULAS (SOGRA, MARIDO, ALIADA...). De {MIN_FALAS_PARTE} a {MAX_FALAS_PARTE} falas por parte, cada uma
com até {MAX_PALAVRAS_FALA} palavras, nunca duas falas seguidas, no máximo 30% das palavras em falas; nunca cite
fala entre aspas na narração. Cada parte tem de {ALVO_MIN} a {ALVO_MAX} palavras CONTANDO as falas. A primeira linha
da Parte 1 é a narradora contando o segredo para quem ouve; a última da Parte 1 é o gatilho anunciado. Não escreva o
CTA: o código acrescenta "{CTA[cta].format(proxima=2)}" depois da última linha."""


def prompt_texto(esqueleto: dict, formato: str, tema: str, cta: str, alvo_em_cena: float = ALVO_FALA_EM_CENA) -> str:
    bible = BIBLE.read_text(encoding="utf-8")
    partes = "\n".join(f"### PARTE {n}\n(linhas)" for n in range(1, TOTAL_PARTES + 1))
    return f"""Você é o roteirista do canal "Histórias que Ninguém Conta". Escreva o TEXTO das {TOTAL_PARTES} partes
da história abaixo, exatamente como o público vai ouvir. O motor é IRONIA DRAMÁTICA: o público sabe o segredo desde a
primeira fala; os outros personagens não. Obedeça à "Estrutura", à "Simplicidade", às "Regras de escrita" e às "Regras
de hook" da bíblia; o "Exemplo de ritmo" mostra o nível esperado (não copie fatos, objetos, lugares, nomes nem falas).

=== BÍBLIA DO CANAL ===
{bible}
=== FIM DA BÍBLIA ===

=== ESQUELETO APROVADO ===
{json.dumps(esqueleto, ensure_ascii=False, indent=1)}
=== FIM DO ESQUELETO ===

{regras_formato(formato, cta, alvo_em_cena)}

Siga o esqueleto: a abertura conta o "segredo_do_publico" e o "teste_ou_promessa"; a Parte 1 sobe os 3 degraus da
"escada" na ordem, tem a "fala_cova" com as palavras do esqueleto, a protagonista não revida com insulto (firme, digna,
pede respeito), termina no "gatilho_anunciado" antes do prazer e fecha no aparte com pergunta de opinião + "comenta
parte dois pra ver..."; a Parte 2 abre retomando a tensão em 1 fala, tem mais 1 degrau curto, a "revelacao" e os
"pagamentos" do menor para o maior vilão, cada um devolvendo as PRÓPRIAS palavras da Parte 1, e fecha na "imagem_final".
Use as fichas da seção "{secao_fichas(tema)}" (os papéis) e EXATAMENTE os nomes do esqueleto (apelido só se for um
pedaço do nome, como "Chu" para Chuchu); nenhum nome do exemplo de ritmo. Nenhuma frase de sentimento genérico.
Responda SÓ com o texto, neste formato:
{partes}"""


# ---------------------------------------------------------------- leitura das linhas (tipo de fala)

LINHA = re.compile(r"^(?P<papel>[A-ZÁÉÍÓÚÂÊÔÃÕÇ_\-]+)\s*(?:\((?P<emocao>[^)]*)\))?\s*"
                   r"(?:\[(?P<tipo>EM CENA|APARTE|CONTRAPLANO\s*:\s*(?P<reage>[A-ZÁÉÍÓÚÂÊÔÃÕÇ_\-]+))\s*\])?\s*:\s*"
                   r"(?P<fala>.+)$")


def ler_linha(linha: str) -> dict | None:
    """'SOGRA (smug) [CONTRAPLANO: PROTAGONISTA]: fala' -> {papel, emocao, tipo, reage, fala}; cartela ->
    {cartela}; o que não for fala nem cartela -> None."""
    linha = linha.strip()
    if linha.upper().startswith("CARTELA:"):
        return {"cartela": linha.split(":", 1)[1].strip()}
    m = LINHA.match(linha)
    if not m:
        return None
    tipo = (m.group("tipo") or "").upper()
    return {"papel": m.group("papel").lower(), "emocao": (m.group("emocao") or "").strip(),
            "tipo": "aparte" if tipo == "APARTE" else "contraplano" if tipo.startswith("CONTRAPLANO") else
            "em_cena" if tipo == "EM CENA" else "",
            "reage": (m.group("reage") or "").lower(), "fala": m.group("fala").strip()}


def contar_tipos(linhas: list[str]) -> dict[str, int]:
    """Quantas falas de cada tipo ('' = sem tipo) numa parte."""
    contagem = {"em_cena": 0, "contraplano": 0, "aparte": 0, "": 0}
    for l in linhas:
        d = ler_linha(l)
        if d and "fala" in d:
            contagem[d["tipo"]] += 1
    return contagem


# ---------------------------------------------------------------- 3. revisão

def prompt_revisao(texto: str, esqueleto: dict, formato: str, tema: str, cta: str,
                   alvo_em_cena: float = ALVO_FALA_EM_CENA) -> str:
    bible = BIBLE.read_text(encoding="utf-8")
    regua = "\n\n".join(f"## {t}\n{secao_bible(bible, t).strip()}"
                         for t in ("Motor da história (ironia dramática)", "Estrutura", "Simplicidade",
                                   "Regras de escrita"))
    partes = "\n".join(f"### PARTE {n}\n(linhas)" for n in range(1, TOTAL_PARTES + 1))
    tipos = (f"; contagem de tipos por parte (alvo ~{alvo_em_cena:.0%} [EM CENA]; [CONTRAPLANO] com quem reage; "
             "[APARTE] só da protagonista e só na 1ª e na última linha da Parte 1 e, opcional, na última da Parte 2); "
             "fala sem tipo; emoção com ação ou gesto no parêntese; cartela que narra ação ou abre a parte"
             if formato == "dialogo" else "")
    return f"""Você é o editor-chefe do canal. Critique sem dó o roteiro abaixo e depois REESCREVA-O inteiro, melhor.

=== RÉGUA DA CRÍTICA (bíblia) ===
{regua}
=== FIM DA RÉGUA ===

{regras_formato(formato, cta, alvo_em_cena)}

=== ESQUELETO ===
{json.dumps(esqueleto, ensure_ascii=False, indent=1)}

=== ROTEIRO ===
{texto}
=== FIM DO ROTEIRO ===

Na crítica, confira item por item e aponte, por parte, a FRASE EXATA de cada problema:
1. o segredo é contado para a câmera nos primeiros ~10 s (a abertura em aparte, concreta: objeto, lugar ou número);
2. a escada tem 3 degraus, cada um mais cruel e com mais autoridade que o anterior;
3. existe a fala-cova (o vilão zomba justamente da verdade secreta);
4. a protagonista não revida com insulto (firme, digna, pede respeito);
5. o gatilho é anunciado, não mostrado, e a Parte 1 termina antes do prazer;
6. o fecho da Parte 1 é aparte com pergunta de opinião + "comenta parte dois pra ver...";
7. a Parte 2 abre retomando a tensão em 1 fala, sem resumo, e tem mais 1 degrau antes da revelação;
8. cada vilão paga com callback das PRÓPRIAS palavras da Parte 1, do menor para o maior;
9. o fecho da Parte 2 é uma imagem concreta de vitória, sem moral;
10. simplicidade: no máximo 4 personagens com fala, 1 ou 2 cenários, 1 valor em dinheiro, falas de 4 a 15 palavras
    com uma ideia só e deboches concretos e citáveis;
11. frase de sentimento ou clichê (lista de frases proibidas); trecho que resume em vez de encenar; jargão; fala sem
    personalidade; vilã sem motivo; queda sem resistência; criança ou bebê presente na cena;
12. tamanho de cada parte (conte as falas){tipos}.
Depois reescreva corrigindo TUDO, mantendo os fatos do esqueleto, os papéis, o formato de linhas e o tamanho.
Responda neste formato:
### CRÍTICA
(lista)
### TEXTO REVISADO
{partes}"""


def avisos_texto(texto: str, formato: str, alvo_em_cena: float = ALVO_FALA_EM_CENA) -> list[str]:
    """O que o código confere sozinho no texto aprovado (diálogo): tamanho, tipos, apartes e falantes."""
    if formato != "dialogo":
        return []
    avisos, falantes = [], set()
    for n, linhas in sorted(separar_partes(texto).items()):
        falas = [d for d in (ler_linha(l) for l in linhas) if d and "fala" in d]
        falantes |= {d["papel"] for d in falas}
        if not (MIN_FALAS <= len(falas) <= MAX_FALAS):
            avisos.append(f"Parte {n}: {len(falas)} falas (alvo {MIN_FALAS}-{MAX_FALAS})")
        if not falas:
            continue
        sem_tipo = [d["fala"][:40] for d in falas if not d["tipo"]]
        if sem_tipo:
            avisos.append(f"Parte {n}: {len(sem_tipo)} falas sem tipo (ex.: \"{sem_tipo[0]}\")")
        em_cena = sum(d["tipo"] == "em_cena" for d in falas) / len(falas)
        if abs(em_cena - alvo_em_cena) > 0.15:
            avisos.append(f"Parte {n}: {em_cena:.0%} das falas em cena (alvo ~{alvo_em_cena:.0%})")
        apartes = [i for i, d in enumerate(falas) if d["tipo"] == "aparte"]
        permitidos = {0, len(falas) - 1} if n == 1 else {len(falas) - 1}
        if any(i not in permitidos for i in apartes) or any(falas[i]["papel"] != "protagonista" for i in apartes):
            avisos.append(f"Parte {n}: aparte fora do lugar (só a protagonista, na abertura e no fecho)")
        if n == 1 and (falas[0]["tipo"] != "aparte" or falas[-1]["tipo"] != "aparte"):
            avisos.append("Parte 1: a abertura e o fecho têm de ser apartes da protagonista")
        for d in falas:
            if d["tipo"] == "contraplano" and (not d["reage"] or d["reage"] == d["papel"]):
                avisos.append(f"Parte {n}: contraplano sem quem reage (\"{d['fala'][:40]}\")")
    if len(falantes) > 4:
        avisos.append(f"{len(falantes)} personagens com fala (máximo 4): {', '.join(sorted(falantes))}")
    return avisos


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
        como = """Cada linha "PAPEL (emoção) [TIPO]: fala" vira UMA cena, na mesma ordem: "falante" = papel em
minúsculas, "fala" = o texto da fala, "emocao" = a emoção entre parênteses, só a parte que diz como a voz soa (ação ou
gesto que vier ali vai para o prompt de imagem, não para "emocao"); "tipo" = "em_cena" para [EM CENA], "contraplano"
para [CONTRAPLANO: X] (com "reage" = x em minúsculas) e "aparte" para [APARTE]. A imagem segue o tipo. Uma linha
"CARTELA: ..." vai em "cartela_antes" da cena seguinte."""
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
você escreve seguindo as regras acima. NENHUMA imagem mostra criança ou bebê, mesmo quando a fala fala de filho,
gravidez ou bebê: mostre os adultos reagindo ou um objeto (sapatinho, berço vazio, exame dobrado); nunca escreva
baby, child, kid, toddler ou infant no prompt de imagem.

=== ESQUELETO ===
{json.dumps(esqueleto, ensure_ascii=False, indent=1)}

=== TEXTO APROVADO ===
{texto}
=== FIM DO TEXTO ==="""


def sem_acento(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto.lower()) if unicodedata.category(c) != "Mn")


def palavras(texto: str) -> list[str]:
    # tira o "PAPEL (emoção) [TIPO]:" do começo da linha: o que conta é o que a voz fala
    return re.findall(r"\w+", sem_acento(re.sub(r"^\s*[A-ZÁÉÍÓÚÇÃÕ_\-]+(\s*\([^)]*\))?(\s*\[[^\]]*\])?\s*:", "", texto,
                                                 flags=re.M)))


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


NUMEROS = set("""um uma dois duas tres quatro cinco seis sete oito nove dez onze doze treze quatorze catorze quinze
dezesseis dezessete dezoito dezenove vinte trinta quarenta cinquenta sessenta setenta oitenta noventa cem cento duzentos
duzentas trezentos quatrocentos quinhentos seiscentos setecentos oitocentos novecentos mil e""".split())
TEMPO = set("""antes depois noite noites manha tarde tardes madrugada dia dias semana semanas mes meses ano anos hora horas
minuto minutos hoje ontem amanha naquela naquele segunda terca quarta quinta sexta sabado domingo meia passado
seguinte proximo proxima volta""".split())   # "DE VOLTA À ESTUFA" marca lugar
LUGAR = {"na", "no", "nas", "nos", "em", "dentro", "fora", "perto", "atras", "longe", "debaixo"}
REBOBINA = {"antes", "passado", "passada", "ontem"}
GESTOS = set("""holding rubbing slapping pointing tossing throwing swinging planting grabbing entering running walking
reading writing scrolling kissing leaning sitting standing hugging crossing waving opening closing looking staring
eating drinking typing counting pulling pushing slamming dropping lifting picking handing showing turning tasting
chewing wiping hiding carrying""".split())


def valores_em_dinheiro(texto: str) -> list[str]:
    """Valores ditos em voz alta ("mil e oitocentos reais", "cinco mil", "1800 reais"), normalizados e sem repetição."""
    valores = []
    for trecho in re.split(r"[.!?,;:\n]+", sem_acento(texto.replace("R$", " reais "))):   # número não atravessa frase
        toks = re.findall(r"\w+", trecho)
        i = 0
        while i < len(toks):
            j = i
            while j < len(toks) and (toks[j] in NUMEROS or toks[j].isdigit()):
                j += 1
            corrida = toks[i:j]
            while corrida and corrida[-1] == "e":
                corrida = corrida[:-1]
            reais = j < len(toks) and toks[j] in ("reais", "real")
            if corrida and corrida[0] != "e" and ("mil" in corrida or reais):
                v = " ".join(corrida)
                if v not in valores:
                    valores.append(v)
            i = max(j, i + 1)
    return valores


TIPO_LINHA = {"em_cena": "EM CENA", "contraplano": "CONTRAPLANO", "aparte": "APARTE"}


def avisos_dialogo(roteiro: dict) -> list[str]:
    """Regras do formato diálogo que a avaliação de 2026-10-26 (Claude Fable 5.1, A/B cego) achou nos dois modelos."""
    avisos = []
    for p in roteiro["partes"]:
        n, cenas = p["numero"], p.get("cenas") or []
        if cenas and (cenas[0].get("cartela_antes") or "").strip():
            avisos.append(f"Parte {n}: abre com cartela (\"{cenas[0]['cartela_antes']}\"); a 1ª linha é fala (hook)")
        com_acao = []
        for i, c in enumerate(cenas, 1):
            cartela = (c.get("cartela_antes") or "").strip()
            if cartela:
                toks = re.findall(r"\w+", sem_acento(cartela))
                if n == 1 and REBOBINA & set(toks):
                    avisos.append(f"Parte 1 cena {i}: cartela rebobina (\"{cartela}\"); a Parte 1 segue em frente")
                if not (TEMPO & set(toks) or any(t.isdigit() or t in NUMEROS - {"e"} for t in toks)
                        or (toks and toks[0] in LUGAR)):
                    avisos.append(f"Parte {n} cena {i}: cartela narra ação (\"{cartela}\"); só tempo ou lugar")
            emocao = (c.get("emocao") or "").strip()
            voz = re.sub(r"holding back", "", emocao.lower())   # "holding back tears" é direção de voz, não gesto
            if len(emocao.split()) > 4 or GESTOS & set(re.findall(r"[a-z]+", voz)):
                com_acao.append(emocao)
        if com_acao:   # um aviso por parte: um por cena soterrava os outros avisos
            exemplos = "; ".join(f'"{e}"' for e in com_acao[:3])
            avisos.append(f"Parte {n}: {len(com_acao)} emoções com ação ou longas demais (ex.: {exemplos}); "
                          "a emoção diz só como a voz soa")
    valores = valores_em_dinheiro(" ".join(c.get("fala", "") for p in roteiro["partes"] for c in p.get("cenas") or []))
    if len(valores) > 1:
        avisos.append(f"{len(valores)} valores em dinheiro na história (máximo 1, \"Simplicidade\"): {', '.join(valores)}")
    # tipos de fala, apartes e falantes (motor de ironia dramática); o mesmo conferido no texto, agora no JSON.
    # Roteiro antigo (sem "tipo") fica de fora. Contraplano sem "reage" vira reage = falante: o aviso aponta.
    if not any(c.get("tipo") for p in roteiro["partes"] for c in p.get("cenas") or []):
        return avisos
    texto = "\n".join(f"### PARTE {p['numero']}\n" + "\n".join(
        f"{c['falante'].upper()} ({c.get('emocao', '')}) [{TIPO_LINHA.get(c.get('tipo'), '')}"
        f"{': ' + (c.get('reage') or c['falante']).upper() if c.get('tipo') == 'contraplano' else ''}]: {c['fala']}"
        for c in p.get("cenas") or []) for p in roteiro["partes"])
    avisos += avisos_texto(texto, "dialogo")
    return avisos


def avisos_de_escrita(roteiro: dict, bible: str, falado_por_parte: dict[int, str]) -> list[str]:
    """Frase proibida (clichê de sentimento), gancho final que anuncia em vez de revelar e, no diálogo, as regras de
    hook, cartela, emoção e dinheiro (`avisos_dialogo`)."""
    avisos, proibidas = [], ler_proibidas(bible)
    if roteiro.get("formato") == "dialogo":
        avisos += avisos_dialogo(roteiro)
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
        aparte = bool(p.get("cenas")) and p["cenas"][-1].get("tipo") == "aparte"
        # bíblia (motor de ironia): a protagonista não anuncia vingança; o fecho da Parte 1 é aparte com pergunta
        if quem == "protagonista" and ANUNCIO.search(gancho) and "?" not in gancho and not aparte:
            avisos.append(f"Parte {p['numero']}: fim anuncia vingança em vez de deixar o gatilho -> {gancho[:70]}")
    return avisos
