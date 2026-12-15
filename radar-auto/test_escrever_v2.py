"""Regressões locais dos critérios por editoria do Radar; nenhuma chamada externa."""
import unittest
from unittest.mock import patch
import escrever_v2 as e

class TestEditorialRules(unittest.TestCase):
    def test_regional(self):
        self.assertIn("Pelotas", e.editorial_rules(e.TITLES[5]))
        self.assertNotIn("sertanejo", e.editorial_rules(e.TITLES[5]))
    def test_agenda(self):
        self.assertIn("serviço", e.editorial_rules(e.TITLES[10]))
        self.assertIn("município", e.editorial_rules(e.TITLES[10]))
    def test_cultura_e_esporte(self):
        self.assertIn("sertanejo", e.editorial_rules(e.TITLES[8]))
        self.assertIn("pré e pós-jogo", e.editorial_rules(e.TITLES[9]))
    def test_generica(self):
        self.assertEqual(e.editorial_rules(e.TITLES[0]), "")
    def test_revisao_mantem_fatos_e_criterios(self):
        source={"veiculo":"Exemplo","publicado":"2026-12-15","titulo":"Teste","texto":"Dados completos da fonte."}
        with patch.object(e,"ask",return_value='{"veredito":"APROVADO","motivo":""}') as model:
            self.assertTrue(e.review("Texto.",source,e.TITLES[5])[0])
            prompt=model.call_args.args[1]
            self.assertIn("Compare cada afirmação",prompt)
            self.assertIn("Dados completos da fonte.",prompt)
            self.assertIn("Pelotas",prompt)
            self.assertNotIn("sertanejo",prompt)
        with patch.object(e,"ask",return_value='{"veredito":"REPROVADO","motivo":"erro"}'):
            self.assertFalse(e.review("Texto.",source,e.TITLES[5])[0])

if __name__=="__main__":
    unittest.main()
