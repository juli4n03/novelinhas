"""
Etapa 3 da esteira: voz pt-BR, um áudio por parte + tempos por palavra.

Formato `narracao`: uma narradora (edge-tts, grátis), com o tempo real de cada palavra.
Formato `dialogo`: uma voz por personagem (Gemini TTS, free tier), com a emoção de cada fala;
o tempo das palavras é estimado dentro de cada fala (o Gemini TTS não devolve esse dado).

Uso:
    python src/gerar_voz.py                                    # roteiro mais recente em output/
    python src/gerar_voz.py --pasta output/2026-10-23-o-testamento-na-oficina
    python src/gerar_voz.py --voz pt-BR-ThalitaMultilingualNeural --velocidade +5%   # só narração
    python src/gerar_voz.py --dry-run                          # não chama o serviço de voz

Saída (dentro da pasta da história):
    voz/parte_1.mp3 ... parte_3.mp3  -> voz completa de cada parte
    voz/tempos.json                  -> início/fim de cada segmento e de cada palavra (legendas e cortes)
"""

import argparse
import asyncio
import base64
import io
import json
import os
import re
import subprocess
import sys
import time
import wave
from array import array
from datetime import date
from pathlib import Path

from dotenv import load_dotenv

from gerar_roteiro import (
    BIBLE, HTTP_INTERACTIONS, MAX_SEGUNDOS, MAX_SEGUNDOS_HOOK, MIN_SEGUNDOS, PALAVRAS_POR_SEGUNDO, RAIZ, TENTATIVAS_API,
    codigo_http, contar_palavras, cota_diaria_esgotada, erro_transitorio, ler_itens, ler_vozes, ultima_historia,
)

VOZ_PADRAO = "pt-BR-FranciscaNeural"
VELOCIDADE_PADRAO = "+0%"
TENTATIVAS = 3
MODELO_TTS = "gemini-3.8-flash-tts"   # free tier na chave de texto (página de preços, 2026-10-23)
PAUSA_ENTRE_FALAS = 0.15              # s de silêncio na troca de turno
# Narração com falas (diagnóstico de 2026-10-25): o silêncio que o TTS põe em cada trecho é cortado e as pausas são
# fixas. Antes, ~1 s de buraco entre frases somava 15 s por parte (19% do vídeo).
TAXA = 24000                           # Hz da parte inteira (edge-tts e Gemini TTS saem em 24 kHz)
MARGEM_ANTES, MARGEM_DEPOIS = 0.08, 0.12   # s mantidos antes da 1ª palavra e depois da última
PAUSA_FRASE, PAUSA_TROCA_VOZ, PAUSA_ANTES_CLIFFHANGER = 0.25, 0.35, 0.6
ESTILO_FALA = "dramatic Brazilian telenovela line, natural and expressive, not exaggerated"
DIFERENCA_MIN_F0 = 0.15                # fala a menos de 15% da altura da narradora: aviso
FRASE_AMOSTRA = "Essa casa nunca foi sua."
ANCORA_VOZ = "keep exactly the same voice, gender and timbre this character always has"
RODADAS_CHECAGEM = 2                  # quantas vezes refazer falas com voz trocada
PALAVRAS_POR_SEGUNDO_DIALOGO = 1.9    # Gemini TTS com emoção: 1,8-2,3 medido em 2026-10-26 (1,3-1,5 em 2026-10-23)
TAG_VOCAL = re.compile(r"<[^>]+>")    # <sigh>, <gasp>... vão para o TTS, não para a legenda


def duracao_mp3(audio: bytes) -> float:
    from mutagen.mp3 import MP3
    return MP3(io.BytesIO(audio)).info.length


