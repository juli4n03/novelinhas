"""Testes sem rede do plano do Flow (agrupamento das falas em tomadas e prompt).

    python -m unittest discover -s src -p "test_*.py" -v      (dentro de historias/)
"""
import unittest

import plano_flow as pf
from config import PADRAO
from gerar_roteiro import BIBLE

CFG = PADRAO["flow"]


def fala(falante, texto, tipo="em_cena", reage="", cartela=""):
    return {"cena": 0, "falante": falante, "texto": texto, "emocao": "calm", "tipo": tipo, "reage": reage,
            "cartela": cartela, "cenario": "kitchen"}


CURTA = "Sai daqui agora."           # 3 palavras
MEDIA = "Você nunca me ouviu nessa casa."   # 6 palavras


APARTE_LONGO = ("Essa chave abre a mina que dá água pra minha sogra. O poço secou. A mina é minha, ninguém sabe. "
                "Hoje ela vende o sítio. Quero ver como me tratam.")   # 30 palavras: não cabe em 8 s


class Dividir(unittest.TestCase):
    def test_fala_longa_vira_pedacos_entre_frases(self):
        pedacos = pf.dividir_longas([fala("protagonista", APARTE_LONGO, tipo="aparte", cartela="NA CERCA")], CFG)
        self.assertEqual([p["texto"] for p in pedacos], [
            "Essa chave abre a mina que dá água pra minha sogra. O poço secou.",
            "A mina é minha, ninguém sabe. Hoje ela vende o sítio.",
            "Quero ver como me tratam."])
        self.assertEqual([p["pedaco"] for p in pedacos], ["1/3", "2/3", "3/3"])
        self.assertEqual([p["cartela"] for p in pedacos], ["NA CERCA", "", ""])
        self.assertTrue(all(pf.duracao([p], CFG) for p in pedacos))

    def test_pedacos_viram_tomadas_separadas(self):
        g = pf.agrupar(pf.dividir_longas([fala("protagonista", APARTE_LONGO, tipo="aparte")], CFG), CFG)
        self.assertEqual([pf.duracao(t, CFG) for t in g], [8, 8, 4])

    def test_fala_que_cabe_nao_muda(self):
        f = fala("sogra", MEDIA)
        self.assertEqual(pf.dividir_longas([f], CFG), [f])

    def test_frase_unica_longa_fica_inteira(self):
        longa = " ".join(["palavra"] * 25) + "."
        self.assertEqual(len(pf.dividir_longas([fala("sogra", longa)], CFG)), 1)


class Agrupar(unittest.TestCase):
    def test_duas_falas_curtas_viram_uma_tomada(self):
        g = pf.agrupar([fala("sogra", MEDIA), fala("protagonista", MEDIA)], CFG)
        self.assertEqual([len(t) for t in g], [2])
        self.assertEqual(pf.duracao(g[0], CFG), 8)

    def test_fala_curta_cabe_em_4s(self):
        self.assertEqual(pf.duracao([fala("sogra", CURTA)], CFG), 4)

    def test_longas_demais_para_8s_ficam_separadas(self):
        longa = " ".join(["palavra"] * 12)
        self.assertEqual([len(t) for t in pf.agrupar([fala("sogra", longa), fala("protagonista", longa)], CFG)], [1, 1])

    def test_cartela_abre_tomada_nova(self):
        g = pf.agrupar([fala("sogra", CURTA), fala("protagonista", CURTA, cartela="NAQUELA NOITE")], CFG)
        self.assertEqual([len(t) for t in g], [1, 1])

    def test_aparte_fica_sozinho(self):
        g = pf.agrupar([fala("protagonista", CURTA, tipo="aparte"), fala("sogra", CURTA), fala("protagonista", CURTA)],
                       CFG)
        self.assertEqual([len(t) for t in g], [1, 2])

    def test_no_maximo_dois_personagens(self):
        g = pf.agrupar([fala("sogra", CURTA), fala("cunhada", CURTA, tipo="contraplano", reage="protagonista")], CFG)
        self.assertEqual([len(t) for t in g], [1, 1])
        self.assertEqual(pf.no_quadro(g[1][0]), ["cunhada", "protagonista"])

    def test_limite_de_falas_por_tomada(self):
        g = pf.agrupar([fala("sogra", "Não."), fala("protagonista", "Sim."), fala("sogra", "Não.")], CFG)
        self.assertEqual([len(t) for t in g], [2, 1])


class Prompt(unittest.TestCase):
    def setUp(self):
        self.flow = pf.ler_flow_bible(BIBLE.read_text(encoding="utf-8"))

    def test_bible_tem_as_secoes(self):
        self.assertTrue(all(self.flow.values()))
        for papel in ("protagonista", "sogra"):
            self.assertIn(papel, self.flow["quem"])
            self.assertIn(papel, self.flow["voz"])

    def test_prompt_com_duas_falas_em_ordem(self):
        p = pf.escrever_prompt([fala("sogra", "Lava esse prato."), fala("protagonista", "Pode deixar.")], 8, self.flow)
        self.assertIn("8 seconds", p)
        self.assertLess(p.index("First, the red chili pepper"), p.index("Then, the light-green chayote"))
        self.assertIn("“Lava esse prato.”", p)
        self.assertIn("both characters fully in frame", p)

    def test_contraplano_mostra_quem_reage(self):
        p = pf.escrever_prompt([fala("sogra", CURTA, tipo="contraplano", reage="protagonista")], 4, self.flow)
        self.assertIn("favors the light-green chayote woman", p)

    def test_marcas_do_tts_saem_da_fala(self):
        self.assertEqual(pf.limpar_fala("E alguém te pediu? <laugh>"), "E alguém te pediu?")

    def test_cenario_sem_ficha_e_sem_estilo(self):
        fichas = {"sogra": "red pepper lady, glasses"}
        self.assertEqual(pf.cenario_da_cena("red pepper lady, glasses, angry, kitchen, 3D style", fichas, "3D style"),
                         "angry, kitchen")
        self.assertEqual(pf.cenario_da_cena("", fichas, ""), pf.CENARIO_PADRAO)


if __name__ == "__main__":
    unittest.main()
