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
    BIBLE, MAX_SEGUNDOS, MAX_SEGUNDOS_HOOK, MIN_SEGUNDOS, PALAVRAS_POR_SEGUNDO, RAIZ, TENTATIVAS_API,
    contar_palavras, erro_transitorio, ler_itens, ultima_historia,
)

VOZ_PADRAO = "pt-BR-FranciscaNeural"
VELOCIDADE_PADRAO = "+0%"
TENTATIVAS = 3
MODELO_TTS = "gemini-3.8-flash-tts"   # free tier na chave de texto (página de preços, 2026-10-23)
PAUSA_ENTRE_FALAS = 0.15              # s de silêncio na troca de turno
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
    from google.genai import errors

    for tentativa in range(1, TENTATIVAS_API + 1):
        try:
            r = cliente.interactions.create(
                model=os.environ.get("TTS_GEMINI_MODELO", MODELO_TTS),
                input=[{"type": "user_input", "content": [{
                    "type": "text", "text": texto,
                    # estilo de entrega (emoção, ritmo) fica fora do texto, que é transcrição literal
                    "annotations": [{"type": "speech_metadata", "style": estilo or "natural, conversational"}],
                }]}],
                response_format={"type": "audio"},
                generation_config={"speech_config": [{"voice": voz}]},
            )
            break
        except errors.APIError as e:
            if not erro_transitorio(e) or tentativa == TENTATIVAS_API:
                raise
            espera = 20 * tentativa
            print(f"    TTS respondeu {e.code}; nova tentativa em {espera}s...", flush=True)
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


def gerar_parte_dialogo(cliente, ffmpeg: str, parte: dict, vozes: dict[str, str], destino: Path) -> dict:
    """Cada fala com a voz do personagem; junta em WAV e converte para MP3."""
    pcm, taxa, segmentos, t = bytearray(), 24000, [], 0.0
    for s in parte["segmentos"]:
        voz = vozes.get(s.get("falante"), vozes.get("figurante", "Charon"))
        dados, taxa = sintetizar_gemini(cliente, s["texto"], voz, s.get("emocao", ""))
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

    if destino.exists() and not args.sobrescrever:
        print(f"{pasta.name}/voz já existe; use --sobrescrever para refazer.", file=sys.stderr)
        return 1
    destino.mkdir(exist_ok=True)

    cliente = ffmpeg = None
    if dialogo:
        from google import genai
        from montar_video import achar_ffmpeg

        ffmpeg = achar_ffmpeg()
        if not ffmpeg:
            print("ffmpeg não encontrado (winget install Gyan.FFmpeg).", file=sys.stderr)
            return 1
        cliente = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    tempos = {"voz": "gemini-tts" if dialogo else voz, "velocidade": None if dialogo else velocidade,
              "vozes": vozes or None, "data": date.today().isoformat(), "partes": [], "avisos": []}
    for p in roteiro["partes"]:
        print(f"  Parte {p['numero']}: sintetizando {len(p['segmentos'])} segmentos...", flush=True)
        if dialogo:
            info = gerar_parte_dialogo(cliente, ffmpeg, p, vozes, destino)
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
