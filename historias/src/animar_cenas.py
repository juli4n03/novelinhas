"""
Etapa 2b da esteira (opcional, paga): anima cenas com image-to-video.

A imagem pronta da cena (etapa 2) vira o primeiro quadro de um clipe CURTO em que os personagens se mexem; o rosto
continua o da referência. O prompt é a descrição da cena (prompt_imagem do roteiro) mais a direção de movimento do
bloco (seção "Movimento por bloco" da bíblia). A voz é a nossa: a montagem descarta o som do clipe e, se a cena
ficar mais tempo na tela que o clipe, segura o último quadro sob o mesmo Ken Burns das imagens.

O custo cai gerando menos segundos: clipe = min(tempo da cena na tela, ANIMAR_MAX_SEG [5 s]), arredondado para a
menor duração que o modelo aceita e que cubra esse alvo. Cena com fala: alvo = duração da 1ª fala + 0,4 s, porque a
montagem segura o 1º quadro e só solta o clipe 0,2 s antes da fala (a boca mexe enquanto o personagem fala). Com --boomerang, cenas de bloco escalada/contexto usam um
clipe de metade do tempo tocado em vai-e-volta (ex.: 4 s cobrem 8 s de tela sem custo extra).

Fornecedor e modelo (.env ou flags):
    ANIMAR_PROVIDER=veo         padrão; Gemini API (GEMINI_API_KEY_IMAGEM); ANIMAR_MODEL padrão
                                veo-3.1-lite-generate-preview: 4, 6 ou 8 s, 720p 9:16, US$ 0,05/s; áudio sempre
                                ligado (a montagem descarta)
    ANIMAR_PROVIDER=dashscope   Alibaba Model Studio, Singapura (DASHSCOPE_API_KEY); ANIMAR_MODEL padrão
                                vidu/viduq2-pro-fast_img2video (1-10 s, US$ 0,016/s; também wan2.6/2.2-i2v-flash).
                                Em espera: a conta ainda dá 403 AccessDenied.Unpurchased em todo modelo de vídeo
    ANIMAR_PROVIDER=omni        gemini-omni-1.1-flash; clipe sempre ~10 s, ~US$ 1,02 cada (usado na fazenda)

Uso:
    python src/animar_cenas.py --dry-run                       # plano, custo do modo escolhido e tabela por modo
    python src/animar_cenas.py --pasta output/<data>-<slug>    # híbrido: hook + virada + cliffhanger de cada parte
    python src/animar_cenas.py --modo tudo --boomerang         # todas as cenas com personagem, menos as de contexto
    python src/animar_cenas.py --cenas 1:0 --sim               # só estas (PARTE:CENA; cena 0 = hook)
    python src/animar_cenas.py --provedor omni --saida clipes_omni   # outro fornecedor, outra pasta

Saída (dentro da pasta da história; --saida troca "clipes"):
    clipes/parte_N/cena_XX.mp4            -> clipe 9:16 (com --boomerang, já em vai-e-volta)
    clipes/parte_N/cena_XX_original.mp4   -> o clipe como veio da API, quando houve vai-e-volta
    clipes/clipes.json                    -> modelo, duração pedida, duração real, custo de cada clipe

Custa dinheiro: o custo estimado é impresso e confirmado antes de qualquer chamada (--sim pula a pergunta).
Clipes que já existem nunca são refeitos; para refazer um, apague o arquivo.
"""

import argparse
import base64
import json
import math
import os
import re
import subprocess
import sys
import time
from datetime import date
from pathlib import Path

from dotenv import load_dotenv

from gerar_imagens import existente
from gerar_roteiro import (
    BIBLE, HTTP_INTERACTIONS, RAIZ, TENTATIVAS_API, codigo_http, erro_transitorio, imagens_da_parte, ler_fichas,
    ler_itens, ultima_historia,
)
from montar_video import achar_ffmpeg, duracao_midia

PROVEDORES = ["wavespeed", "veo", "dashscope", "omni"]
# Decisão do dono, 2026-10-24: Vidu pela WaveSpeed. Veo 3.1 Lite responde 404 "no longer available" na Gemini API;
# a Alibaba dá 403 AccessDenied.Unpurchased em todo modelo de vídeo (código mantido, fora do padrão).
PROVEDOR_PADRAO = "wavespeed"
MODELO_PADRAO = {"wavespeed": "vidu/q2-pro/image-to-video-fast", "veo": "veo-3.1-lite-generate-preview",
                 "dashscope": "vidu/viduq2-pro-fast_img2video", "omni": "gemini-omni-1.1-flash"}
MAX_SEG_PADRAO = 5          # ANIMAR_MAX_SEG: teto do clipe pedido, em segundos
FOLGA_FALA = 0.4            # cena com fala: clipe = fala + 0,2 s antes + 0,2 s depois (montar_video.ANTECIPA_CLIPE)
BLOCOS_BOOMERANG = {"escalada", "contexto"}   # nunca em hook, virada ou cliffhanger
BLOCOS_SO_IMAGEM = {"contexto"}               # no modo tudo: plano de ambiente fica com imagem + Ken Burns
NAO_ANTAGONISTAS = {"protagonista", "aliada", "patriarca", "figurante"}   # quem fala sem ser o "vilão" da cena
TETO_HIBRIDO_USD = 2.0      # teto do dono por história no modo híbrido (handoff de vozes, 2026-10-25)