async def sintetizar(texto: str, voz: str, velocidade: str, tom: str = "+0Hz") -> tuple[bytes, list[dict]]:
    """Um trecho de texto -> (mp3, palavras com início/fim em segundos relativos ao trecho)."""
    import aiohttp
    import edge_tts
    from edge_tts.exceptions import EdgeTTSException

    for tentativa in range(1, TENTATIVAS + 1):
        try:
            # boundary="WordBoundary": o padrão da 7.x é por frase; legenda precisa do tempo de cada palavra.
            com = edge_tts.Communicate(texto, voz, rate=velocidade, pitch=tom, boundary="WordBoundary")
            audio, palavras = bytearray(), []
            async for ev in com.stream():
                if ev["type"] == "audio":
                    audio += ev["data"]
                elif ev["type"] == "WordBoundary":
                    inicio = ev["offset"] / 1e7   # offsets vêm em unidades de 100 ns
                    palavras.append({"texto": ev["text"], "inicio": inicio, "fim": inicio + ev["duration"] / 1e7})
            return bytes(audio), palavras
        except (EdgeTTSException, aiohttp.ClientError, asyncio.TimeoutError) as e:
            if tentativa == TENTATIVAS:
                raise
            espera = 5 * tentativa
            print(f"  voz falhou ({type(e).__name__}); nova tentativa em {espera}s...")
            await asyncio.sleep(espera)


def e_fala(s: dict) -> bool:
    """Dito por um personagem (fala direta, ou hook/cliffhanger de outro papel), não pela narração."""
    return s["tipo"] == "fala" or s.get("falante", "protagonista") != "protagonista"


# ---------------------------------------------------------------- áudio em PCM (narração com falas)

def decodificar(ffmpeg: str, audio: bytes) -> array:
    """MP3/WAV -> PCM 16 bits mono na TAXA da parte."""
    r = subprocess.run([ffmpeg, "-v", "error", "-i", "pipe:0", "-f", "s16le", "-ac", "1", "-ar", str(TAXA), "pipe:1"],
                       input=audio, capture_output=True, check=True)
    return array("h", r.stdout)


def codificar_mp3(ffmpeg: str, pcm: array) -> bytes:
    r = subprocess.run([ffmpeg, "-v", "error", "-f", "s16le", "-ar", str(TAXA), "-ac", "1", "-i", "pipe:0",
                        "-c:a", "libmp3lame", "-b:a", "64k", "-f", "mp3", "pipe:1"],
                       input=pcm.tobytes(), capture_output=True, check=True)
    return r.stdout


def aparar_por_palavras(pcm: array, palavras: list[dict]) -> tuple[array, float]:
    """Corta o silêncio que o edge-tts põe em volta do trecho (~0,16 s antes, ~0,85 s depois), pelos tempos das
    palavras. Devolve o trecho e quanto foi tirado do começo (para deslocar os tempos das palavras)."""
    if not palavras:
        return pcm, 0.0
    ini = max(palavras[0]["inicio"] - MARGEM_ANTES, 0.0)
    fim = min(palavras[-1]["fim"] + MARGEM_DEPOIS, len(pcm) / TAXA)
    return pcm[int(ini * TAXA):int(fim * TAXA)], ini


def aparar_por_energia(pcm: array) -> array:
    """Gemini TTS não devolve tempo de palavra: corta o silêncio das pontas pela energia (janelas de 10 ms)."""
    janela = TAXA // 100
    energias = [max((abs(v) for v in pcm[k:k + janela]), default=0) for k in range(0, len(pcm), janela)]
    limiar = max(400, 0.06 * max(energias, default=0))
    ativas = [k for k, e in enumerate(energias) if e > limiar]
    if not ativas:
        return pcm
    ini = max(ativas[0] * janela - int(MARGEM_ANTES * TAXA), 0)
    fim = min((ativas[-1] + 1) * janela + int(MARGEM_DEPOIS * TAXA), len(pcm))
    return pcm[ini:fim]


