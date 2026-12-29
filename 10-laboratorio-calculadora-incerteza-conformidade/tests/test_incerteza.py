"""Testes com casos conhecidos (valores conferíveis à mão / literatura).

Objetivo: travar o comportamento metrológico do núcleo e do relatório —
conversões de fontes, combinação, Welch-Satterthwaite, regras de decisão,
risco específico, Monte Carlo e conteúdo da declaração — contra valores de
referência independentes da implementação.
Entradas: casos numéricos mínimos construídos nos próprios testes; nenhum
arquivo externo é lido.
Saídas: aprovação/falha por teste. Rodar: 'python -m pytest tests/ -q'
(ou: 'python -m unittest discover tests').
"""
import math
import os
import sys
import unittest

# Import do pacote 'src' a partir da raiz do projeto, sem instalação.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.incerteza import (Fonte, decidir, exemplo_paquimetro, fonte_tipo_a,
                           montar_orcamento, monte_carlo, risco_especifico)
from src.relatorio import relatorio_html, relatorio_markdown


class TestFontes(unittest.TestCase):
    """Conversão de cada tipo de fonte para incerteza-padrão (GUM §4)."""
    def test_retangular(self):
        """Retangular: u = a/√3 (GUM §4.3.7)."""
        # GUM §4.3.7: u = a/√3
        self.assertAlmostEqual(Fonte.retangular("x", 0.06).u,
                               0.06 / math.sqrt(3), places=12)

    def test_triangular(self):
        """Triangular: u = a/√6 (GUM §4.3.9)."""
        self.assertAlmostEqual(Fonte("x", "B", 0.06, "triangular").u,
                               0.06 / math.sqrt(6), places=12)

    def test_certificado(self):
        """Certificado: u = U/k (GUM §4.3.2)."""
        self.assertAlmostEqual(Fonte.certificado("p", U=0.04, k=2).u, 0.02)

    def test_resolucao(self):
        """Resolução d: semi-amplitude d/2 retangular (GUM §F.2.2.1)."""
        # resolução 0,01 -> a=0,005 -> u=0,005/√3
        self.assertAlmostEqual(Fonte.resolucao(0.01).u,
                               0.005 / math.sqrt(3), places=12)

    def test_tipo_a(self):
        """Tipo A: média, s amostral, u = s/√n e gl = n-1."""
        fonte, media, s = fonte_tipo_a([10, 12, 14])  # média 12, s=2
        self.assertEqual(media, 12)
        self.assertAlmostEqual(s, 2.0)
        self.assertAlmostEqual(fonte.u, 2 / math.sqrt(3))
        self.assertEqual(fonte.gl, 2)

    def test_tipo_a_exige_duas_leituras(self):
        """Uma leitura só não estima dispersão: deve levantar erro."""
        with self.assertRaises(ValueError):
            fonte_tipo_a([1.0])


class TestOrcamento(unittest.TestCase):
    """Combinação quadrática, sensibilidade e graus de liberdade efetivos."""
    def test_combinada_3_4_5(self):
        """Triângulo 3-4-5: uc=0,05, gl infinitos e k normal de 95%."""
        orc = montar_orcamento([Fonte("a", "B", 0.03),
                                Fonte("b", "B", 0.04)])
        self.assertAlmostEqual(orc.uc, 0.05, places=12)
        self.assertTrue(math.isinf(orc.gl_efetivos))
        self.assertAlmostEqual(orc.k, 1.959964, places=5)  # normal 95%
        self.assertAlmostEqual(orc.U, 1.959964 * 0.05, places=6)

    def test_sensibilidade(self):
        """Coeficiente c multiplica a contribuição: c=3 triplica uc."""
        orc = montar_orcamento([Fonte("a", "B", 0.01, c=3.0)])
        self.assertAlmostEqual(orc.uc, 0.03, places=12)

    def test_welch_satterthwaite_tipo_a_dominante(self):
        """Fonte única com gl=9: gl_ef=9 e k da t de Student."""
        # Só Tipo A com gl=9 -> gl_ef=9 e k=t97,5%(9)=2,262
        orc = montar_orcamento([Fonte("A", "A", 0.01, gl=9)])
        self.assertAlmostEqual(orc.gl_efetivos, 9.0, places=9)
        self.assertAlmostEqual(orc.k, 2.262157, places=5)

    def test_contribuicoes_somam_100(self):
        """Contribuições percentuais do exemplo somam 100% de uc²."""
        caso = exemplo_paquimetro()
        total = sum(t["contribuicao_pct"]
                    for t in caso["orcamento"].tabela())
        self.assertAlmostEqual(total, 100.0, places=6)


