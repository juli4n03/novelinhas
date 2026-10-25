"""
Baixa vídeos de referência (TikTok e qualquer site que o yt-dlp suporte) para ESTUDO: ganchos, ritmo, estrutura.
Os vídeos nunca são repostados. Ferramenta separada da esteira de produção (não importa nada de src/).

Uso (dentro de historias/):
    python -m referencias.baixar https://www.tiktok.com/@autor/video/123
    python -m referencias.baixar links.txt          # um link por linha; linhas vazias e com # são ignoradas

Para cada vídeo, referencias/acervo/<data>_<autor>_<id>/ com:
    video.mp4          melhor qualidade disponível em mp4
    metadados.json     link, autor, legenda, hashtags, duração, visualizações, curtidas, comentários, data
    frames_gancho/     4 quadros por segundo dos 3 primeiros segundos
    frames_geral/      1 quadro por segundo do vídeo inteiro
    audio.mp3          áudio extraído (para transcrição futura)

Vídeo já no acervo (mesmo id) é pulado. Link com erro vai para acervo/erros.log e o lote segue.
Grátis: yt-dlp + ffmpeg locais, sem API.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import traceback
from datetime import datetime, timezone
from pathlib import Path
from typing import Protocol

ACERVO = Path(__file__).resolve().parent / "acervo"
SEGUNDOS_GANCHO, FPS_GANCHO, FPS_GERAL = 3, 4, 1
# melhor vídeo mp4 + áudio m4a (junta sem recodificar); se o site não tiver separado, o melhor mp4 pronto
FORMATO = "bv*[ext=mp4]+ba[ext=m4a]/b[ext=mp4]/bv*+ba/b"


class Baixador(Protocol):
    """O que o processamento precisa de quem baixa: metadados sem baixar e o download em si (trocado no teste)."""

    def info(self, link: str) -> dict: ...

    def baixar(self, link: str, pasta: Path) -> Path: ...


class YtDlp:
    def __init__(self, ffmpeg: str | None = None):
        import yt_dlp   # import tardio: o teste roda sem yt-dlp instalado

        self._yt_dlp = yt_dlp
        self.ffmpeg = ffmpeg

    def _opcoes(self, **extra) -> dict:
        opcoes = {"quiet": True, "no_warnings": True, "noprogress": True, "noplaylist": True}
        if self.ffmpeg:
            opcoes["ffmpeg_location"] = str(Path(self.ffmpeg).parent)
        return {**opcoes, **extra}

    def info(self, link: str) -> dict:
        with self._yt_dlp.YoutubeDL(self._opcoes()) as ydl:
            return ydl.sanitize_info(ydl.extract_info(link, download=False))

    def baixar(self, link: str, pasta: Path) -> Path:
        opcoes = self._opcoes(format=FORMATO, merge_output_format="mp4", outtmpl=str(pasta / "video.%(ext)s"))
        with self._yt_dlp.YoutubeDL(opcoes) as ydl:
            ydl.download([link])
        video = pasta / "video.mp4"
        if not video.exists():
            outros = sorted(pasta.glob("video.*"))
            raise RuntimeError(f"download não gerou video.mp4 (veio {', '.join(p.name for p in outros) or 'nada'})")
        return video


# ---------------------------------------------------------------- entrada e nomes

def ler_links(entrada: str) -> list[str]:
    """Um link, ou um arquivo .txt com um link por linha (ignora linhas vazias e comentários com #)."""
    caminho = Path(entrada)
    if caminho.suffix.lower() == ".txt" and caminho.exists():
        linhas = (l.strip() for l in caminho.read_text(encoding="utf-8").splitlines())
        return [l for l in linhas if l and not l.startswith("#")]
    return [entrada.strip()]


def limpar(texto: str, maximo: int = 40) -> str:
    """Pedaço seguro para nome de pasta: letras, números, ponto, hífen e sublinhado."""
    return re.sub(r"[^\w.-]+", "-", texto, flags=re.ASCII).strip("-._")[:maximo] or "desconhecido"


def data_publicacao(info: dict) -> str | None:
    """AAAA-MM-DD pela upload_date (yt-dlp) ou pelo timestamp."""
    if info.get("upload_date"):
        d = info["upload_date"]
        return f"{d[:4]}-{d[4:6]}-{d[6:8]}"
    if info.get("timestamp"):
        return datetime.fromtimestamp(info["timestamp"], tz=timezone.utc).date().isoformat()
    return None


def nome_pasta(info: dict) -> str:
    data = (data_publicacao(info) or "sem-data").replace("-", "")
    # o @ do perfil: no TikTok o uploader_id é numérico e o @ vem em uploader; no YouTube é o contrário
    nomes = [str(n) for n in (info.get("uploader_id"), info.get("uploader"), info.get("channel")) if n]
    autor = next((n for n in nomes if not n.isdigit()), nomes[0] if nomes else "desconhecido")
    return f"{data}_{limpar(str(autor))}_{limpar(str(info['id']), 60)}"


def pasta_existente(acervo: Path, video_id: str) -> Path | None:
    """Pasta já completa desse id (o nome termina em _<id> e tem vídeo e metadados)."""
    sufixo = f"_{limpar(str(video_id), 60)}"
    for pasta in acervo.glob(f"*{sufixo}"):
        if pasta.is_dir() and pasta.name.endswith(sufixo) and (pasta / "video.mp4").exists() \
                and (pasta / "metadados.json").exists():
            return pasta
    return None


def metadados(info: dict, link: str) -> dict:
    legenda = info.get("description") or info.get("title") or ""
    hashtags = list(dict.fromkeys([t.lstrip("#") for t in info.get("tags") or []]
                                  + re.findall(r"#(\w+)", legenda)))
    return {
        "id": info.get("id"),
        "plataforma": info.get("extractor_key") or info.get("extractor"),
        "link": info.get("webpage_url") or link,
        "autor": info.get("uploader") or info.get("channel"),
        "autor_id": info.get("uploader_id") or info.get("channel_id"),
        "legenda": legenda,
        "hashtags": hashtags,
        "duracao_s": info.get("duration"),
        "visualizacoes": info.get("view_count"),
        "curtidas": info.get("like_count"),
        "comentarios": info.get("comment_count"),
        "compartilhamentos": info.get("repost_count"),
        "data_publicacao": data_publicacao(info),
        "musica": info.get("track") or info.get("artist"),
        "baixado_em": datetime.now().isoformat(timespec="seconds"),
    }


# ---------------------------------------------------------------- ffmpeg

def achar_ffmpeg() -> str | None:
    candidatos = [os.environ.get("FFMPEG"), shutil.which("ffmpeg"), str(Path.home() / ".local" / "bin" / "ffmpeg")]
    return next((c for c in candidatos if c and os.path.isfile(c)), None)


def rodar(cmd: list[str]) -> None:
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise RuntimeError(f"ffmpeg falhou ({r.returncode}): {r.stderr[-800:]}")


def extrair(ffmpeg: str, video: Path, pasta: Path, tem_audio: bool = True) -> None:
    """Quadros do gancho (4/s nos 3 primeiros segundos), quadros gerais (1/s) e o áudio em mp3."""
    base = [ffmpeg, "-y", "-loglevel", "error", "-i", str(video)]
    (pasta / "frames_gancho").mkdir(exist_ok=True)
    (pasta / "frames_geral").mkdir(exist_ok=True)
    rodar(base + ["-t", str(SEGUNDOS_GANCHO), "-vf", f"fps={FPS_GANCHO}", "-q:v", "3",
                  str(pasta / "frames_gancho" / "%03d.jpg")])
    rodar(base + ["-vf", f"fps={FPS_GERAL}", "-q:v", "3", str(pasta / "frames_geral" / "%04d.jpg")])
    if tem_audio:
        rodar(base + ["-vn", "-c:a", "libmp3lame", "-q:a", "4", str(pasta / "audio.mp3")])


def tem_audio(ffmpeg: str, video: Path) -> bool:
    ffprobe = Path(ffmpeg).with_name("ffprobe.exe" if ffmpeg.endswith(".exe") else "ffprobe")
    if not ffprobe.exists():
        return True   # sem ffprobe, tenta extrair; se não houver áudio o erro aparece no log
    r = subprocess.run([str(ffprobe), "-v", "error", "-select_streams", "a", "-show_entries", "stream=index",
                        "-of", "csv=p=0", str(video)], capture_output=True, text=True)
    return bool(r.stdout.strip())


# ---------------------------------------------------------------- processamento

def processar(link: str, acervo: Path, baixador: Baixador, ffmpeg: str) -> tuple[str, Path]:
    """Baixa e prepara um vídeo. Devolve ("baixado" | "pulado", pasta). Exceção = falha (quem chama registra).

    Trabalha numa pasta temporária .parcial_<id> e só renomeia no fim: um download que caiu no meio nunca
    passa por vídeo já existente na próxima rodada.
    """
    info = baixador.info(link)
    if not info.get("id"):
        raise RuntimeError("o site não devolveu id do vídeo")
    if existente := pasta_existente(acervo, info["id"]):
        return "pulado", existente
    destino = acervo / nome_pasta(info)
    parcial = acervo / f".parcial_{limpar(str(info['id']), 60)}"
    shutil.rmtree(parcial, ignore_errors=True)
    parcial.mkdir(parents=True)
    try:
        video = baixador.baixar(link, parcial)
        extrair(ffmpeg, video, parcial, tem_audio(ffmpeg, video))
        (parcial / "metadados.json").write_text(json.dumps(metadados(info, link), ensure_ascii=False, indent=2),
                                                encoding="utf-8")
        if destino.exists():   # pasta incompleta de uma rodada antiga (sem vídeo ou sem metadados)
            shutil.rmtree(destino)
        parcial.rename(destino)
    except BaseException:
        shutil.rmtree(parcial, ignore_errors=True)
        raise
    return "baixado", destino


def baixar_lote(links: list[str], acervo: Path, baixador: Baixador, ffmpeg: str) -> dict[str, list]:
    """Processa todos os links; erro num link vai para acervo/erros.log e o lote continua."""
    acervo.mkdir(parents=True, exist_ok=True)
    resultado = {"baixados": [], "pulados": [], "falhas": []}
    for k, link in enumerate(links, start=1):
        print(f"[{k}/{len(links)}] {link}", flush=True)
        try:
            status, pasta = processar(link, acervo, baixador, ffmpeg)
        except Exception as e:   # noqa: BLE001 - qualquer erro de um link não pode parar o lote
            msg = f"{type(e).__name__}: {e}".strip().splitlines()[0][:300]
            print(f"    FALHOU: {msg}")
            with (acervo / "erros.log").open("a", encoding="utf-8") as log:
                log.write(f"{datetime.now().isoformat(timespec='seconds')}\t{link}\t{msg}\n"
                          f"{traceback.format_exc()}\n")
            resultado["falhas"].append((link, msg))
            continue
        if status == "pulado":
            print(f"    já no acervo: {pasta.name}")
            resultado["pulados"].append(pasta)
        else:
            print(f"    ok: {pasta.name}")
            resultado["baixados"].append(pasta)
    return resultado


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Baixa vídeos de referência para estudo (yt-dlp + ffmpeg).")
    ap.add_argument("entrada", help="um link, ou um arquivo .txt com um link por linha")
    ap.add_argument("--acervo", type=Path, default=ACERVO, help=f"pasta do acervo (padrão: {ACERVO})")
    args = ap.parse_args(argv)

    ffmpeg = achar_ffmpeg()
    if not ffmpeg:
        print("ffmpeg não encontrado (brew install ffmpeg, ou defina FFMPEG).", file=sys.stderr)
        return 1
    try:
        baixador = YtDlp(ffmpeg)
    except ImportError:
        print("yt-dlp não instalado: pip install -r requirements.txt", file=sys.stderr)
        return 1
    links = ler_links(args.entrada)
    if not links:
        print(f"Nenhum link em {args.entrada}.", file=sys.stderr)
        return 1
    r = baixar_lote(links, args.acervo, baixador, ffmpeg)
    print(f"\nResumo: {len(r['baixados'])} baixados, {len(r['pulados'])} pulados (já no acervo), "
          f"{len(r['falhas'])} falharam.")
    if r["falhas"]:
        print(f"Erros em {args.acervo / 'erros.log'}:")
        for link, msg in r["falhas"]:
            print(f"  - {link}: {msg}")
    return 1 if r["falhas"] else 0


if __name__ == "__main__":
    sys.exit(main())