# WaveSpeed (revendedor; WAVESPEED_API_KEY). Preço em 720p (página do modelo, 2026-10-24): US$ 0,04 pelo
# primeiro segundo + US$ 0,01 por segundo a mais; duração 1-8 s; prompt até 2.000 caracteres. A imagem vai por
# upload (/api/v3/media/upload/binary -> download_url); bgm (música) vem ligado por padrão e é desligado aqui.
MODELOS_WAVESPEED = {
    "vidu/q2-pro/image-to-video-fast": {"base": 0.04, "por_segundo": 0.01, "duracao": (1, 8), "prompt": 2000},
}
URL_WAVESPEED = "https://api.wavespeed.ai/api/v3"
CONSULTA_WAVESPEED_S, ESPERA_MAX_WAVESPEED_S = 3, 900

# Veo na Gemini API. O id não aparece em models.list(); models.get() responde, mas gerar dá 404 "no longer
# available" (2026-10-24). US$/s em 720p: preço de lista informado pelo dono (Lite) e doc (Fast).
PRECO_VEO = {"veo-3.1-lite-generate-preview": 0.05, "veo-3.1-fast-generate-preview": 0.10}
DURACOES_VEO = (4, 6, 8)    # únicas durações aceitas (doc do Veo 3.1)
CONSULTA_VEO_S, ESPERA_MAX_VEO_S = 10, 900

# Omni: US$ por milhão de tokens (página de preços, 2026-10-24). Um clipe 720p de 10 s deu 57.920 tokens de vídeo.
PRECO_TOKENS = {"gemini-omni-1.1-flash": {"entrada": 1.50, "texto": 9.00, "video": 17.50}}
TOKENS_VIDEO_POR_CLIPE = 58_000
TIMEOUT_CLIPE_MS = 600_000   # o clipe vem na resposta; levou ~40 s no teste

# Model Studio (Alibaba), Singapura: US$ por segundo em 720P (página de preços, 2026-10-24); a marca d'água não
# muda o preço (só duração e resolução). duracao = (mínimo, máximo) em segundos; prompt = limite de caracteres;
# imagem = como a imagem vai no pedido (Wan aceita data URI em img_url; Vidu só URL, então upload temporário oss://).
MODELOS_ALIBABA = {
    "vidu/viduq2-pro-fast_img2video": {"preco": 0.016, "duracao": (1, 10), "prompt": 5000, "imagem": "oss"},
    "wan2.6-i2v-flash": {"preco": 0.025, "duracao": (2, 15), "prompt": 1500, "imagem": "base64"},
    "wan2.2-i2v-flash": {"preco": 0.036, "duracao": (5, 5), "prompt": 800, "imagem": "base64"},
}
URL_ALIBABA_PADRAO = "https://dashscope-intl.aliyuncs.com"   # com DASHSCOPE_WORKSPACE usa o endereço do workspace
CONSULTA_ALIBABA_S, ESPERA_MAX_ALIBABA_S = 15, 900

MIME = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}
INSTRUCOES = ("Keep every character's design, colors, clothes and the setting exactly as in the image; "
              "same framing, no camera cuts, no new characters, no text or logos. "
              "No dialogue and no lip movement: only natural body motion and ambient sound.")


class ErroVideo(Exception):
    """Erro HTTP do provedor de vídeo, no formato que codigo_http()/erro_transitorio() entendem."""

    def __init__(self, status_code: int, message: str):
        super().__init__(f"{status_code}: {message}")
        self.status_code, self.message = status_code, message


# ---------------------------------------------------------------- duração e custo

def duracao_clipe(provedor: str, modelo: str, alvo_s: float) -> int:
    """Menor duração que o modelo aceita e que cubra o alvo (ou a maior possível, se nenhuma cobrir)."""
    if provedor == "omni":
        return 10
    if provedor == "veo":
        return next((d for d in DURACOES_VEO if d >= alvo_s - 0.05), DURACOES_VEO[-1])
    tabela = MODELOS_WAVESPEED if provedor == "wavespeed" else MODELOS_ALIBABA
    minimo, maximo = tabela.get(modelo, {}).get("duracao", (5, 5))
    return min(max(math.ceil(alvo_s - 0.05), minimo), maximo)


def preco_por_segundo(provedor: str, modelo: str) -> float | None:
    """Preço marginal por segundo (a WaveSpeed ainda cobra a base por clipe; ver custo_clipe)."""
    if provedor == "veo":
        return PRECO_VEO.get(modelo)
    if provedor == "dashscope":
        return MODELOS_ALIBABA.get(modelo, {}).get("preco")
    if provedor == "wavespeed":
        return MODELOS_WAVESPEED.get(modelo, {}).get("por_segundo")
    return None


def custo_clipe(provedor: str, modelo: str, duracao: int) -> float | None:
    if provedor == "wavespeed":
        spec = MODELOS_WAVESPEED.get(modelo)
        return spec["base"] + spec["por_segundo"] * max(duracao - 1, 0) if spec else None
    preco = preco_por_segundo(provedor, modelo)
    return duracao * preco if preco else None


def custo_estimado(provedor: str, modelo: str, duracoes: list[int]) -> float | None:
    if provedor == "omni":
        preco = PRECO_TOKENS.get(modelo)
        return len(duracoes) * TOKENS_VIDEO_POR_CLIPE * preco["video"] / 1e6 if preco else None
    custos = [custo_clipe(provedor, modelo, d) for d in duracoes]
    return None if None in custos else sum(custos)


