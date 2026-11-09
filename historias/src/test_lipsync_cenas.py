"""Testes sem rede do modo lipsync: a WaveSpeed é simulada e nada é gasto.

    python -m unittest discover -s src -p "test_*.py" -v      (dentro de historias/)
"""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import animar_cenas
import lipsync_cenas

CFG = {"lipsync": {"modelo": "wavespeed-ai/infinitetalk", "resolucao": "480p", "seed": 42, "prompt": "p",
                   "tentativas": 2, "espera_max_min": 0, "consulta_s": 0, "preco_por_s": 0.03, "minimo_s": 3}}


class Resposta:
    content = b"mp4"

    def raise_for_status(self):
        pass


class Retentativa(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        (self.tmp / "c.jpg").write_bytes(b"img")
        (self.tmp / "a.wav").write_bytes(b"wav")
        self.item = {"parte": 1, "grupo": 1, "cena": 1, "falante": "sogra", "tipo": "em_cena", "inicio": 0.0,
                     "fim": 4.0, "duracao": 4.0, "custo": 0.12, "imagem": self.tmp / "c.jpg",
                     "audio": self.tmp / "a.wav", "destino": self.tmp / "lipsync" / "x.mp4"}

    def rodar(self, estados):
        """`estados`: o que cada consulta de resultado devolve, em ordem. Devolve (registro, tarefas criadas)."""
        criadas, fila = [], list(estados)

        def api(cli, metodo, caminho, **kw):
            if caminho == "/media/upload/binary":
                return {"download_url": "http://x"}
            if metodo == "POST":
                criadas.append(f"t{len(criadas) + 1}")
                return {"id": criadas[-1]}
            return fila.pop(0)

        with mock.patch.object(animar_cenas, "chamar_wavespeed", api), \
                mock.patch("httpx.get", return_value=Resposta()), mock.patch("builtins.print"):
            return lipsync_cenas.gerar_clipe(self.item, CFG, "chave"), criadas

    def test_tempo_limite_nao_cria_segunda_tarefa(self):
        # 1ª tentativa estoura o tempo com a tarefa ainda rodando; a 2ª tem de retomar a mesma, não pagar outra
        reg, criadas = self.rodar([{"status": "processing"}, {"status": "completed", "outputs": ["http://v"]}])
        self.assertEqual(criadas, ["t1"])
        self.assertEqual((reg["status"], reg["predicao"], reg["tentativas"]), ("ok", "t1", 2))
        self.assertNotIn("erro", reg)
        self.assertTrue(self.item["destino"].exists())

    def test_tarefa_que_falhou_gera_outra(self):
        reg, criadas = self.rodar([{"status": "failed", "error": "x"}, {"status": "completed", "outputs": ["http://v"]}])
        self.assertEqual(criadas, ["t1", "t2"])
        self.assertEqual((reg["status"], reg["predicao"]), ("ok", "t2"))

    def test_duas_vezes_sem_terminar_registra_a_tarefa(self):
        reg, criadas = self.rodar([{"status": "processing"}, {"status": "processing"}])
        self.assertEqual(criadas, ["t1"])
        self.assertEqual((reg["status"], reg["predicao"]), ("falhou", "t1"))


@unittest.skipUnless(shutil.which("ffmpeg"), "precisa do ffmpeg")
class TrechoDeAudio(unittest.TestCase):
    def setUp(self):
        self.pasta = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.pasta)
        (self.pasta / "voz").mkdir()
        self.voz(440)

    def voz(self, freq, dur=6):
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"sine=f={freq}:d={dur}",
                        str(self.pasta / "voz" / "parte_1.mp3")], check=True)

    def cortar(self, inicio, duracao):
        return lipsync_cenas.cortar_audio("ffmpeg", self.pasta, 1, {"inicio": inicio, "duracao": duracao}, 1)

    def test_mesma_voz_mesmo_arquivo_e_mesmos_bytes(self):
        a = self.cortar(1.0, 2.0)
        antes = a.read_bytes()
        self.assertEqual(self.cortar(1.0, 2.0), a)
        a.unlink()   # recortar a mesma voz dá os mesmos bytes: a chave do cache do clipe não muda
        self.assertEqual(self.cortar(1.0, 2.0).read_bytes(), antes)

    def test_tempos_novos_recortam_e_apagam_o_trecho_velho(self):
        a = self.cortar(1.0, 2.0)
        b = self.cortar(1.5, 2.0)
        self.assertNotEqual(a, b)
        self.assertNotEqual(b.read_bytes(), b"")
        self.assertFalse(a.exists())
        self.assertEqual(len(list((self.pasta / "voz" / "lipsync").glob("*.wav"))), 1)

    def test_voz_refeita_com_os_mesmos_tempos_recorta(self):
        a = self.cortar(1.0, 2.0)
        antes = a.read_bytes()
        self.voz(880, dur=7)
        b = self.cortar(1.0, 2.0)
        self.assertNotEqual(a, b)
        self.assertNotEqual(b.read_bytes(), antes)


if __name__ == "__main__":
    unittest.main()
