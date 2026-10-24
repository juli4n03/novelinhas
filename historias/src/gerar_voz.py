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
from datetime import date
from pathlib import Path

from dotenv import load_dotenv

from gerar_roteiro import (
    BIBLE, HTTP_INTERACTIONS, MAX_SEGUNDOS, MAX_SEGUNDOS_HOOK, MIN_SEGUNDOS, PALAVRAS_POR_SEGUNDO, RAIZ, TENTATIVAS_API,
    codigo_http, contar_palavras, cota_diaria_esgotada, erro_transitorio, ler_itens, ultima_historia,
)

VOZ_PADRAO = "pt-BR-FranciscaNeural"
VELOCIDADE_PADRAO = "+0%"
TENTATIVAS = 3
MODELO_TTS = "gemini-3.8-flash-tts"   # free tier na chave de texto (página de preços, 2026-10-23)
PAUSA_ENTRE_FALAS = 0.15              # s de silêncio na troca de turno
ANCORA_VOZ = "keep exactly the same voice, gender and timbre this character always has"
RODADAS_CHECAGEM = 2                  # quantas vezes refazer falas com voz trocada
PALAVRAS_POR_SEGUNDO_DIALOGO = 1.5    # Gemini TTS com emoção, medido em 2026-10-23 (1,3-1,4 em falas dramáticas)
TAG_VOCAL = re.compile(r"<[^>]+>")    # <sigh>, <gasp>... vão para o TTS, não para a legenda


def duracao_mp3(audio: bytes) -> float:
    from mutagen.mp3 import MP3
    return MP3(io.BytesIO(audio)).info.length


async def sintetizar(texto: str, voz: str, velocidade: str) -> tuple[bytes, list[dict]]:
    """Um trecho de texto -> (mp3, palavras com início/fim em segundos relativos ao trecho)."""
    import aiohttp
    import edge_tts
    from edge_tts.exceptions import EdgeTTSException

    for tentativa in range(1, TENTATIVAS + 1):
        try:
            # boundary="WordBoundary": o padrão da 7.x é por frase; legenda precisa do tempo de cada palavra.
            com = edge_tts.Communicate(texto, voz, rate=velocidade, boundary="WordBoundary")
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


async def gerar_parte(parte: dict, voz: str, velocidade: str) -> tuple[bytes, dict]:
    """Sintetiza segmento por segmento e emenda os mp3 (taxa constante, então a emenda é direta)."""
    audio_parte, segmentos, t = bytearray(), [], 0.0
    for s in parte["segmentos"]:
        audio, palavras = await sintetizar(s["texto"], voz, velocidade)
        dur = duracao_mp3(audio)
        segmentos.append({
            **s,
            "inicio": round(t, 3),
            "fim": round(t + dur, 3),
            "palavras": [
                {"texto": p["texto"], "inicio": round(t + p["inicio"], 3), "fim": round(t + p["fim"], 3)}
                for p in palavras
            ],
        })
        audio_parte += audio
        t += dur
    return bytes(audio_parte), {"numero": parte["numero"], "duracao": round(t, 2), "segmentos": segmentos}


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
    ap.add_argument("--dry-run", action="store_true", help="não chama o serviço de voz; só mostra o plano")
    args = ap.parse_args()

    load_dotenv(RAIZ / ".env")
    voz = args.voz or os.environ.get("TTS_VOZ", VOZ_PADRAO)
    velocidade = args.velocidade or os.environ.get("TTS_VELOCIDADE", VELOCIDADE_PADRAO)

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
    vozes = ler_itens(BIBLE.read_text(encoding="utf-8"), "Vozes") if dialogo else {}
    print(f"História: {roteiro['titulo']}  ({pasta.name})")
    if dialogo:
        usadas = sorted({s.get("falante", "?") for p in roteiro["partes"] for s in p["segmentos"]})
        print(f"Vozes (Gemini TTS): " + ", ".join(f"{f}={vozes.get(f, vozes.get('figurante'))}" for f in usadas))
    else:
        print(f"Voz: {voz}  velocidade {velocidade}")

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

    cliente = ffmpeg = None
    if dialogo:
        from google import genai
        from montar_video import INSTALAR_FFMPEG, achar_ffmpeg

        ffmpeg = achar_ffmpeg()
        if not ffmpeg:
            print(INSTALAR_FFMPEG, file=sys.stderr)
            return 1
        cliente = genai.Client(api_key=os.environ["GEMINI_API_KEY"], http_options=HTTP_INTERACTIONS)
        elenco = "; ".join(f"{p['nome']} ({p['papel']}, voz {vozes.get(p['papel'], vozes.get('figurante'))})"
                           for p in roteiro.get("personagens", []))
    destino.mkdir(exist_ok=True)   # só depois das checagens: pasta vazia bloquearia a próxima rodada
    tempos = {"voz": "gemini-tts" if dialogo else voz, "velocidade": None if dialogo else velocidade,
              "vozes": vozes or None, "data": date.today().isoformat(), "partes": [], "avisos": []}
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
                ruins = falas_com_voz_trocada(cliente, destino / f"parte_{p['numero']}.mp3", info, elenco)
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
            audio, info = asyncio.run(gerar_parte(p, voz, velocidade))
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
