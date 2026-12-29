"""Testes do núcleo de alerta (unittest, sem dependência extra).

Objetivo
--------
Fixar o comportamento do escore de risco (semáforo, monotonicidade na
deriva e na dispersão, independência da inspeção final), da contabilidade
de custo e do desempenho mínimo do modelo de sensores na base real.

Entradas
--------
Lotes sintéticos construídos nos testes e os arquivos gerados
'dados/linha_simulada.csv' e 'dados/secom.csv.gz'.

Saídas
--------
Relatório do 'unittest' com aprovação ou a asserção que falhou.

Uso:  'python3 -m unittest discover -s tests -v'
"""
import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from alerta import (avaliar_alertas, custo_evitado, custo_lote_nao_conforme,
                    pontuar_lotes, treinar_secom)

RAIZ = Path(__file__).resolve().parents[1]


def lote(media, desvio=0.014, temp=62.0, vib=1.8, desgaste=0.0, n=1):
    """Monta lote(s) sintético(s) só com medições em processo.

    Os padrões são o processo no alvo e sensores em repouso; cada teste
    desloca apenas a variável cujo efeito quer isolar.
    """
    return pd.DataFrame([{
        "lote": i + 1, "turno": "A", "ciclo_ferramenta": 1,
        "media_amostra_mm": media, "desvio_amostra_mm": desvio,
        "temperatura_c": temp, "vibracao_mm_s": vib,
        "desgaste_ferramenta_pct": desgaste,
    } for i in range(n)])


class TestEscore(unittest.TestCase):
    """Escore de risco e semáforo a partir das medições em processo."""
    def test_processo_no_alvo_e_verde(self):
        """Processo centrado no alvo, sem deriva: verde e escore baixo."""
        p = pontuar_lotes(lote(25.000))
        self.assertEqual(p.iloc[0]["semaforo"], "verde")
        self.assertLess(p.iloc[0]["escore_risco"], 30)

    def test_media_perto_do_limite_e_vermelho(self):
        """Média perto do limite com sensores degradados: vermelho e segregar."""
        p = pontuar_lotes(lote(25.040, temp=74, vib=3.8, desgaste=95))
        self.assertEqual(p.iloc[0]["semaforo"], "vermelho")
        self.assertIn("Segregar", p.iloc[0]["acao_recomendada"])

    def test_escore_cresce_com_a_deriva(self):
        """O escore é monotônico no afastamento da média em relação ao alvo."""
        escores = [pontuar_lotes(lote(m)).iloc[0]["escore_risco"]
                   for m in (25.000, 25.010, 25.020, 25.030)]
        self.assertEqual(escores, sorted(escores))

    def test_dispersao_inflada_aumenta_risco(self):
        """Mesma média, dispersão maior: margem menor e risco maior."""
        normal = pontuar_lotes(lote(25.015, desvio=0.014)).iloc[0]["escore_risco"]
        inflado = pontuar_lotes(lote(25.015, desvio=0.028)).iloc[0]["escore_risco"]
        self.assertGreater(inflado, normal)

    def test_nao_usa_inspecao_final(self):
        """Pontuar sem coluna de inspeção final funciona: alerta é precoce."""
        # pontuar sem nenhuma coluna de inspeção final tem que funcionar:
        # é a definição de alerta precoce
        p = pontuar_lotes(lote(25.020))
        self.assertIn("escore_risco", p.columns)


class TestCusto(unittest.TestCase):
    """Custo da não conformidade tardia e custo evitado pelo alerta."""
    def test_custo_nc_cresce_com_defeituosas(self):
        """Mais peças defeituosas, maior o custo de descobrir só no fim."""
        self.assertLess(custo_lote_nao_conforme(0.02),
                        custo_lote_nao_conforme(0.10))

    def test_custo_evitado_na_serie_simulada(self):
        """Na série simulada, o alerta precede a NC e o custo evitado é positivo.

        Também fixa recall total e antecedência mediana mínima: regressão
        nessas métricas quebra o teste antes de virar número publicado.
        """
        df = pd.read_csv(RAIZ / "dados/linha_simulada.csv")
        p = pontuar_lotes(df)
        av, cu = avaliar_alertas(p), custo_evitado(p)
        self.assertEqual(av["recall"], 1.0)          # nenhum lote NC sem alerta
        self.assertGreaterEqual(av["antecedencia_mediana_lotes"], 2)
        self.assertGreater(cu["custo_evitado_rs"], 0)
        self.assertLess(cu["custo_com_alerta_rs"], cu["custo_sem_alerta_rs"])


class TestSecom(unittest.TestCase):
    """Modelo de sensores avaliado no futuro da base real SECOM."""
    def test_modelo_real_supera_aleatorio_no_futuro(self):
        """No teste cronológico, AUC e precisão superam a referência aleatória.

        As contagens da base são fixadas para uma troca acidental do arquivo
        de dados ser detectada, e as probabilidades ficam em [0, 1].
        """
        df = pd.read_csv(RAIZ / "dados/secom.csv.gz", parse_dates=["timestamp"])
        modelo, met = treinar_secom(df)
        self.assertEqual(met["n_total"], 1567)
        self.assertEqual(met["falhas_total"], 104)
        self.assertGreater(met["auc_teste"], 0.55)   # melhor que moeda (0,50)
        self.assertGreater(met["lift_precisao"], 1.5)
        prob = modelo.probabilidade(df.head(20))
        self.assertTrue(np.all((prob >= 0) & (prob <= 1)))


if __name__ == "__main__":
    unittest.main()