def custo_omni(modelo: str, uso) -> float | None:
    preco = PRECO_TOKENS.get(modelo)
    if not preco or uso is None:
        return None
    video = sum(m.tokens for m in (uso.output_tokens_by_modality or []) if m.modality == "video")
    texto = (uso.total_output_tokens or 0) - video + (uso.total_thought_tokens or 0)
    return ((uso.total_input_tokens or 0) * preco["entrada"] + texto * preco["texto"] + video * preco["video"]) / 1e6


# ---------------------------------------------------------------- plano

def bloco_da_cena(parte: dict, cena: int) -> str:
    return "hook" if cena == 0 else parte["cenas"][cena - 1].get("bloco", "escalada")


def falantes_da_cena(parte: dict) -> dict[int, list[str]]:
    """cena -> quem fala nela (segmentos de fala de personagem, não da narradora), pelos segmentos do roteiro."""
    falas = {}
    for s in parte.get("segmentos", []):
        if s["tipo"] == "fala" or s.get("falante", "protagonista") != "protagonista":
            falas.setdefault(s["cena"], []).append(s.get("falante", "protagonista"))
    return falas


def escolher_cenas(parte: dict, modo: str, com_fala: bool = True) -> list[int]:
    """Cenas com imagem própria a animar.

    Híbrido: hook, 1ª virada, a imagem que fica no cliffhanger/desfecho e a 1ª cena com fala de antagonista (o momento
    de maior comentário; com_fala=False tira). Tudo: todas, menos as de contexto (plano de ambiente fica com imagem +
    Ken Burns). Só cenas com personagem: no close de um objeto o modelo inventa uma pessoa segurando o objeto (bíblia).
    """
    com_personagem = [i for i, papeis, _ in imagens_da_parte(parte) if papeis]
    if modo == "tudo":
        return [i for i in com_personagem if bloco_da_cena(parte, i) not in BLOCOS_SO_IMAGEM]
    ultima = parte["cenas"][-1].get("imagem", len(parte["cenas"]))   # no diálogo a última fala pode reusar imagem
    virada = next((i for i in com_personagem if i and bloco_da_cena(parte, i) == "virada"), None)
    falas = falantes_da_cena(parte)
    vila = next((i for i in com_personagem if any(f not in NAO_ANTAGONISTAS for f in falas.get(i, []))), None)
    return [i for i in com_personagem if i in (0, virada, ultima) or (com_fala and i == vila)]


def descricao_curta(ficha: str) -> str:
    """Como o modelo de vídeo reconhece o personagem na imagem: 'red chili pepper' (frutas) ou o começo da ficha."""
    m = re.search(r"anthropomorphic (.+?) head", ficha)
    return m.group(1) if m else ", ".join(ficha.split(", ")[:2])


def segundos_na_tela(tempos_parte: dict | None, cena: int) -> float:
    """Quanto tempo a imagem da cena fica na tela (segmentos que a usam), pelo voz/tempos.json."""
    if not tempos_parte:
        return 5.0
    return sum(s["fim"] - s["inicio"] for s in tempos_parte["segmentos"] if s["cena"] == cena) or 5.0


def segundos_de_fala(tempos_parte: dict | None, cena: int) -> float | None:
    """Duração da 1ª fala de personagem na cena + a folga em volta (a montagem toca o clipe a partir dela)."""
    for s in (tempos_parte or {}).get("segmentos", []):
        if s["cena"] == cena and (s["tipo"] == "fala" or s.get("falante", "protagonista") != "protagonista"):
            return s["fim"] - s["inicio"] + FOLGA_FALA
    return None


def montar_prompt(prompt_imagem: str, direcao: str, regra_tema: str = "", limite: int | None = None,
                  falantes: list[str] | None = None) -> str:
    """Prompt do clipe. Cena com fala (nível A de boca): pede boca em movimento, sem áudio nem sincronia."""
    instrucoes = INSTRUCOES
    if falantes:
        quem = " and the ".join(dict.fromkeys(falantes))
        instrucoes = (instrucoes.replace("No dialogue and no lip movement: only natural body motion and ambient sound.",
                                         "No audio needed.")
                      + f" The {quem} character is speaking, mouth moving naturally, expressive face, "
                        "small head movements.")
    fixo = f"Motion: {direcao} {instrucoes} {regra_tema}".strip()
    cena = f"Animate this exact 3D animated film still. Scene: {prompt_imagem}."
    if limite and len(cena) + 1 + len(fixo) > limite:   # limite do modelo: corta a descrição, nunca a direção
        cena = cena[:max(limite - len(fixo) - 5, 0)].rstrip() + "..."
    return f"{cena} {fixo}"


def planejar(roteiro: dict, tempos: dict, modo: str, escolhidas: set | None, boomerang: bool, provedor: str,
             modelo: str, max_seg: float, com_fala: bool = True) -> list[dict]:
    """Cenas a animar com a duração do clipe: min(tela, max_seg), ou metade da tela em vai-e-volta (até max_seg)."""
    itens = []
    for p in roteiro["partes"]:
        n = p["numero"]
        cenas = sorted(c for (q, c) in escolhidas if q == n) if escolhidas else escolher_cenas(p, modo, com_fala)
        for i in cenas:
            bloco, tela = bloco_da_cena(p, i), segundos_na_tela(tempos.get(n), i)
            fala = segundos_de_fala(tempos.get(n), i)
            vai_volta = boomerang and bloco in BLOCOS_BOOMERANG and fala is None
            alvo = min(fala, tela) if fala else (tela / 2 if vai_volta else tela)
            duracao = duracao_clipe(provedor, modelo, min(alvo, max_seg))
            itens.append({"parte": n, "cena": i, "bloco": bloco, "tela": tela, "duracao": duracao,
                          "boomerang": vai_volta})
    return itens


