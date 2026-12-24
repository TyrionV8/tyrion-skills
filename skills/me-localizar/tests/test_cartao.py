"""O cartão sai sempre no mesmo formato e recusa o que o descaracteriza."""
import copy
import importlib.util
from pathlib import Path
import re
import unittest

spec = importlib.util.spec_from_file_location("cartao", Path(__file__).resolve().parents[1]/"scripts/cartao.py")
c = importlib.util.module_from_spec(spec)
spec.loader.exec_module(c)

EXEMPLO = {
    "assunto": "Horta automática", "estado": "Regando sozinha", "tom": "tranquilo",
    "resumo": "Sistema que rega os vasos. Você parou em 03/05, sem nada pela metade.",
    "decisao": {"pergunta": "regar à noite ou de manhã?", "motivo": "O barulho da bomba incomoda."},
    "falta": [{"item": "Falta trocar um sensor", "precisa": "Precisa da peça na mão."}],
    "historia": [{"data": "10/04", "fato": "Você quis viajar sem perder plantas.", "sessao": "Ideias para a varanda", "origem": "Codex"},
                 {"data": "18/04", "fato": "Um vaso encharcou.", "sessao": "Montar a rega", "origem": "Antigravity"},
                 {"data": "03/05", "fato": "Você aprovou.", "sessao": "Revisar a rega", "origem": "Claude"}],
    "sugestoes": [{"acao": "Atualizar as instruções", "porque": "Citam a bomba antiga.", "quem": "agente"},
                  {"acao": "Comprar o sensor", "porque": "Só falta essa peça.", "quem": "pessoa"}]}


class Cartao(unittest.TestCase):
    def com(self, **campos):
        return c.conferir({**copy.deepcopy(EXEMPLO), **campos})

    def test_exemplo_passa_nos_dois_formatos_com_a_mesma_ordem(self):
        self.assertEqual(self.com(), [])
        for saida in (c.texto(EXEMPLO), re.sub(r"<h2.*?</h2>", "", c.visual(EXEMPLO))):
            posicoes = [saida.index(x) for x in ("Horta automática", "Regando sozinha", "Você parou em 03/05",
                        "Para decidir", "Falta trocar", c.TITULO_HISTORIA, "10/04", c.TITULO_SUGESTOES,
                        "Atualizar as instruções", "Citam a bomba", "Comprar o sensor", c.CONVITE)]
            self.assertEqual(posicoes, sorted(posicoes))

    def test_recusa_texto_longo_em_um_campo_e_no_total(self):
        self.assertTrue(self.com(resumo="palavra " * 33))
        cheio = {"resumo": "a " * 32, "falta": [{"item": "a " * 14, "precisa": "a " * 14}] * 3,
                 "historia": [{**EXEMPLO["historia"][0], "fato": "a " * 20}] * 6}
        self.assertTrue(any(p.startswith("total") for p in self.com(**cheio)))

    def test_recusa_codigos_e_caminhos(self):
        for ruim in ("Enviado em 0a1b2c3 ontem.", "Está em /home/pessoa/projeto.", "Leia o leiame.md antes.", "Rode `teste` antes."):
            self.assertTrue(self.com(resumo=ruim), ruim)
        self.assertEqual(self.com(resumo="Parou em 09/11 com 366 exemplos, e/ou mais."), [])

    def test_decisao_e_pergunta_ou_nao_aparece(self):
        self.assertTrue(self.com(decisao={"pergunta": "recomendo começar pelos testes", "motivo": "É mais seguro."}))
        self.assertEqual(self.com(decisao=None), [])
        self.assertNotIn("Para decidir", c.texto({**EXEMPLO, "decisao": None}))

    def test_quantidade_de_itens_e_momentos(self):
        self.assertTrue(self.com(falta=EXEMPLO["falta"] * 4))
        self.assertTrue(self.com(historia=EXEMPLO["historia"] * 3))
        self.assertEqual(self.com(falta=[]), [])

    def test_sugestoes_sao_obrigatorias_curtas_e_dizem_quem_faz(self):
        uma = EXEMPLO["sugestoes"][0]
        self.assertTrue(self.com(sugestoes=[]))
        self.assertTrue(self.com(sugestoes=[uma] * 4))
        self.assertTrue(self.com(sugestoes=[{**uma, "quem": "alguém"}]))
        self.assertTrue(self.com(sugestoes=[{**uma, "acao": "palavra " * 13}]))
        self.assertTrue(self.com(sugestoes=[{**uma, "porque": "Está em /home/pessoa/projeto."}]))
        self.assertEqual(self.com(sugestoes=[uma]), [])
        for saida in (c.texto(EXEMPLO).lower(), c.visual(EXEMPLO).lower()):
            self.assertLess(saida.index("posso fazer agora"), saida.index("depende de você"))

    def test_cada_momento_mostra_sessao_e_origem(self):
        for saida in (c.texto(EXEMPLO), c.visual(EXEMPLO)):
            for m in EXEMPLO["historia"]:
                self.assertLess(saida.index(m["sessao"]), saida.index(m["fato"]))
                self.assertIn(m["origem"], saida)
        def momento(**campos):
            return self.com(historia=[{**EXEMPLO["historia"][0], **campos}] + EXEMPLO["historia"][1:])
        self.assertTrue(momento(sessao=""))
        self.assertTrue(momento(sessao="66666666-6666-4666-8666-66666666666a"))
        self.assertTrue(momento(origem="outro"))
        # Título vem do aplicativo: pode citar arquivo, e o longo é cortado na exibição.
        self.assertEqual(momento(sessao="Ajustar leiame.md " * 9), [])
        self.assertLessEqual(len(c.nome_sessao({"sessao": "palavra " * 30})), c.LETRAS_SESSAO)

    def test_momentos_da_mesma_conversa_saem_juntos_sem_repetir_nome_nem_data(self):
        def m(data, fato, sessao):
            return {"data": data, "fato": fato, "sessao": sessao, "origem": "Codex"}
        dados = {**EXEMPLO, "historia": [m("10/04", "Quis um.", "Primeira"), m("10/04", "Quis dois.", "Primeira"),
                                         m("11/04", "Quis três.", "Primeira"), m("11/04", "Quis quatro.", "Segunda"),
                                         m("12/04", "Quis cinco.", "Primeira")]}
        self.assertEqual(c.conferir(dados), [])
        # Voltar à primeira conversa abre outro bloco, para manter a ordem das datas.
        self.assertIn("- Codex: *Primeira*  \n  **10/04** Quis um.  \n  Quis dois.  \n  **11/04** Quis três.\n"
                      "- Codex: *Segunda*  \n  **11/04** Quis quatro.\n"
                      "- Codex: *Primeira*  \n  **12/04** Quis cinco.", c.texto(dados))
        visual = c.visual(dados)
        self.assertEqual([visual.count(x) for x in ("Primeira", "Segunda", "10/04", "11/04", "12/04")], [2, 1, 1, 2, 1])

    def test_visual_escapa_conteudo(self):
        saida = c.visual({**EXEMPLO, "resumo": "<script>x</script>"})
        self.assertNotIn("<script>", saida)
        self.assertTrue(self.com(falta=[{"item": "a", "precisa": "b", "icone": 'x" onload="y'}]))


if __name__ == "__main__":
    unittest.main()
