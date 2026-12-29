"""Testes do núcleo de triagem (unittest; roda sem pytest).

Objetivo
--------
Fixar o comportamento das regras de decisão (perda esperada, ação pelo
menor custo, trava de bloqueio, ordenação da fila) e das métricas de fila
com exemplos pequenos de resultado conhecido, para qualquer refatoração
futura ser detectada antes de afetar a operação.

Entradas
--------
Filas e conjuntos sintéticos construídos nos próprios testes; nenhum
arquivo externo é lido, o que mantém a suíte rápida e determinística.

Saídas
--------
Relatório do 'unittest' com aprovação ou a asserção que falhou.

Uso:
    'python -m unittest discover -s tests -v'
"""

from __future__ import annotations

import pathlib
import sys
import unittest

import numpy as np
import pandas as pd

# Import do núcleo por caminho relativo, sem exigir instalação do projeto.
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "src"))
from triagem import (  # noqa: E402
    RegressaoLogistica,
    alertas_para_capturar,
    auc_roc,
    comparar_estrategias,
    custos_esperados,
    limiar_para_recall,
    perda_esperada,
    priorizar,
    resumo_capacidade,
    sugerir_acao,
)


def fila_exemplo() -> pd.DataFrame:
    """Fila pequena e conhecida: 2 fraudes entre 5 alertas.

    Os valores foram escolhidos para a ordem por perda esperada diferir da
    ordem cronológica e da ordem por probabilidade, exercitando a regra.
    """
    return pd.DataFrame(
        {
            "tempo": [10, 20, 30, 40, 50],
            "valor": [100.0, 1000.0, 50.0, 500.0, 20.0],
            "p_fraude": [0.90, 0.10, 0.80, 0.60, 0.01],
            "fraude": [1, 0, 1, 0, 0],
        }
    )


class TestPerdaEAcao(unittest.TestCase):
    """Regra econômica: perda esperada, custos e ação sugerida."""
    def test_perda_esperada(self):
        """Perda esperada é probabilidade x valor x multiplicador."""
        self.assertAlmostEqual(perda_esperada(0.5, 200.0), 100.0)
        self.assertAlmostEqual(perda_esperada(0.5, 200.0, multiplicador=3.0), 300.0)

    def test_bloquear_quando_quase_certo(self):
        """Probabilidade perto de 1 e valor alto: bloquear é o menor custo."""
        acao, _ = sugerir_acao(p_fraude=0.99, valor=1000.0)
        self.assertEqual(acao, "bloquear")

    def test_liberar_quando_risco_e_valor_baixos(self):
        """Risco e valor baixos: revisar custaria mais que a perda esperada."""
        acao, _ = sugerir_acao(p_fraude=0.001, valor=10.0)
        self.assertEqual(acao, "liberar")

    def test_revisar_na_zona_de_incerteza_com_valor_alto(self):
        """Incerteza máxima com valor alto: o tempo do analista se paga."""
        # p=0,5 e valor alto: liberar custa 500, bloquear custa 30, revisar 15.
        acao, custos = sugerir_acao(p_fraude=0.5, valor=1000.0)
        self.assertEqual(acao, "revisar")
        self.assertEqual(min(custos, key=custos.get), "revisar")

    def test_trava_bloqueio_valor_alto(self):
        """Acima do teto, a trava impede bloqueio automático e manda revisar."""
        # Mesmo com P(fraude) altíssima, valor acima do teto vai para humano.
        acao, _ = sugerir_acao(p_fraude=0.99, valor=25000.0)
        self.assertEqual(acao, "revisar")

    def test_custos_coerentes(self):
        """Os três custos esperados batem com as fórmulas declaradas."""
        custos = custos_esperados(0.2, 100.0, custo_revisao=15, custo_friccao=60)
        self.assertAlmostEqual(custos["liberar"], 20.0)
        self.assertAlmostEqual(custos["bloquear"], 48.0)
        self.assertAlmostEqual(custos["revisar"], 15.0)


