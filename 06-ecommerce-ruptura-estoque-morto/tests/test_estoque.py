"""Testes automatizados das regras de ruptura e estoque morto.

Objetivo
--------
Travar o comportamento do motor de 'src/ferramenta.py' nos pontos que
sustentam a decisão do lojista: aritmética de cobertura e ponto de
reposição, monotonicidade do risco de ruptura e da falta esperada,
classificação e impacto do estoque morto, proteção contra repor cauda
longa sem giro e rejeição de nível de serviço fora da tabela suportada.

Entradas
--------
SKUs sintéticos montados pela função 'sku' deste arquivo — um SKU-base
saudável de curva A com variações pontuais por teste, para cada asserção
isolar uma regra. Nenhum arquivo de dados é lido: os testes valem para
qualquer fotografia, não só para a loja-modelo.

Saídas
------
Nenhum arquivo: cada teste passa silenciosamente ou levanta
'AssertionError'. Execução com 'python -m pytest tests/ -q'.
"""
import sys
from pathlib import Path

import pandas as pd
import pytest

# Importação do motor sem instalar pacote, a partir da localização do
# arquivo de teste, como no painel e no CLI.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from ferramenta import Parametros, analisar, falta_esperada, risco_ruptura  # noqa: E402


def sku(**kw):
    """Monta um SKU sintético saudável, com sobrescritas por teste.

    O SKU-base vende 60 unidades em 180 dias com estoque de 10 e lead
    time de 20 dias: sozinho no catálogo, é curva A e fica abaixo do
    ponto de reposição. Cada teste altera só os campos da regra que
    quer exercitar, mantendo o restante constante.

    Parâmetros: campos da tabela de entrada a sobrescrever.
    Retorno: dict no formato de uma linha de 'dados/entrada_skus.csv'.
    """
    base = dict(sku="x", categoria="moveis_decoracao", vendas_30d=10, vendas_90d=30,
                vendas_180d=60, dias_sem_venda=2, preco_medio=100.0,
                sigma_demanda_dia=0.5, estoque_atual=10, estoque_em_transito=0,
                custo_unitario=60.0, lead_time_dias=20)
    base.update(kw)
    return base


def test_ponto_reposicao_e_cobertura():
    """Demanda, cobertura e ponto de reposição conferem com a fórmula.

    Ponto de reposição = demanda·lead + z_A·sigma·sqrt(lead), com
    z_A = 1,645 para o nível de serviço padrão de 95%. É a asserção que
    protege a aritmética central do motor contra regressão silenciosa.
    """
    d = analisar(pd.DataFrame([sku()])).iloc[0]
    assert d["demanda_dia"] == pytest.approx(60 / 180)
    assert d["cobertura_dias"] == pytest.approx(10 / (60 / 180))
    # ponto = demanda*lead + z_A*sigma*sqrt(lead); SKU único é curva A
    assert d["ponto_reposicao"] == pytest.approx(60 / 180 * 20 + 1.645 * 0.5 * 20 ** 0.5, rel=1e-3)


def test_risco_cresce_quando_estoque_cai():
    """Risco de ruptura é monotonicamente decrescente no estoque.

    Propriedade estrutural da probabilidade: mais estoque disponível
    nunca pode aumentar o risco. Sem demanda, o risco é zero por
    definição — SKU morto não rompe, ele liquida.
    """
    assert risco_ruptura(0, 0.3, 0.5, 20) > risco_ruptura(10, 0.3, 0.5, 20) > risco_ruptura(50, 0.3, 0.5, 20)
    assert risco_ruptura(0, 0.0, 0.5, 20) == 0.0


def test_falta_esperada_positiva_e_decrescente():
    """Falta esperada é positiva e cai quando o estoque sobe.

    Garante que o impacto em R$ de REPOR_JA precifica a urgência na
    direção certa: quanto menor o estoque, maior a margem esperada
    perdida durante o lead time.
    """
    assert falta_esperada(0, 0.3, 0.5, 20) > falta_esperada(10, 0.3, 0.5, 20) > 0


def test_morto_liquida_com_impacto():
    """SKU sem venda há 300 dias com estoque é morto e vai para LIQUIDAR.

    Impacto é a receita de liquidação (estoque · preço · 0,60, já com o
    desconto padrão de 40%) e o capital imobilizado é a custo — os dois
    números que a decisão de liquidar precisa mostrar lado a lado.
    """
    d = analisar(pd.DataFrame([sku(vendas_30d=0, vendas_90d=0, vendas_180d=0,
                                    dias_sem_venda=300, estoque_atual=5)])).iloc[0]
    assert d["classe_estoque"] == "morto" and d["acao"] == "LIQUIDAR"
    assert d["impacto_estimado_rs"] == pytest.approx(5 * 100 * 0.60)
    assert d["capital_imobilizado"] == pytest.approx(5 * 60)


def test_sem_demanda_recente_nao_repos():
    """Cauda longa sem giro recente não dispara REPOR_JA, mesmo zerada.

    Repor SKU que vendeu 1 unidade em 90 dias é como o estoque morto
    nasce; a regra exige demanda recente comprovada (vendas_90d >= 2 e
    curva A/B) antes de sugerir compra.
    """
    # Cauda longa: estoque zero mas sem giro recente -> não é REPOR_JA.
    d = analisar(pd.DataFrame([sku(vendas_30d=0, vendas_90d=1, vendas_180d=3,
                                    estoque_atual=0, dias_sem_venda=40)])).iloc[0]
    assert d["acao"] != "REPOR_JA"


def test_nivel_servico_invalido():
    """Nível de serviço fora da tabela de z levanta 'ValueError'.

    Falhar alto em vez de interpolar: um z silenciosamente diferente do
    declarado mudaria estoque de segurança e ponto de reposição de todo
    o catálogo sem deixar rastro.
    """
    with pytest.raises(ValueError):
        analisar(pd.DataFrame([sku()]), Parametros(nivel_servico=0.93))
