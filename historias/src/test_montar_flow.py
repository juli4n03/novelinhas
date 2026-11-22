"""Testes da montagem do modo flow, sem rede. Os de render geram clipes falsos com ffmpeg (lavfi: cor + tom com
silêncio no começo e no fim) e conferem corte do silêncio, ordem das tomadas, cartela e tomada faltando.

    python -m unittest discover -s src -p "test_*.py" -v
"""
import io
import json
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

import montar_flow as mf
from montar_video import achar_ffmpeg, dimensoes, duracao_midia

CFG = {"margem_inicio_s": 0.15, "margem_fim_s": 0.30, "limiar_silencio_db": -30, "silencio_min_s": 0.25,
       "dur_cartela_s": 1.5, "ruido_ponta_s": 0.35}
FFMPEG = achar_ffmpeg()


class Silencio(unittest.TestCase):
    def test_le_o_log_do_silencedetect(self):
        log = ("[silencedetect @ 0x1] silence_start: 0\n[silencedetect @ 0x1] silence_end: 1.02 | silence_duration: 1.02\n"
               "[silencedetect @ 0x1] silence_start: 3.5\n")
        self.assertEqual(mf.ler_silencios(log), [(0.0, 1.02), (3.5, None)])

    def test_corta_silencio_do_comeco_e_do_fim(self):
        self.assertEqual(mf.trecho_de_fala([(0.0, 1.0), (3.0, None)], 4.0, CFG), (0.85, 3.3, True))

    def test_sem_silencio_fica_o_clipe_inteiro(self):
        self.assertEqual(mf.trecho_de_fala([], 4.0, CFG), (0.0, 4.0, True))

    def test_pausa_no_meio_nao_corta(self):
        self.assertEqual(mf.trecho_de_fala([(0.0, 0.9), (2.0, 2.6), (3.6, 4.0)], 4.0, CFG), (0.75, 3.9, True))

    def test_estalo_no_fim_nao_segura_o_corte(self):
        # clipe real do Flow (arquivo 10 da Parte 1, -30 dB): ruído de 0,3 s no fim e um estalo entre dois silêncios
        sil = [(3.45, 3.84), (5.68, 5.94), (5.94, 6.23), (6.35, 6.88), (6.88, 7.62)]
        self.assertEqual(mf.trecho_de_fala(sil, 7.93, CFG), (0.0, 5.98, True))

    def test_clipe_todo_em_silencio(self):
        self.assertEqual(mf.trecho_de_fala([(0.0, None)], 4.0, CFG), (0.0, 4.0, False))


class Plano(unittest.TestCase):
    def tomada(self, k, cartela=""):
        return {"parte": 1, "tomada": k, "arquivo": f"clipes/p1_t{k:02d}.mp4", "cartela_antes": cartela, "cenas": [k]}

    def test_extras_com_outro_nome(self):
        extras = mf.ler_extras(["1:3=/tmp/x.mp4"])
        self.assertEqual(list(extras), [(1, 3)])
        with self.assertRaises(SystemExit):
            mf.ler_extras(["1-3=/tmp/x.mp4"])

    def test_lista_as_tomadas_que_faltam(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "clipes").mkdir()
            (d / "clipes" / "p1_t01.mp4").write_bytes(b"")
            outro = d / "baixado.mp4"
            outro.write_bytes(b"")
            itens, faltam = mf.clipes_da_parte([self.tomada(3), self.tomada(1), self.tomada(2)], d, {(1, 3): outro})
            self.assertEqual([i["tomada"] for i in itens], [1, 3])
            self.assertEqual(itens[1]["clipe"], outro)
            self.assertEqual(faltam, ["P1 T02 (clipes/p1_t02.mp4)"])

    def test_cartela_entra_antes_da_tomada_e_final_no_fim(self):
        itens = [{**self.tomada(1), "clipe": Path("a"), "ini": 0.5, "fim": 3.0},
                 {**self.tomada(2, "NAQUELA NOITE"), "clipe": Path("b"), "ini": 1.0, "fim": 4.0}]
        segs, total = mf.linha_do_tempo(itens, {1: "contexto", 2: "virada"}, CFG, minimo=0)
        self.assertEqual([s["tipo"] for s in segs], ["tomada", "cartela", "tomada", "final"])
        self.assertAlmostEqual(segs[1]["inicio"], 2.5)
        self.assertAlmostEqual(segs[2]["inicio"], 4.0)
        self.assertEqual(segs[2]["clima"], "tensao")
        self.assertAlmostEqual(total, 2.5 + 1.5 + 3.0 + 2.0)

    def test_parte_curta_estica_a_cartela_final(self):
        itens = [{**self.tomada(1), "clipe": Path("a"), "ini": 0.0, "fim": 8.0}]
        segs, total = mf.linha_do_tempo(itens, {}, CFG, minimo=61.0)
        self.assertAlmostEqual(total, 61.0)
        self.assertAlmostEqual(segs[-1]["fim"] - segs[-1]["inicio"], 53.0)