class TestPriorizacao(unittest.TestCase):
    """Ordenação da fila e justificativa auditável por alerta."""
    def test_ordena_por_perda_esperada(self):
        """A fila sai ordenada por perda esperada, com posição sequencial."""
        fila = priorizar(fila_exemplo())
        # Perdas: 90, 100, 40, 300, 0,2 -> ordem: 300, 100, 90, 40, 0,2
        self.assertEqual(fila["valor"].tolist(), [500.0, 1000.0, 100.0, 50.0, 20.0])
        self.assertEqual(fila["posicao_fila"].tolist(), [1, 2, 3, 4, 5])

    def test_justificativa_presente_e_auditavel(self):
        """Toda justificativa traz probabilidade, perda e critério da ação."""
        fila = priorizar(fila_exemplo())
        for texto in fila["justificativa"]:
            self.assertIn("P(fraude)=", texto)
            self.assertIn("perda esperada=", texto)
            self.assertIn("menor custo", texto)


class TestMetricasDeFila(unittest.TestCase):
    """Métricas de captura usadas para comparar estratégias de fila."""
    def test_alertas_para_capturar(self):
        """Posição em que a captura acumulada atinge a meta, em valor e casos."""
        fila = priorizar(fila_exemplo())
        # Valor fraudado total = 150. Na ordem priorizada: 0, 0, 100 (67%), 150.
        self.assertEqual(alertas_para_capturar(fila, 0.5, "valor"), 3)
        self.assertEqual(alertas_para_capturar(fila, 0.9, "valor"), 4)
        self.assertEqual(alertas_para_capturar(fila, 0.5, "casos"), 3)

    def test_resumo_capacidade(self):
        """Resumo do topo revisável: fraudes, falsos positivos e cobertura."""
        fila = priorizar(fila_exemplo())
        resumo = resumo_capacidade(fila, 3)
        self.assertEqual(resumo["fraudes_capturadas"], 1)
        self.assertEqual(resumo["falsos_positivos_revisados"], 2)
        self.assertAlmostEqual(resumo["pct_valor_fraude"], 100.0 / 150.0)

    def test_comparar_estrategias_inclui_aleatoria(self):
        """A comparação inclui a referência aleatória de valor esperado exato."""
        comparacao = comparar_estrategias(fila_exemplo(), capacidades=(2,))
        self.assertIn("aleatória (esperado)", comparacao["estrategias"])
        aleatoria = comparacao["estrategias"]["aleatória (esperado)"]
        # Para capturar 80% de 5 alertas ao acaso: revisar 4 (esperado exato).
        self.assertEqual(aleatoria["alertas_para_capturar_valor"]["80%"], 4)


class TestModelo(unittest.TestCase):
    """Regressão logística própria e limiar de geração de alertas."""
    def test_logistica_separa_classes(self):
        """Com sinal real nos dados, o modelo ordena bem e pesa o sinal."""
        rng = np.random.default_rng(7)
        n = 2000
        X = pd.DataFrame({"sinal": rng.normal(size=n), "ruido": rng.normal(size=n)})
        y = (X["sinal"] + rng.normal(scale=0.5, size=n) > 1.5).astype(int).to_numpy()
        modelo = RegressaoLogistica().fit(X, y)
        p = modelo.predict_proba(X)
        self.assertGreater(auc_roc(y, p), 0.9)
        # O coeficiente do sinal deve dominar o do ruído.
        coef = dict(zip(modelo.nomes_, modelo.coef_))
        self.assertGreater(abs(coef["sinal"]), abs(coef["ruido"]))

    def test_contribuicoes_somam_log_odds(self):
        """Intercepto + contribuições reproduz a probabilidade prevista.

        É a garantia de que a justificativa por sinais é a decomposição
        exata do score, não uma explicação aproximada.
        """
        rng = np.random.default_rng(3)
        X = pd.DataFrame({"a": rng.normal(size=500), "b": rng.normal(size=500)})
        y = (X["a"] > 0).astype(int).to_numpy()
        modelo = RegressaoLogistica().fit(X, y)
        linha = X.iloc[0]
        log_odds = modelo.intercepto_ + modelo.contribuicoes(linha).sum()
        p_manual = 1 / (1 + np.exp(-log_odds))
        self.assertAlmostEqual(p_manual, modelo.predict_proba(X.iloc[[0]])[0], places=10)

    def test_limiar_para_recall(self):
        """O limiar captura exatamente a fração alvo das fraudes do treino."""
        y = np.array([1, 1, 1, 1, 0, 0])
        p = np.array([0.9, 0.8, 0.4, 0.1, 0.7, 0.2])
        limiar = limiar_para_recall(y, p, 0.75)
        self.assertAlmostEqual(limiar, 0.4)  # captura 3 das 4 fraudes


if __name__ == "__main__":
    unittest.main()
