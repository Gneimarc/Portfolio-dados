"""Testes das regras (rodar: python -m pytest tests/ -q)."""
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from ferramenta import Parametros, analisar, falta_esperada, risco_ruptura  # noqa: E402


def sku(**kw):
    base = dict(sku="x", categoria="moveis_decoracao", vendas_30d=10, vendas_90d=30,
                vendas_180d=60, dias_sem_venda=2, preco_medio=100.0,
                sigma_demanda_dia=0.5, estoque_atual=10, estoque_em_transito=0,
                custo_unitario=60.0, lead_time_dias=20)
    base.update(kw)
    return base


def test_ponto_reposicao_e_cobertura():
    d = analisar(pd.DataFrame([sku()])).iloc[0]
    assert d["demanda_dia"] == pytest.approx(60 / 180)
    assert d["cobertura_dias"] == pytest.approx(10 / (60 / 180))
    # ponto = demanda*lead + z_A*sigma*sqrt(lead); SKU único é curva A
    assert d["ponto_reposicao"] == pytest.approx(60 / 180 * 20 + 1.645 * 0.5 * 20 ** 0.5, rel=1e-3)


def test_risco_cresce_quando_estoque_cai():
    assert risco_ruptura(0, 0.3, 0.5, 20) > risco_ruptura(10, 0.3, 0.5, 20) > risco_ruptura(50, 0.3, 0.5, 20)
    assert risco_ruptura(0, 0.0, 0.5, 20) == 0.0


def test_falta_esperada_positiva_e_decrescente():
    assert falta_esperada(0, 0.3, 0.5, 20) > falta_esperada(10, 0.3, 0.5, 20) > 0


def test_morto_liquida_com_impacto():
    d = analisar(pd.DataFrame([sku(vendas_30d=0, vendas_90d=0, vendas_180d=0,
                                    dias_sem_venda=300, estoque_atual=5)])).iloc[0]
    assert d["classe_estoque"] == "morto" and d["acao"] == "LIQUIDAR"
    assert d["impacto_estimado_rs"] == pytest.approx(5 * 100 * 0.60)
    assert d["capital_imobilizado"] == pytest.approx(5 * 60)


def test_sem_demanda_recente_nao_repos():
    # Cauda longa: estoque zero mas sem giro recente -> não é REPOR_JA.
    d = analisar(pd.DataFrame([sku(vendas_30d=0, vendas_90d=1, vendas_180d=3,
                                    estoque_atual=0, dias_sem_venda=40)])).iloc[0]
    assert d["acao"] != "REPOR_JA"


def test_nivel_servico_invalido():
    with pytest.raises(ValueError):
        analisar(pd.DataFrame([sku()]), Parametros(nivel_servico=0.93))