# ---------------------------------------------------------------- Veo (Gemini API)

def gerar_veo(cliente, modelo: str, imagem: Path, prompt: str, negativo: str,
              duracao: int) -> tuple[bytes, float | None, dict]:
    """Operação longa da Gemini API: cria, consulta a cada 10 s e baixa o MP4. O áudio vem sempre (descartado)."""
    from google.genai import errors, types

    config = types.GenerateVideosConfig(
        aspect_ratio="9:16", resolution="720p", duration_seconds=duracao, number_of_videos=1,
        person_generation="allow_adult",   # único valor aceito em image-to-video
        negative_prompt=negativo or None,
    )
    imagem_api = types.Image(image_bytes=imagem.read_bytes(), mime_type=MIME.get(imagem.suffix.lower(), "image/png"))
    for tentativa in range(1, TENTATIVAS_API + 1):
        try:
            operacao = cliente.models.generate_videos(model=modelo, prompt=prompt, image=imagem_api, config=config)
            break
        except errors.APIError as e:
            if not erro_transitorio(e) or tentativa == TENTATIVAS_API:
                raise
            espera = 30 * tentativa
            print(f"    Veo respondeu {e.code}; nova tentativa em {espera}s...", flush=True)
            time.sleep(espera)
    inicio = time.time()
    while not operacao.done:
        if time.time() - inicio > ESPERA_MAX_VEO_S:
            raise ErroVideo(200, f"operação {operacao.name} sem resposta depois de {ESPERA_MAX_VEO_S // 60} min")
        time.sleep(CONSULTA_VEO_S)
        operacao = cliente.operations.get(operacao)
    if operacao.error:
        raise ErroVideo(200, f"operação {operacao.name} falhou: {operacao.error}")
    resposta = operacao.response or operacao.result
    videos = (resposta.generated_videos or []) if resposta else []
    if not videos:
        motivos = getattr(resposta, "rai_media_filtered_reasons", None) if resposta else None
        raise ErroVideo(200, f"o Veo não devolveu vídeo (filtro de segurança: {motivos}); ajuste o prompt")
    dados = cliente.files.download(file=videos[0].video) or videos[0].video.video_bytes
    preco = PRECO_VEO.get(modelo)
    return dados, duracao * preco if preco else None, {"operacao": operacao.name}


# ---------------------------------------------------------------- WaveSpeed

def chamar_wavespeed(cliente, metodo: str, caminho: str, **kw) -> dict:
    """Uma chamada à API da WaveSpeed; devolve o conteúdo de "data" (as respostas vêm embrulhadas nele)."""
    for tentativa in range(1, TENTATIVAS_API + 1):
        r = cliente.request(metodo, f"{URL_WAVESPEED}{caminho}", **kw)
        corpo = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
        if r.status_code < 400:
            return corpo.get("data", corpo)
        erro = ErroVideo(r.status_code, str(corpo.get("message") or r.text[:300]))
        if not erro_transitorio(erro) or tentativa == TENTATIVAS_API:
            raise erro
        espera = 30 * tentativa
        print(f"    WaveSpeed respondeu {r.status_code}; nova tentativa em {espera}s...", flush=True)
        time.sleep(espera)


def gerar_wavespeed(cliente, modelo: str, imagem: Path, prompt: str,
                    duracao: int) -> tuple[bytes, float | None, dict]:
    """Sobe a imagem, cria a tarefa, consulta a cada 3 s e baixa o MP4. Sem música (bgm) e sem som usado."""
    import httpx

    envio = chamar_wavespeed(cliente, "POST", "/media/upload/binary", files={
        "file": (imagem.name, imagem.read_bytes(), MIME.get(imagem.suffix.lower(), "image/png"))})
    tarefa = chamar_wavespeed(cliente, "POST", f"/{modelo}", json={
        "prompt": prompt, "image": envio["download_url"], "duration": duracao, "resolution": "720p",
        "bgm": False, "movement_amplitude": "auto"})
    inicio = time.time()
    while True:
        estado = chamar_wavespeed(cliente, "GET", f"/predictions/{tarefa['id']}/result")
        if estado.get("status") == "completed":
            break
        if estado.get("status") in ("failed", "cancelled", "timeout", "deleted"):
            raise ErroVideo(200, f"tarefa {tarefa['id']} {estado.get('status')}: {estado.get('error', '')}")
        if time.time() - inicio > ESPERA_MAX_WAVESPEED_S:
            raise ErroVideo(200, f"tarefa {tarefa['id']} ainda {estado.get('status')} depois de "
                                 f"{ESPERA_MAX_WAVESPEED_S // 60} min")
        time.sleep(CONSULTA_WAVESPEED_S)
    # link do resultado: baixa sem a chave da WaveSpeed
    video = httpx.get(estado["outputs"][0], timeout=120, follow_redirects=True)
    video.raise_for_status()
    return video.content, custo_clipe("wavespeed", modelo, duracao), {"tarefa": tarefa["id"]}


# ---------------------------------------------------------------- Omni (Gemini API)