@unittest.skipUnless(FFMPEG, "ffmpeg não encontrado")
class Render(unittest.TestCase):
    """História falsa de 1 parte: T01 vermelha, cartela, T02 azul; tom de 2 s começando em 1,0 s num clipe de 4 s."""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.pasta = Path(self.dir.name) / "historia"
        clipes = self.pasta / "flow" / "clipes"
        clipes.mkdir(parents=True)
        for k, cor in [(1, "red"), (2, "blue")]:
            subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"color=c={cor}:s=720x1280:r=24:d=4",
                            "-f", "lavfi", "-i", "sine=f=440:d=2:sample_rate=44100,adelay=1000,apad=whole_dur=4",
                            "-t", "4", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(clipes / f"p1_t{k:02d}.mp4")],
                           check=True)
        cena = {"bloco": "escalada"}
        (self.pasta / "roteiro.json").write_text(json.dumps({"formato": "dialogo", "partes": [
            {"numero": 1, "cenas": [cena, {**cena, "bloco": "virada"}], "hashtags": ["teste"], "legenda_post": "Teste",
             "pergunta_engajamento": "E você?"}]}), encoding="utf-8")
        tomadas = [{"parte": 1, "tomada": 1, "arquivo": "clipes/p1_t01.mp4", "cartela_antes": "", "cenas": [1]},
                   {"parte": 1, "tomada": 2, "arquivo": "clipes/p1_t02.mp4", "cartela_antes": "NAQUELA NOITE", "cenas": [2]}]
        (self.pasta / "flow" / "tomadas.json").write_text(json.dumps({"tomadas": tomadas}), encoding="utf-8")

    def tearDown(self):
        self.dir.cleanup()

    def rodar(self, *extra):
        with redirect_stdout(io.StringIO()) as saida:
            r = mf.main(["--pasta", str(self.pasta), *extra], minimo=0)
        return r, saida.getvalue()

    def cor_em(self, video: Path, t: float) -> tuple[int, int, int]:
        px = subprocess.run([FFMPEG, "-loglevel", "error", "-ss", f"{t:.2f}", "-i", str(video), "-frames:v", "1",
                             "-vf", "crop=200:200:440:200,scale=1:1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                            capture_output=True, check=True).stdout
        return tuple(px[:3])

    def test_monta_em_ordem_com_corte_e_cartela(self):
        r, saida = self.rodar()
        self.assertEqual(r, 0, saida)
        video = self.pasta / "video" / "parte_1.mp4"
        self.assertEqual(dimensoes(FFMPEG, video), (1080, 1920))
        dur = duracao_midia(FFMPEG, video)
        # cada tomada: de 0,85 s (1ª fala 1,0 - margem 0,15) a 3,3 s (fim da fala 3,0 + 0,3) = 2,45 s
        self.assertAlmostEqual(float(dur), 2.45 + 1.5 + 2.45 + 2.0, delta=0.15)
        r1, g1, b1 = self.cor_em(video, 1.0)
        self.assertGreater(r1, 150, "T01 (vermelha) deveria abrir o vídeo")
        self.assertLess(b1, 100)
        r2, g2, b2 = self.cor_em(video, 2.45 + 1.5 + 1.0)
        self.assertGreater(b2, 150, "T02 (azul) deveria vir depois da cartela")
        self.assertLess(r2, 100)
        self.assertIn("cartela 'NAQUELA NOITE'", saida)
        self.assertTrue((self.pasta / "video" / "post_parte_1.txt").exists())

    def test_dry_run_nao_renderiza(self):
        r, saida = self.rodar("--dry-run")
        self.assertEqual(r, 0)
        self.assertIn("corte 0.85-3.30s", saida)
        self.assertFalse((self.pasta / "video").exists())

    def test_tomada_faltando_nao_monta_a_parte(self):
        (self.pasta / "flow" / "clipes" / "p1_t02.mp4").unlink()
        r, saida = self.rodar()
        self.assertEqual(r, 0)
        self.assertIn("Parte 1 não montada: faltam 1 tomada(s): P1 T02", saida)
        self.assertFalse((self.pasta / "video" / "parte_1.mp4").exists())

    def test_nao_sobrescreve_sem_pedir(self):
        self.rodar()
        r, saida = self.rodar()
        self.assertIn("já existe", saida)


if __name__ == "__main__":
    unittest.main()