class TestDecisao(unittest.TestCase):
    """Vereditos das três regras da ILAC-G8 nas zonas de decisão."""
    def setUp(self):
        """Orçamento de referência dos testes de decisão (uc conhecido)."""
        # uc=0,01 (gl inf) -> U≈0,0196; MPE=0,05
        self.orc = montar_orcamento([Fonte("a", "B", 0.01)])

    def test_aprovado_claro(self):
        """Erro bem dentro da guarda: as três regras aprovam."""
        d = decidir(0.01, 0.05, self.orc)
        self.assertEqual((d.aceitacao_simples, d.binaria_banda_guarda,
                          d.nao_binaria), ("APROVADO",) * 3)

    def test_zona_condicional(self):
        """Entre MPE-U e MPE: regras divergem e surge o condicional."""
        d = decidir(0.04, 0.05, self.orc)  # MPE-U=0,0304 < 0,04 <= MPE
        self.assertEqual(d.aceitacao_simples, "APROVADO")
        self.assertEqual(d.binaria_banda_guarda, "REPROVADO")
        self.assertEqual(d.nao_binaria, "APROVADO CONDICIONAL")

    def test_reprovado_condicional_e_claro(self):
        """Entre MPE e MPE+U reprova condicional; além disso, reprova."""
        self.assertEqual(decidir(0.06, 0.05, self.orc).nao_binaria,
                         "REPROVADO CONDICIONAL")
        d = decidir(0.09, 0.05, self.orc)
        self.assertEqual((d.aceitacao_simples, d.nao_binaria),
                         ("REPROVADO", "REPROVADO"))

    def test_tur(self):
        """TUR é exatamente MPE/U do orçamento usado."""
        d = decidir(0.0, 0.05, self.orc)
        self.assertAlmostEqual(d.tur, 0.05 / self.orc.U, places=12)


class TestRisco(unittest.TestCase):
    """Risco específico do consumidor nos pontos de referência."""
    def test_no_limite_risco_50_por_cento(self):
        """No limite do MPE, risco específico é 50% (risco compartilhado)."""
        # Aceitação simples no limite: risco específico ≈ 50%
        self.assertAlmostEqual(risco_especifico(0.05, 0.01, 0.05), 0.5,
                               places=6)

    def test_no_limite_de_aceitacao_com_guarda(self):
        """Em MPE-2uc, risco cai para a cauda normal de ~2,3%."""
        # erro = MPE - 2uc -> P(fora) ≈ 2,275% (cauda normal unilateral)
        risco = risco_especifico(0.05 - 2 * 0.01, 0.01, 0.05)
        self.assertAlmostEqual(risco, 0.02275, delta=0.0005)

    def test_erro_zero_risco_minimo(self):
        """Erro medido zero com uc pequeno: risco praticamente nulo."""
        self.assertLess(risco_especifico(0.0, 0.01, 0.05), 1e-6)


class TestMonteCarloEExemplo(unittest.TestCase):
    """Validação Monte Carlo, reprodutibilidade e caso do paquímetro."""
    def test_mc_confere_com_analitico(self):
        """Monte Carlo reproduz uc e a semi-largura de 95% ≈ U."""
        caso = exemplo_paquimetro()
        mc, orc = caso["monte_carlo"], caso["orcamento"]
        # desvio do MC a menos de 2% de uc; semi-largura próxima de U
        self.assertLess(abs(mc["desvio_padrao"] / orc.uc - 1), 0.02)
        self.assertLess(abs(mc["semi_largura_95"] / orc.U - 1), 0.05)

    def test_mc_reprodutivel(self):
        """Mesma semente produz exatamente o mesmo resultado simulado."""
        fontes = [Fonte.retangular("x", 0.06), Fonte("y", "B", 0.02)]
        a, _ = monte_carlo(fontes, n_sim=20_000, semente=7)
        b, _ = monte_carlo(fontes, n_sim=20_000, semente=7)
        self.assertEqual(a, b)

    def test_exemplo_paquimetro_vereditos(self):
        """Caso de referência: vereditos, alerta de TUR e risco material."""
        caso = exemplo_paquimetro()
        d = caso["decisao"]
        self.assertAlmostEqual(caso["erro_medio"], 0.039, places=9)
        self.assertEqual(d.aceitacao_simples, "APROVADO")
        self.assertEqual(d.binaria_banda_guarda, "REPROVADO")
        self.assertEqual(d.nao_binaria, "APROVADO CONDICIONAL")
        self.assertLess(d.tur, 4)                 # alerta TUR deve existir
        self.assertTrue(any("TUR" in a for a in d.alertas))
        self.assertGreater(d.risco_consumidor, 0.05)   # risco material
        self.assertLess(d.risco_consumidor, 0.20)

    def test_relatorio_contem_regra_e_veredito(self):
        """Relatório cita norma, regra e veredito; HTML é gerado."""
        caso = exemplo_paquimetro()
        md = relatorio_markdown(caso)
        self.assertIn("ILAC-G8", md)
        self.assertIn("APROVADO CONDICIONAL", md)
        self.assertIn("ISO/IEC 17025", md)
        self.assertIn("<h1>", relatorio_html(caso))


if __name__ == "__main__":
    # Execução direta sem pytest, para conferência em ambiente mínimo.
    unittest.main()