def gerar_omni(cliente, modelo: str, imagem: Path, prompt: str) -> tuple[bytes, float | None, dict]:
    """Uma chamada à Interactions API: o vídeo volta na resposta. Devolve (mp4, custo, extras para o registro)."""
    for tentativa in range(1, TENTATIVAS_API + 1):
        try:
            r = cliente.interactions.create(
                model=modelo,
                input=[{"type": "image", "data": base64.b64encode(imagem.read_bytes()).decode(),
                        "mime_type": MIME.get(imagem.suffix.lower(), "image/png")},
                       {"type": "text", "text": prompt}],
                response_format={"type": "video", "aspect_ratio": "9:16", "resolution": "720p"},
            )
            break
        except Exception as e:   # erros da Interactions API não herdam de google.genai.errors.APIError
            if codigo_http(e) is None or not erro_transitorio(e) or tentativa == TENTATIVAS_API:
                raise
            espera = 30 * tentativa
            print(f"    API respondeu {codigo_http(e)}; nova tentativa em {espera}s...", flush=True)
            time.sleep(espera)
    video = getattr(r, "output_video", None)
    if not video or not video.data:
        raise ErroVideo(200, "o modelo não devolveu vídeo (bloqueio ou recusa); ajuste o prompt")
    return base64.b64decode(video.data), custo_omni(modelo, getattr(r, "usage", None)), {}


# ---------------------------------------------------------------- Model Studio (Alibaba)

def url_alibaba() -> str:
    if os.environ.get("DASHSCOPE_BASE_URL"):
        # o console mostra o endereço com /api/v1 no fim; os caminhos daqui já começam com /api/v1
        return os.environ["DASHSCOPE_BASE_URL"].rstrip("/").removesuffix("/api/v1")
    workspace = os.environ.get("DASHSCOPE_WORKSPACE")
    return f"https://{workspace}.ap-southeast-1.maas.aliyuncs.com" if workspace else URL_ALIBABA_PADRAO


def chamar_alibaba(cliente, metodo: str, caminho: str, **kw) -> dict:
    for tentativa in range(1, TENTATIVAS_API + 1):
        r = cliente.request(metodo, f"{url_alibaba()}{caminho}", **kw)
        corpo = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
        if r.status_code < 400:
            return corpo
        erro = ErroVideo(r.status_code, f"{corpo.get('code', '')} {corpo.get('message', r.text[:300])}".strip())
        if not erro_transitorio(erro) or tentativa == TENTATIVAS_API:
            raise erro
        espera = 30 * tentativa
        print(f"    Model Studio respondeu {r.status_code}; nova tentativa em {espera}s...", flush=True)
        time.sleep(espera)


def enviar_temporario(cliente, modelo: str, imagem: Path) -> str:
    """Upload temporário do Model Studio (para modelos que só aceitam URL): devolve oss://..., apagado em 48 h.

    A credencial é por modelo: o arquivo só vale na chamada do mesmo modelo.
    """
    import httpx

    politica = chamar_alibaba(cliente, "GET", "/api/v1/uploads", params={"action": "getPolicy", "model": modelo})["data"]
    chave = f"{politica['upload_dir']}/{imagem.name}"
    r = httpx.post(politica["upload_host"], timeout=120, data={   # campos na ordem da documentação; o arquivo por último
        "OSSAccessKeyId": politica["oss_access_key_id"], "policy": politica["policy"],
        "Signature": politica["signature"], "key": chave, "x-oss-object-acl": politica["x_oss_object_acl"],
        "x-oss-forbid-overwrite": politica["x_oss_forbid_overwrite"], "success_action_status": "200",
    }, files={"file": (imagem.name, imagem.read_bytes(), MIME.get(imagem.suffix.lower(), "image/png"))})
    if r.status_code != 200:
        raise ErroVideo(r.status_code, f"upload temporário recusado: {r.text[:300]}")
    return f"oss://{chave}"