def f0_mediana(pcm: array) -> float | None:
    """Altura da voz (F0) em Hz, por autocorrelação em janelas de 40 ms a 8 kHz; None se não achar voz."""
    passo = max(TAXA // 8000, 1)
    sinal = pcm[::passo]
    taxa, janela = TAXA // passo, (TAXA // passo) // 25
    menor, maior = taxa // 400, taxa // 70        # voz entre 70 e 400 Hz
    alturas = []
    for k in range(0, len(sinal) - janela - maior, janela):
        trecho = sinal[k:k + janela + maior]
        energia = sum(v * v for v in trecho[:janela])
        if energia < janela * 300 ** 2:
            continue
        melhor, lag_melhor = 0.0, 0
        for lag in range(menor, maior):
            r = sum(trecho[i] * trecho[i + lag] for i in range(0, janela, 2))
            if r > melhor:
                melhor, lag_melhor = r, lag
        if lag_melhor and melhor > 0.4 * energia / 2:
            alturas.append(taxa / lag_melhor)
    return sorted(alturas)[len(alturas) // 2] if alturas else None


async def gerar_parte(parte: dict, elenco: dict[str, tuple[str, str, str]], ffmpeg: str,
                      falas_gemini: dict | None = None) -> tuple[bytes, dict, list[str]]:
    """Narração com falas: cada trecho com a voz de quem fala, sem o silêncio do TTS, e pausas fixas.

    Narração: edge-tts, aparada pelos tempos das palavras. Falas: Gemini TTS (vozes distintas, cache por fala) quando
    `falas_gemini` = {"cliente", "vozes", "cache"}; senão, ou se a cota acabar, edge-tts com a voz do elenco.
    Pausas: 0,25 s entre frases, 0,35 s na troca de voz, 0,6 s antes do cliffhanger.
    """
    avisos, pcm_parte, segmentos, anterior = [], array("h"), [], None
    for k, s in enumerate(parte["segmentos"], start=1):
        falante = s.get("falante", "protagonista")
        if anterior is not None:
            pausa = (PAUSA_ANTES_CLIFFHANGER if s["tipo"] == "cliffhanger"
                     else PAUSA_TROCA_VOZ if falante != anterior.get("falante", "protagonista") else PAUSA_FRASE)
            pcm_parte.extend([0] * int(pausa * TAXA))
        t = len(pcm_parte) / TAXA
        voz_usada = None
        if e_fala(s) and falante != "protagonista" and falas_gemini:
            voz_g = falas_gemini["vozes"].get(falante) or falas_gemini["vozes"].get("figurante")
            cache = falas_gemini["cache"] / f"parte_{parte['numero']}_seg_{k:02d}_{falante}.wav"
            try:
                if not cache.exists():
                    bruto, taxa = sintetizar_gemini(falas_gemini["cliente"], s["texto"], voz_g, ESTILO_FALA)
                    cache.parent.mkdir(parents=True, exist_ok=True)
                    with wave.open(str(cache), "wb") as w:
                        w.setnchannels(1), w.setsampwidth(2), w.setframerate(taxa), w.writeframes(bruto)
                trecho = aparar_por_energia(decodificar(ffmpeg, cache.read_bytes()))
                palavras = palavras_estimadas(s["texto"], t, t + len(trecho) / TAXA)
                voz_usada = f"gemini:{voz_g}"
            except Exception as e:   # cota diária ou outro erro: a fala sai no edge-tts, com aviso
                if codigo_http(e) is None and not isinstance(e, (OSError, subprocess.CalledProcessError)):
                    raise
                avisos.append(f"Parte {parte['numero']} trecho {k} ({falante}): Gemini TTS falhou "
                              f"({codigo_http(e) or type(e).__name__}); fala no edge-tts")
                falas_gemini = None
        if voz_usada is None:
            voz, velocidade, tom = elenco.get(falante, elenco["protagonista"])
            audio, brutas = await sintetizar(s["texto"], voz, velocidade, tom)
            trecho, corte = aparar_por_palavras(decodificar(ffmpeg, audio), brutas)
            palavras = [{"texto": p["texto"], "inicio": round(t + p["inicio"] - corte, 3),
                         "fim": round(t + p["fim"] - corte, 3)} for p in brutas]
            voz_usada = f"{voz} | {velocidade} | {tom}"
        pcm_parte.extend(trecho)
        segmentos.append({**s, "falante": falante, "voz": voz_usada,
                          **({"efeito": "gravacao"} if falante == "patriarca" else {}),   # eco na montagem
                          "inicio": round(t, 3), "fim": round(len(pcm_parte) / TAXA, 3),
                          "palavras": [{**p, "inicio": round(p["inicio"], 3), "fim": round(p["fim"], 3)}
                                       for p in palavras]})
        anterior = s
    duracao = len(pcm_parte) / TAXA
    por_falante = {}
    for s in segmentos:   # palavras/s por voz: base para recalibrar PALAVRAS_POR_SEGUNDO do roteiro
        n, d = por_falante.get(s["falante"], (0, 0.0))
        por_falante[s["falante"]] = (n + contar_palavras(TAG_VOCAL.sub("", s["texto"])), d + s["fim"] - s["inicio"])
    # altura da voz: fala a menos de 15% da narradora não se distingue de olhos fechados
    f0 = {}
    for s in segmentos:
        if s["falante"] not in f0:
            f0[s["falante"]] = f0_mediana(pcm_parte[int(s["inicio"] * TAXA):int(s["fim"] * TAXA)])
    base = f0.get("protagonista")
    for falante, altura in f0.items():
        if base and altura and falante != "protagonista" and abs(altura - base) / base < DIFERENCA_MIN_F0:
            avisos.append(f"Parte {parte['numero']}: voz de '{falante}' ({altura:.0f} Hz) a menos de "
                          f"{DIFERENCA_MIN_F0:.0%} da narradora ({base:.0f} Hz)")
    info = {"numero": parte["numero"], "duracao": round(duracao, 2), "segmentos": segmentos,
            "palavras_por_segundo_por_falante": {f: round(n / d, 2) for f, (n, d) in por_falante.items() if d},
            "f0_hz": {f: round(a) for f, a in f0.items() if a}}
    return codificar_mp3(ffmpeg, pcm_parte), info, avisos


async def gerar_amostras(elenco: dict[str, tuple[str, str, str]], frase: str, pasta: Path) -> list[Path]:
    """Uma amostra por papel com a mesma frase, para ouvir se os timbres se distinguem."""
    pasta.mkdir(parents=True, exist_ok=True)
    arquivos = []
    for papel, (voz, velocidade, tom) in elenco.items():
        audio, _ = await sintetizar(frase, voz, velocidade, tom)
        arq = pasta / f"amostra_{papel}.mp3"
        arq.write_bytes(audio)
        arquivos.append(arq)
        print(f"  {papel:12} {voz:32} {velocidade:>4} {tom:>6} -> {arq.relative_to(RAIZ)} ({duracao_mp3(audio):.1f} s)")
    return arquivos


def sintetizar_gemini(cliente, texto: str, voz: str, estilo: str) -> tuple[bytes, int]:
    """Uma fala -> (PCM 16 bits mono, taxa). Gemini TTS usa a Interactions API e devolve WAV."""
    import httpx

    for tentativa in range(1, TENTATIVAS_API + 1):
        try:
            r = cliente.interactions.create(
                model=os.environ.get("TTS_GEMINI_MODELO", MODELO_TTS),
                input=[{"type": "user_input", "content": [{
                    "type": "text", "text": texto,
                    # estilo de entrega (emoção, ritmo) fica fora do texto, que é transcrição literal
                    # a âncora no fim reduz a troca de timbre entre falas do mesmo personagem
                    "annotations": [{"type": "speech_metadata",
                                     "style": f"{estilo or 'natural, conversational'}; {ANCORA_VOZ}"}],
                }]}],
                response_format={"type": "audio"},
                generation_config={"speech_config": [{"voice": voz}]},
            )
            break
        except httpx.TransportError as e:   # timeout ou conexão caída: vale tentar de novo
            if tentativa == TENTATIVAS_API:
                raise
            espera = 20 * tentativa
            print(f"    TTS sem resposta ({type(e).__name__}); nova tentativa em {espera}s...", flush=True)
            time.sleep(espera)
        except Exception as e:   # erros da Interactions API não herdam de google.genai.errors.APIError
            if codigo_http(e) is None or not erro_transitorio(e) or tentativa == TENTATIVAS_API:
                raise
            espera = 20 * tentativa
            print(f"    TTS respondeu {codigo_http(e)}; nova tentativa em {espera}s...", flush=True)
            time.sleep(espera)
    with wave.open(io.BytesIO(base64.b64decode(r.output_audio.data))) as w:
        return w.readframes(w.getnframes()), w.getframerate()


def palavras_estimadas(texto: str, inicio: float, fim: float) -> list[dict]:
    """Distribui as palavras da fala no tempo dela, proporcional ao tamanho de cada palavra."""
    palavras = TAG_VOCAL.sub("", texto).split()
    if not palavras:
        return []
    ini, dur = inicio + 0.05, max(fim - inicio - 0.15, 0.1)
    pesos = [len(p) + 2 for p in palavras]
    total, acumulado, lista = sum(pesos), 0, []
    for p, peso in zip(palavras, pesos):
        a = ini + dur * acumulado / total
        acumulado += peso
        lista.append({"texto": p.strip(".,!?;:…\"'"), "inicio": round(a, 3), "fim": round(ini + dur * acumulado / total, 3)})
    return lista


def fala_cache(destino: Path, parte: int, k: int) -> Path:
    return destino / "falas" / f"parte_{parte}_fala_{k:02d}.wav"


def gerar_parte_dialogo(cliente, ffmpeg: str, parte: dict, vozes: dict[str, str], destino: Path) -> dict:
    """Cada fala com a voz do personagem (cache em voz/falas/); junta em WAV e converte para MP3."""
    pcm, taxa, segmentos, t = bytearray(), 24000, [], 0.0
    (destino / "falas").mkdir(exist_ok=True)
    for k, s in enumerate(parte["segmentos"], start=1):
        voz = vozes.get(s.get("falante"), vozes.get("figurante", "Charon"))
        cache = fala_cache(destino, parte["numero"], k)
        if cache.exists():
            with wave.open(str(cache)) as w:
                dados, taxa = w.readframes(w.getnframes()), w.getframerate()
        else:
            dados, taxa = sintetizar_gemini(cliente, s["texto"], voz, s.get("emocao", ""))
            with wave.open(str(cache), "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(taxa)
                w.writeframes(dados)
        silencio = b"\x00\x00" * int(taxa * PAUSA_ENTRE_FALAS)
        dur = (len(dados) + len(silencio)) / 2 / taxa
        segmentos.append({**s, "voz": voz, "inicio": round(t, 3), "fim": round(t + dur, 3),
                          "palavras": palavras_estimadas(s["texto"], t, t + dur - PAUSA_ENTRE_FALAS)})
        pcm += dados + silencio
        t += dur
    wav = destino / f"parte_{parte['numero']}.wav"
    with wave.open(str(wav), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(taxa)
        w.writeframes(bytes(pcm))
    mp3 = destino / f"parte_{parte['numero']}.mp3"
    subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-i", str(wav), "-b:a", "192k", str(mp3)], check=True)
    wav.unlink()
    return {"numero": parte["numero"], "duracao": round(t, 2), "segmentos": segmentos}


def falas_com_voz_trocada(cliente, mp3: Path, info: dict, elenco: str) -> list[int]:
    """O Gemini ouve a parte e aponta onde a voz muda de pessoa/gênero/timbre; devolve as falas (1-based).

    O Gemini TTS às vezes troca o timbre de um personagem entre chamadas (medido em 2026-10-23: 4 de 51 falas).
    """
    from google.genai import errors, types

    esquema = {"type": "array", "items": {"type": "object", "properties": {
        "segundo": {"type": "number"}, "motivo": {"type": "string"}}, "required": ["segundo", "motivo"]}}
    pedido = (f"Diálogo dublado por IA. Personagens e vozes: {elenco}. Ouça tudo e liste cada momento (em segundos "
              "desde o início) em que a voz de um personagem muda de gênero, de timbre ou de pessoa em relação às "
              "outras falas dele, ou em que um personagem soa com a voz de outro. Lista vazia se não houver.")
    try:
        up = cliente.files.upload(file=io.BytesIO(mp3.read_bytes()), config={"mime_type": "audio/mpeg"})
        for tentativa in range(1, TENTATIVAS_API + 1):
            try:
                r = cliente.models.generate_content(
                    model=os.environ.get("GEMINI_MODEL", "gemini-3.8-flash"), contents=[up, pedido],
                    config=types.GenerateContentConfig(response_mime_type="application/json", response_schema=esquema))
                break
            except errors.APIError as e:
                if not erro_transitorio(e) or tentativa == TENTATIVAS_API:
                    raise
                time.sleep(20 * tentativa)
        cliente.files.delete(name=up.name)
        momentos = [m["segundo"] for m in json.loads(r.text or "[]")]
    except (errors.APIError, json.JSONDecodeError) as e:
        print(f"    AVISO: checagem de vozes não rodou ({e})")
        return []
    return sorted({k for k, s in enumerate(info["segmentos"], start=1)
                   for seg in momentos if s["inicio"] - 0.3 <= seg <= s["fim"] + 0.3})


def validar(parte: dict) -> list[str]:
    avisos = []
    if not (MIN_SEGUNDOS <= parte["duracao"] <= MAX_SEGUNDOS):
        avisos.append(f"Parte {parte['numero']}: {parte['duracao']:.1f}s (alvo {MIN_SEGUNDOS}-{MAX_SEGUNDOS}s)")
    elif parte["duracao"] < 61:   # a montagem estica a última imagem para passar de 1 minuto (TikTok)
        avisos.append(f"Parte {parte['numero']}: {parte['duracao']:.1f}s, abaixo de 61 s: o vídeo segura a última "
                      "imagem para passar de 1 minuto; escreva mais na próxima")
    hook = next((s for s in parte["segmentos"] if s["tipo"] == "hook"), None)
    if hook and hook["fim"] - hook["inicio"] > MAX_SEGUNDOS_HOOK:
        avisos.append(f"Parte {parte['numero']}: hook com {hook['fim'] - hook['inicio']:.1f}s (tolerância: {MAX_SEGUNDOS_HOOK:.1f}s; bíblia: ~3s)")
    return avisos


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pasta", type=Path, help="pasta da história em output/ (padrão: a mais recente)")
    ap.add_argument("--voz", default=None, help=f"padrão: TTS_VOZ do .env ou {VOZ_PADRAO}")
    ap.add_argument("--velocidade", default=None, help=f"ex.: +5%%, -10%% (padrão: TTS_VELOCIDADE do .env ou {VELOCIDADE_PADRAO})")
    ap.add_argument("--sobrescrever", action="store_true", help="refaz a voz mesmo se voz/ já existir")
    ap.add_argument("--partes", type=int, nargs="+", help="refaz só estas partes (mantém as outras)")
    ap.add_argument("--sem-checagem", action="store_true", help="diálogo: não pede ao Gemini para conferir troca de voz")
    ap.add_argument("--amostras", action="store_true",
                    help="gera assets/vozes/amostra_<papel>.mp3 (uma por voz do elenco) e sai; não precisa de história")
    ap.add_argument("--frase", default=FRASE_AMOSTRA, help=f"frase das amostras (padrão: \"{FRASE_AMOSTRA}\")")
    ap.add_argument("--falas-edge", action="store_true",
                    help="narração com falas: falas no edge-tts em vez do Gemini TTS (sem cota, timbres parecidos)")
    ap.add_argument("--dry-run", action="store_true", help="não chama o serviço de voz; só mostra o plano")
    args = ap.parse_args()

    load_dotenv(RAIZ / ".env")
    # Elenco de vozes (narração + falas) da bíblia; --voz/--velocidade/TTS_* trocam só a narradora.
    elenco = ler_vozes(BIBLE.read_text(encoding="utf-8"))
    if "protagonista" not in elenco:
        elenco["protagonista"] = (VOZ_PADRAO, VELOCIDADE_PADRAO, "+0Hz")
    voz = args.voz or os.environ.get("TTS_VOZ") or elenco["protagonista"][0]
    velocidade = args.velocidade or os.environ.get("TTS_VELOCIDADE") or elenco["protagonista"][1]
    elenco["protagonista"] = (voz, velocidade, elenco["protagonista"][2])
    if args.amostras:
        print(f"Amostras do elenco (frase: \"{args.frase}\"):")
        asyncio.run(gerar_amostras(elenco, args.frase, RAIZ / "assets" / "vozes"))
        return 0

    pasta = args.pasta.resolve() if args.pasta else ultima_historia()
    if pasta is None or not (pasta / "roteiro.json").exists():
        print("Nenhum roteiro.json encontrado (rode a etapa 1 ou passe --pasta).", file=sys.stderr)
        return 1
    roteiro = json.loads((pasta / "roteiro.json").read_text(encoding="utf-8"))
    if any("segmentos" not in p for p in roteiro["partes"]):
        print("roteiro.json sem 'segmentos' (formato antigo); gere o roteiro com a etapa 1 atual.", file=sys.stderr)
        return 1

    destino = pasta / "voz"
    dialogo = roteiro.get("formato") == "dialogo"
    vozes = ler_itens(BIBLE.read_text(encoding="utf-8"), "Vozes do diálogo (Gemini TTS)") if dialogo else {}
    print(f"História: {roteiro['titulo']}  ({pasta.name})")
    if dialogo:
        usadas = sorted({s.get("falante", "?") for p in roteiro["partes"] for s in p["segmentos"]})
        print(f"Vozes (Gemini TTS): " + ", ".join(f"{f}={vozes.get(f, vozes.get('figurante'))}" for f in usadas))
        # voz fixa por personagem (bíblia, "Vozes do diálogo"): papel sem voz cairia na do figurante, mudando de timbre
        sem_voz = [f for f in usadas if f not in vozes]
        if sem_voz:
            print(f"  AVISO: sem voz fixa na bíblia: {', '.join(sem_voz)} (usa a do figurante); acrescente em "
                  "\"Vozes do diálogo (Gemini TTS)\"")
    else:
        usadas = sorted({s.get("falante", "protagonista") for p in roteiro["partes"] for s in p["segmentos"]})
        print(f"Narradora: {voz}  velocidade {velocidade}")
        print("Falas (edge-tts, ou reserva do Gemini TTS): " + ", ".join(f"{f}={' '.join(elenco.get(f, elenco['protagonista']))}"
                                                for f in usadas if f != "protagonista"))

    if args.dry_run:
        for p in roteiro["partes"]:
            n = sum(contar_palavras(TAG_VOCAL.sub("", s["texto"])) for s in p["segmentos"])
            print(f"  Parte {p['numero']}: {len(p['segmentos'])} segmentos, {n} palavras, "
                  f"~{n / (PALAVRAS_POR_SEGUNDO_DIALOGO if dialogo else PALAVRAS_POR_SEGUNDO):.0f}s estimados -> {destino.name}/parte_{p['numero']}.mp3")
        return 0

    if destino.exists() and not args.sobrescrever and not args.partes:
        print(f"{pasta.name}/voz já existe; use --sobrescrever (ou --partes N) para refazer.", file=sys.stderr)
        return 1
    # --partes: refaz só essas partes e mantém as outras do tempos.json (ex.: a voz "escorregou" numa fala)
    anteriores = {}
    if args.partes and (destino / "tempos.json").exists():
        anteriores = {p["numero"]: p for p in json.loads((destino / "tempos.json").read_text(encoding="utf-8"))["partes"]}

    cliente = None
    tem_falas = any(e_fala(s) for p in roteiro["partes"] for s in p["segmentos"])
    from montar_video import INSTALAR_FFMPEG, achar_ffmpeg

    ffmpeg = achar_ffmpeg()   # narração: corte do silêncio e emenda em PCM; diálogo: emenda das falas
    if not ffmpeg:
        print(INSTALAR_FFMPEG, file=sys.stderr)
        return 1
    falas_gemini = None
    if dialogo or (tem_falas and not args.falas_edge and os.environ.get("GEMINI_API_KEY")):
        from google import genai

        cliente = genai.Client(api_key=os.environ["GEMINI_API_KEY"], http_options=HTTP_INTERACTIONS)
        if not dialogo:
            vozes_gemini = ler_itens(BIBLE.read_text(encoding="utf-8"), "Vozes do diálogo (Gemini TTS)")
            falas_gemini = {"cliente": cliente, "vozes": vozes_gemini, "cache": destino / "falas"}
            print("Falas (Gemini TTS): " + ", ".join(f"{f}={vozes_gemini.get(f, vozes_gemini.get('figurante'))}"
                                                     for f in usadas if f != "protagonista"))
        descricao_elenco = "; ".join(f"{p['nome']} ({p['papel']}, voz {vozes.get(p['papel'], vozes.get('figurante'))})"
                           for p in roteiro.get("personagens", []))
    destino.mkdir(exist_ok=True)   # só depois das checagens: pasta vazia bloquearia a próxima rodada
    tempos = {"voz": "gemini-tts" if dialogo else voz, "velocidade": None if dialogo else velocidade,
              "vozes": vozes or ({p: " | ".join(v) for p, v in elenco.items()} if tem_falas else None),
              "falas": ("gemini-tts" if falas_gemini else "edge-tts") if tem_falas and not dialogo else None,
              "data": date.today().isoformat(), "partes": [], "avisos": []}
    for p in roteiro["partes"]:
        if args.partes and p["numero"] not in args.partes and p["numero"] in anteriores:
            tempos["partes"].append(anteriores[p["numero"]])
            continue
        print(f"  Parte {p['numero']}: sintetizando {len(p['segmentos'])} segmentos...", flush=True)
        if dialogo:
            try:
                info = gerar_parte_dialogo(cliente, ffmpeg, p, vozes, destino)
            except Exception as e:
                if not cota_diaria_esgotada(e):
                    raise
                espera = re.search(r"retry in ([\dhms.]+)", str(e))
                print(f"Cota diária do Gemini TTS esgotada ({MODELO_TTS}); tente de novo "
                      f"{'em ' + espera.group(1) if espera else 'amanhã'}. As falas prontas ficam no cache "
                      "(voz/falas/): rode de novo com --sobrescrever para continuar de onde parou.", file=sys.stderr)
                return 1
            for rodada in range(RODADAS_CHECAGEM if not args.sem_checagem else 0):
                ruins = falas_com_voz_trocada(cliente, destino / f"parte_{p['numero']}.mp3", info, descricao_elenco)
                if not ruins:
                    break
                print(f"    voz trocada nas falas {ruins}; refazendo (rodada {rodada + 1})...", flush=True)
                for k in ruins:
                    fala_cache(destino, p["numero"], k).unlink(missing_ok=True)
                info = gerar_parte_dialogo(cliente, ffmpeg, p, vozes, destino)
            else:
                if not args.sem_checagem and ruins:
                    tempos["avisos"].append(f"Parte {p['numero']}: voz ainda trocada nas falas {ruins}; ouça e refaça com --partes")
        else:
            audio, info, avisos_parte = asyncio.run(gerar_parte(p, elenco, ffmpeg, falas_gemini))
            tempos["avisos"] += avisos_parte
            (destino / f"parte_{p['numero']}.mp3").write_bytes(audio)
        n = sum(contar_palavras(TAG_VOCAL.sub("", s["texto"])) for s in p["segmentos"])
        info["palavras_por_segundo"] = round(n / info["duracao"], 2)
        tempos["partes"].append(info)
        tempos["avisos"] += validar(info)
        print(f"    {info['duracao']:.1f}s, {n} palavras ({info['palavras_por_segundo']} palavras/s)")

    (destino / "tempos.json").write_text(json.dumps(tempos, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Pasta:  {pasta.name}/voz")
    for a in tempos["avisos"]:
        print(f"  AVISO: {a}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
