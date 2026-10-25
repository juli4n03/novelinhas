"""Teste do baixador de referências sem rede: o download é simulado com um vídeo sintético do ffmpeg.

    python -m unittest referencias.test_baixar -v      (dentro de historias/)
"""
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from referencias import baixar

FFMPEG = baixar.achar_ffmpeg()
DURACAO = 5


class BaixadorFalso:
    """Faz o papel do yt-dlp: devolve metadados fixos e "baixa" um vídeo de 5 s com som gerado pelo ffmpeg."""

    def __init__(self, falhar_em: set[str] = frozenset()):
        self.falhar_em = falhar_em
        self.downloads = 0

    def info(self, link: str) -> dict:
        if link in self.falhar_em:
            raise RuntimeError("vídeo indisponível (simulado)")
        video_id = link.rsplit("/", 1)[-1]
        return {"id": video_id, "extractor_key": "TikTok", "webpage_url": link, "uploader": "Autora Teste",
                "uploader_id": "autora.teste", "description": "A sogra levou tudo #novelinha #drama",
                "tags": ["novelinha"], "duration": DURACAO, "view_count": 1000, "like_count": 120,
                "comment_count": 15, "upload_date": "20261020"}

    def baixar(self, link: str, pasta: Path) -> Path:
        self.downloads += 1
        video = pasta / "video.mp4"
        subprocess.run([FFMPEG, "-y", "-loglevel", "error",
                        "-f", "lavfi", "-i", f"testsrc=size=180x320:rate=30:duration={DURACAO}",
                        "-f", "lavfi", "-i", f"sine=frequency=440:duration={DURACAO}",
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(video)],
                       check=True)
        return video


@unittest.skipUnless(FFMPEG, "ffmpeg não encontrado")
class TestBaixar(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.acervo = Path(self._tmp.name) / "acervo"

    def tearDown(self):
        self._tmp.cleanup()

    def test_cria_estrutura_e_metadados(self):
        r = baixar.baixar_lote(["https://www.tiktok.com/@autora.teste/video/7001"], self.acervo,
                               BaixadorFalso(), FFMPEG)
        self.assertEqual(len(r["baixados"]), 1)
        pasta = r["baixados"][0]
        self.assertEqual(pasta.name, "20261020_autora.teste_7001")
        for nome in ("video.mp4", "metadados.json", "audio.mp3"):
            self.assertTrue((pasta / nome).is_file(), nome)
        # 4 quadros/s nos 3 primeiros segundos; 1 quadro/s no vídeo de 5 s
        self.assertEqual(len(list((pasta / "frames_gancho").glob("*.jpg"))), 12)
        self.assertEqual(len(list((pasta / "frames_geral").glob("*.jpg"))), DURACAO)
        meta = json.loads((pasta / "metadados.json").read_text(encoding="utf-8"))
        for campo in ("link", "autor", "legenda", "hashtags", "duracao_s", "visualizacoes", "curtidas",
                      "comentarios", "data_publicacao"):
            self.assertIn(campo, meta)
        self.assertEqual(meta["hashtags"], ["novelinha", "drama"])
        self.assertEqual(meta["data_publicacao"], "2026-10-20")
        self.assertEqual(meta["curtidas"], 120)

    def test_nao_baixa_de_novo_o_mesmo_id(self):
        falso = BaixadorFalso()
        link = "https://www.tiktok.com/@autora.teste/video/7002"
        baixar.baixar_lote([link], self.acervo, falso, FFMPEG)
        r = baixar.baixar_lote([link], self.acervo, falso, FFMPEG)
        self.assertEqual((len(r["baixados"]), len(r["pulados"])), (0, 1))
        self.assertEqual(falso.downloads, 1)

    def test_falha_nao_interrompe_o_lote(self):
        ruim = "https://www.tiktok.com/@x/video/9999"
        links = [ruim, "https://www.tiktok.com/@autora.teste/video/7003"]
        r = baixar.baixar_lote(links, self.acervo, BaixadorFalso(falhar_em={ruim}), FFMPEG)
        self.assertEqual((len(r["baixados"]), len(r["pulados"]), len(r["falhas"])), (1, 0, 1))
        self.assertIn(ruim, (self.acervo / "erros.log").read_text(encoding="utf-8"))
        self.assertEqual(list(self.acervo.glob(".parcial_*")), [])

    def test_autor_usa_o_arroba_e_nao_o_id_numerico(self):
        info = {"id": "7698", "uploader_id": "7563374727126926392", "uploader": "novelinhafrute",
                "upload_date": "20261018"}
        self.assertEqual(baixar.nome_pasta(info), "20261018_novelinhafrute_7698")

    def test_le_links_de_arquivo(self):
        arq = Path(self._tmp.name) / "links.txt"
        arq.write_text("# referências\nhttps://a/1\n\n  https://b/2  \n", encoding="utf-8")
        self.assertEqual(baixar.ler_links(str(arq)), ["https://a/1", "https://b/2"])
        self.assertEqual(baixar.ler_links("https://c/3"), ["https://c/3"])


if __name__ == "__main__":
    unittest.main()