def gerar_alibaba(cliente, modelo: str, imagem: Path, prompt: str, negativo: str,
                  duracao: int, audio: Path | None = None) -> tuple[bytes, float | None, dict]:
    """Tarefa assíncrona do Model Studio: cria, consulta a cada 15 s e baixa o MP4 (o link vale 24 h).

    `audio` fica preparado para o lip-sync real (wan2.7-i2v aceita áudio de entrada: imagem + voz da fala gera a boca
    sincronizada, ~US$ 0,10/s). NÃO está ligado: ninguém passa áudio, e ativar depende de o dono autorizar e de a conta
    da Alibaba destravar (handoff de vozes, seção 8).
    """
    if audio is not None:
        raise NotImplementedError("lip-sync por áudio (wan2.7-i2v) ainda não foi autorizado")
    spec = MODELOS_ALIBABA.get(modelo, {"duracao": (5, 5), "imagem": "base64"})
    parametros = {"resolution": "720P", "watermark": False}
    cabecalhos = {"X-DashScope-Async": "enable"}
    if spec["imagem"] == "oss":   # Vidu: imagem em media[], só por URL; sem prompt negativo documentado
        entrada = {"prompt": prompt, "media": [{"type": "image", "url": enviar_temporario(cliente, modelo, imagem)}]}
        cabecalhos["X-DashScope-OssResourceResolve"] = "enable"   # sem isto o oss:// é recusado
        parametros["duration"] = duracao
    else:                         # Wan: data URI em img_url, prompt negativo, sem reescrever o prompt
        mime = MIME.get(imagem.suffix.lower(), "image/png")
        entrada = {"prompt": prompt, "negative_prompt": negativo[:500],
                   "img_url": f"data:{mime};base64,{base64.b64encode(imagem.read_bytes()).decode()}"}
        parametros["prompt_extend"] = False
        if spec["duracao"][1] > 5:   # wan2.2 é fixo em 5 s e não aceita duration/audio
            parametros.update(duration=duracao, audio=False)
    tarefa = chamar_alibaba(cliente, "POST", "/api/v1/services/aigc/video-generation/video-synthesis",
                            headers=cabecalhos, json={"model": modelo, "input": entrada, "parameters": parametros})
    task_id = tarefa["output"]["task_id"]
    inicio = time.time()
    while True:
        time.sleep(CONSULTA_ALIBABA_S)
        estado = chamar_alibaba(cliente, "GET", f"/api/v1/tasks/{task_id}")
        situacao = estado["output"]["task_status"]
        if situacao == "SUCCEEDED":
            break
        if situacao in ("FAILED", "CANCELED", "UNKNOWN"):
            saida = estado["output"]
            raise ErroVideo(200, f"tarefa {task_id} {situacao}: {saida.get('code', '')} {saida.get('message', '')}")
        if time.time() - inicio > ESPERA_MAX_ALIBABA_S:
            raise ErroVideo(200, f"tarefa {task_id} ainda {situacao} depois de {ESPERA_MAX_ALIBABA_S // 60} min")
    import httpx

    # link pré-assinado do OSS: baixa sem a chave da DashScope (não vaza a chave nem mistura duas autenticações)
    video = httpx.get(estado["output"]["video_url"], timeout=120, follow_redirects=True)
    video.raise_for_status()
    uso = estado.get("usage") or {}
    segundos = uso.get("duration") or duracao
    preco = spec.get("preco")
    return video.content, segundos * preco if preco else None, {"task_id": task_id, "tamanho": uso.get("size")}


# ---------------------------------------------------------------- vai-e-volta

def fazer_boomerang(ffmpeg: str, original: Path, destino: Path) -> None:
    """Clipe + o mesmo clipe de trás para frente, sem som: o dobro do tempo de tela pelo mesmo custo."""
    r = subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-i", str(original), "-filter_complex",
                        "[0:v]split[ida][b];[b]reverse,trim=start_frame=1,setpts=PTS-STARTPTS[volta];"
                        "[ida][volta]concat=n=2:v=1:a=0[v]",
                        "-map", "[v]", "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", str(destino)],
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"ffmpeg falhou no vai-e-volta: {r.stderr[-500:]}")


# ---------------------------------------------------------------- main

