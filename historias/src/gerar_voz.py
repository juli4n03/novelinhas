"""
Etapa 3 da esteira: narração pt-BR com edge-tts, um áudio por parte + tempos por palavra.

Uso:
    python src/gerar_voz.py                                    # roteiro mais recente em output/
    python src/gerar_voz.py --pasta output/2026-10-23-o-testamento-na-oficina
    python src/gerar_voz.py --voz pt-BR-ThalitaMultilingualNeural --velocidade +5%
    python src/gerar_voz.py --dry-run                          # não chama o serviço de voz

Saída (dentro da pasta da história):
    voz/parte_1.mp3 ... parte_3.mp3  -> narração completa de cada parte
    voz/tempos.json                  -> início/fim de cada segmento e de cada palavra (legendas e cortes)
"""

import argparse
import asyncio
import io
import json
import os
import sys
from datetime import date
from pathlib import Path

from dotenv import load_dotenv

from gerar_roteiro import (
    MAX_SEGUNDOS, MAX_SEGUNDOS_HOOK, MIN_SEGUNDOS, PALAVRAS_POR_SEGUNDO, RAIZ, contar_palavras, ultima_historia,
)

VOZ_PADRAO = "pt-BR-FranciscaNeural"
VELOCIDADE_PADRAO = "+0%"
TENTATIVAS = 3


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
    print(f"História: {roteiro['titulo']}  ({pasta.name})")
    print(f"Voz: {voz}  velocidade {velocidade}")

    if args.dry_run:
        for p in roteiro["partes"]:
            n = sum(contar_palavras(s["texto"]) for s in p["segmentos"])
            print(f"  Parte {p['numero']}: {len(p['segmentos'])} segmentos, {n} palavras, "
                  f"~{n / PALAVRAS_POR_SEGUNDO:.0f}s estimados -> {destino.name}/parte_{p['numero']}.mp3")
        return 0

    if destino.exists() and not args.sobrescrever:
        print(f"{destino.relative_to(RAIZ)} já existe; use --sobrescrever para refazer.", file=sys.stderr)
        return 1
    destino.mkdir(exist_ok=True)

    tempos = {"voz": voz, "velocidade": velocidade, "data": date.today().isoformat(), "partes": [], "avisos": []}
    for p in roteiro["partes"]:
        print(f"  Parte {p['numero']}: sintetizando {len(p['segmentos'])} segmentos...")
        audio, info = asyncio.run(gerar_parte(p, voz, velocidade))
        (destino / f"parte_{p['numero']}.mp3").write_bytes(audio)
        n = sum(contar_palavras(s["texto"]) for s in p["segmentos"])
        info["palavras_por_segundo"] = round(n / info["duracao"], 2)
        tempos["partes"].append(info)
        tempos["avisos"] += validar(info)
        print(f"    {info['duracao']:.1f}s, {n} palavras ({info['palavras_por_segundo']} palavras/s)")

    (destino / "tempos.json").write_text(json.dumps(tempos, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Pasta:  {destino.relative_to(RAIZ)}")
    for a in tempos["avisos"]:
        print(f"  AVISO: {a}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