def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pasta", type=Path, help="pasta da história em output/ (padrão: a mais recente)")
    ap.add_argument("--modo", choices=["hibrido", "tudo"], default="hibrido",
                    help="hibrido: hook + virada + cliffhanger de cada parte; tudo: todas as cenas, menos contexto")
    ap.add_argument("--cenas", nargs="+", metavar="PARTE:CENA", help="só estas cenas, ex.: 1:0 2:4 (ignora --modo)")
    ap.add_argument("--boomerang", action="store_true",
                    help="escalada/contexto: clipe de metade do tempo em vai-e-volta (cobre o dobro, mesmo custo)")
    ap.add_argument("--sem-fala", action="store_true",
                    help="híbrido: não inclui a 1ª cena com fala de antagonista de cada parte (economiza)")
    ap.add_argument("--provedor", choices=PROVEDORES, default=None,
                    help=f"padrão: ANIMAR_PROVIDER do .env ou {PROVEDOR_PADRAO}")
    ap.add_argument("--modelo", default=None, help="padrão: ANIMAR_MODEL do .env ou o padrão do fornecedor")
    ap.add_argument("--max-seg", type=float, default=None, help=f"teto do clipe em s (ANIMAR_MAX_SEG; padrão {MAX_SEG_PADRAO})")
    ap.add_argument("--saida", default="clipes", help="pasta dos clipes dentro da história (padrão: clipes)")
    ap.add_argument("--limite", type=int, help="gera no máximo N clipes nesta rodada")
    ap.add_argument("--sim", action="store_true", help="não pergunta antes de gastar")
    ap.add_argument("--dry-run", action="store_true", help="não chama a API; mostra o plano e o custo")
    args = ap.parse_args()

    load_dotenv(RAIZ / ".env")
    provedor = args.provedor or os.environ.get("ANIMAR_PROVIDER", PROVEDOR_PADRAO)
    if provedor not in PROVEDORES:
        print(f"ANIMAR_PROVIDER inválido: {provedor} (use {', '.join(PROVEDORES)}).", file=sys.stderr)
        return 1
    modelo = args.modelo or os.environ.get("ANIMAR_MODEL") or MODELO_PADRAO[provedor]
    max_seg = args.max_seg or float(os.environ.get("ANIMAR_MAX_SEG", MAX_SEG_PADRAO))
    pasta = args.pasta.resolve() if args.pasta else ultima_historia()
    if pasta is None or not (pasta / "roteiro.json").exists():
        print("Nenhum roteiro.json encontrado (rode a etapa 1 ou passe --pasta).", file=sys.stderr)
        return 1
    roteiro = json.loads((pasta / "roteiro.json").read_text(encoding="utf-8"))
    tempos_json = pasta / "voz" / "tempos.json"
    tempos = ({p["numero"]: p for p in json.loads(tempos_json.read_text(encoding="utf-8"))["partes"]}
              if tempos_json.exists() else {})
    direcoes = ler_itens(BIBLE.read_text(encoding="utf-8"), "Movimento por bloco")
    if "hook" not in direcoes:
        print("bible.md sem a seção 'Movimento por bloco' no formato `id` esperado.", file=sys.stderr)
        return 1

    regra_tema = direcoes.get(roteiro.get("tema", "realista"), "")   # ex.: `frutas` (cabeça é a fruta, sem humanos)
    negativo = direcoes.get("negativo", "")
    if roteiro.get("tema") == "frutas":
        negativo = f"{negativo}, {direcoes.get('negativo_frutas', '')}".strip(", ")
    limite_prompt = {"dashscope": MODELOS_ALIBABA, "wavespeed": MODELOS_WAVESPEED}.get(provedor, {}).get(
        modelo, {}).get("prompt")
    escolhidas = {tuple(int(x) for x in c.split(":")) for c in args.cenas} if args.cenas else None
    prompts = {(p["numero"], i): pr for p in roteiro["partes"] for i, _, pr in imagens_da_parte(p)}
    partes = {p["numero"]: p for p in roteiro["partes"]}
    # história plano a plano guarda as fichas do próprio elenco (pode ser um elenco antigo da bíblia)
    fichas = roteiro.get("fichas_elenco") or ler_fichas(BIBLE.read_text(encoding="utf-8"), roteiro.get("tema", "realista"))
    com_fala = not args.sem_fala

    plano, avisos = [], []
    for item in planejar(roteiro, tempos, args.modo, escolhidas, args.boomerang, provedor, modelo, max_seg, com_fala):
        n, i = item["parte"], item["cena"]
        imagem = existente(pasta / "imagens" / f"parte_{n}", f"cena_{i:02d}")
        if imagem is None or (n, i) not in prompts:
            avisos.append(f"Parte {n} cena {i}: sem imagem própria (rode a etapa 2); pulada")
            continue
        destino = pasta / args.saida / f"parte_{n}" / f"cena_{i:02d}.mp4"
        # história plano a plano (gerar_planos.py): cada plano traz o próprio movimento; senão, o do bloco (bíblia)
        movimento = partes[n].get("movimento_hook") if i == 0 else partes[n]["cenas"][i - 1].get("movimento")
        direcao = movimento or direcoes.get(bloco_da_cena(partes[n], i), direcoes["escalada"])
        falantes = [descricao_curta(fichas[f]) if f in fichas else f
                    for f in falantes_da_cena(partes[n]).get(i, [])]
        plano.append({**item, "imagem": imagem, "destino": destino, "pronto": destino.exists(), "falantes": falantes,
                      "prompt": montar_prompt(prompts[(n, i)], direcao, regra_tema, limite_prompt, falantes)})

    pendentes = [item for item in plano if not item["pronto"]]
    if args.limite is not None:
        pendentes = pendentes[:args.limite]
    estimado = custo_estimado(provedor, modelo, [item["duracao"] for item in pendentes])
    custo = f"US$ {estimado:.2f}" if estimado is not None else "preço desconhecido para este modelo"
    preco = preco_por_segundo(provedor, modelo)
    print(f"História: {roteiro['titulo']}  ({pasta.name})")
    print(f"Fornecedor: {provedor} | modelo: {modelo} (720p, 9:16) | teto {max_seg:g} s"
          f"{' | vai-e-volta em escalada/contexto' if args.boomerang else ''} -> {args.saida}/")
    print(f"Clipes: {len(plano)} no plano, {sum(i['pronto'] for i in plano)} prontos, {len(pendentes)} a gerar agora "
          f"({sum(i['duracao'] for i in pendentes)} s de vídeo) -> custo estimado {custo}")
    total_plano = custo_estimado(provedor, modelo, [item["duracao"] for item in plano])
    if args.modo == "hibrido" and not args.cenas and total_plano is not None and total_plano > TETO_HIBRIDO_USD:
        avisos.append(f"híbrido custa US$ {total_plano:.2f} por história, acima do teto de US$ {TETO_HIBRIDO_USD:.2f}"
                      + (": rode com --sem-fala para tirar as cenas de fala" if com_fala else ""))
    for a in avisos:
        print(f"  AVISO: {a}")

    if args.dry_run:
        for item in pendentes:
            vv = f", vai-e-volta cobre {2 * item['duracao']} s" if item["boomerang"] else ""
            fala = f", fala: {' + '.join(item['falantes'])}" if item["falantes"] else ""
            print(f"  parte {item['parte']} cena {item['cena']:02d} [{item['bloco']}, {item['tela']:.1f} s na tela -> "
                  f"clipe {item['duracao']} s{vv}{fala}]")
        tarifa = (f"US$ {MODELOS_WAVESPEED[modelo]['base']:.2f} por clipe + US$ {preco:.3f}/s além do 1º"
                  if provedor == "wavespeed" and modelo in MODELOS_WAVESPEED else
                  f"US$ {preco:.3f}/s" if preco else "preço por clipe")
        print(f"\nCusto da história inteira por modo ({modelo}, {tarifa}):")
        for modo in ("hibrido", "tudo"):
            linha = []
            for vai_volta in (False, True):
                itens = planejar(roteiro, tempos, modo, None, vai_volta, provedor, modelo, max_seg, com_fala)
                segundos = sum(i["duracao"] for i in itens)
                valor = custo_estimado(provedor, modelo, [i["duracao"] for i in itens])
                linha.append(f"{'com' if vai_volta else 'sem'} --boomerang: {len(itens)} clipes, {segundos} s"
                             f" ≈ {f'US$ {valor:.2f}' if valor is not None else '?'}")
            print(f"  {modo:8} | {' | '.join(linha)}")
        return 0
    if not pendentes:
        print("Nada a gerar.")
        return 0

    if provedor == "wavespeed":
        chave = os.environ.get("WAVESPEED_API_KEY")
        if not chave:
            print("Falta WAVESPEED_API_KEY no .env (conta em wavespeed.ai, com créditos; veja o README).",
                  file=sys.stderr)
            return 1
    elif provedor == "dashscope":
        chave = os.environ.get("DASHSCOPE_API_KEY")
        if not chave:
            print("Falta DASHSCOPE_API_KEY no .env (Alibaba Model Studio, região Singapura; veja o README).",
                  file=sys.stderr)
            return 1
    else:
        chave = os.environ.get("GEMINI_API_KEY_IMAGEM") or os.environ.get("GEMINI_API_KEY", "cole_sua_chave_aqui")
        if chave == "cole_sua_chave_aqui":
            print("Falta GEMINI_API_KEY (ou GEMINI_API_KEY_IMAGEM) no .env (veja .env.example).", file=sys.stderr)
            return 1
    ffmpeg = achar_ffmpeg()
    if not ffmpeg:
        print("ffmpeg não encontrado (necessário para medir os clipes e para o vai-e-volta).", file=sys.stderr)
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

    if provedor in ("wavespeed", "dashscope"):
        import httpx

        cliente = httpx.Client(headers={"Authorization": f"Bearer {chave}"}, timeout=120, follow_redirects=True)
        if provedor == "wavespeed":
            gerar = lambda item: gerar_wavespeed(cliente, modelo, item["imagem"], item["prompt"], item["duracao"])
        else:
            gerar = lambda item: gerar_alibaba(cliente, modelo, item["imagem"], item["prompt"], negativo,
                                               item["duracao"])
    elif provedor == "veo":
        from google import genai

        cliente = genai.Client(api_key=chave)   # em variável: um Client sem referência é fechado antes da chamada
        gerar = lambda item: gerar_veo(cliente, modelo, item["imagem"], item["prompt"], negativo, item["duracao"])
    else:
        from google import genai

        cliente = genai.Client(api_key=chave, http_options={**HTTP_INTERACTIONS, "timeout": TIMEOUT_CLIPE_MS})
        gerar = lambda item: gerar_omni(cliente, modelo, item["imagem"], item["prompt"])

    relatorio = pasta / args.saida / "clipes.json"
    registros = json.loads(relatorio.read_text(encoding="utf-8")) if relatorio.exists() else {"clipes": []}
    gasto, geradas = 0.0, 0
    for item in pendentes:
        onde = f"parte {item['parte']} cena {item['cena']:02d}"
        print(f"  {onde} [{item['bloco']}, clipe {item['duracao']} s]...", flush=True)
        try:
            dados, valor, extras = gerar(item)
        except ErroVideo as e:
            if e.status_code == 200:   # recusa ou tarefa que falhou: segue para a próxima cena
                avisos.append(f"{onde}: {e.message}")
                continue
            print(f"Erro da API ({e.status_code}): {e.message}", file=sys.stderr)
            print(f"{geradas} clipes gerados antes do erro; rode de novo para continuar de onde parou.", file=sys.stderr)
            break
        except Exception as e:
            if codigo_http(e) is None:
                raise
            print(f"Erro da API ({codigo_http(e)}): {getattr(e, 'message', None) or e}", file=sys.stderr)
            print(f"{geradas} clipes gerados antes do erro; rode de novo para continuar de onde parou.", file=sys.stderr)
            break
        destino = item["destino"]
        destino.parent.mkdir(parents=True, exist_ok=True)
        bruto = destino.with_name(f"{destino.stem}_original.mp4") if item["boomerang"] else destino
        bruto.write_bytes(dados)
        real = round(duracao_midia(ffmpeg, bruto), 2)
        if item["boomerang"]:
            fazer_boomerang(ffmpeg, bruto, destino)
        gasto += valor or 0
        geradas += 1
        registros["clipes"].append({
            "parte": item["parte"], "cena": item["cena"], "bloco": item["bloco"],
            "arquivo": destino.relative_to(relatorio.parent).as_posix(), "imagem": item["imagem"].name,
            "provedor": provedor, "modelo": modelo, "data": date.today().isoformat(),
            "segundos_na_tela": round(item["tela"], 2), "duracao_pedida_s": item["duracao"], "duracao_real_s": real,
            "boomerang": item["boomerang"],
            "duracao_final_s": round(duracao_midia(ffmpeg, destino), 2) if item["boomerang"] else real,
            "custo_usd": round(valor, 4) if valor is not None else None, "prompt": item["prompt"], **extras,
        })
        print(f"    -> {destino}  ({real} s{', vai-e-volta' if item['boomerang'] else ''}"
              f"{f', US$ {valor:.2f}' if valor is not None else ''})")

    relatorio.parent.mkdir(parents=True, exist_ok=True)
    registros["avisos"] = avisos
    relatorio.write_text(json.dumps(registros, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{geradas} clipes gerados (US$ {gasto:.2f} pelo uso informado)")
    for a in avisos:
        print(f"  AVISO: {a}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
