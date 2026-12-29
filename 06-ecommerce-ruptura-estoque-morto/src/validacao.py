#!/usr/bin/env python3
"""
Validação em dados reais (holdout temporal na própria loja-modelo).

Objetivo
--------
Testar, contra o comportamento real posterior da loja, as duas premissas
que sustentam o motor de regras de 'src/ferramenta.py':

1) A estimativa de demanda_dia prevê a venda dos próximos 90 dias?
   Estimamos em 02/06/2018 (só com dados até ali) e comparamos com o que
   a loja realmente vendeu de 03/06 a 31/08/2018. Comparamos também com
   a média simples de 180 dias (o "chute" de planilha).
2) SKU marcado como parado/morto volta a vender sozinho?
   Marcamos em 02/06/2018 quem estava há 90+/180+ dias sem venda e vemos
   quantos venderam algo nos 90 dias seguintes. Se quase nenhum volta,
   esperar é a decisão errada: promover/liquidar cedo libera o caixa.

Entradas
--------
Vendas reais da loja-modelo carregadas por 'carregar_vendas', de
'dados/gerar_entrada.py', a partir dos CSVs brutos da Olist. O corte de
02/06/2018 separa estimação (antes) de conferência (depois): nenhum dado
posterior ao corte entra nas estimativas, condição para o holdout ser
uma validação honesta e não um ajuste disfarçado.

Saídas
------
'dados/validacao.json' com erro médio absoluto (MAE) e viés por SKU das
duas estimativas de demanda e a taxa de retorno de venda dos SKUs
marcados como parados/mortos; o mesmo conteúdo é impresso no terminal.

Uso: 'python src/validacao.py'
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

RAIZ = Path(__file__).resolve().parent.parent
# Reuso da carga de 'dados/gerar_entrada.py': a validação precisa enxergar
# exatamente as mesmas vendas reais que geraram a entrada do motor.
sys.path.insert(0, str(RAIZ / "dados"))
from gerar_entrada import BRUTOS_PADRAO, carregar_vendas  # noqa: E402
CORTE = pd.Timestamp("2018-06-02")  # 90 dias antes da fotografia de 31/08/2018


def main() -> None:
    """Executa o holdout temporal e grava 'dados/validacao.json'.

    Para cada SKU existente no corte, estima a demanda diária pelos dois
    métodos concorrentes (ponderação por recência e média simples de 180
    dias), projeta 90 dias e confronta com a venda real do período
    seguinte. Em paralelo, marca os SKUs parados/mortos no corte e mede
    quantos voltaram a vender — a evidência por trás das ações PROMOVER
    e LIQUIDAR.
    """
    vendas = carregar_vendas(BRUTOS_PADRAO)
    antes = vendas[vendas["order_purchase_timestamp"] <= CORTE]
    depois = vendas[vendas["order_purchase_timestamp"] > CORTE]

    linhas = []
    for sku, g in antes.groupby("sku"):
        datas = g["order_purchase_timestamp"]
        v30 = (datas > CORTE - pd.Timedelta(days=30)).sum()
        v90 = (datas > CORTE - pd.Timedelta(days=90)).sum()
        v180 = (datas > CORTE - pd.Timedelta(days=180)).sum()
        linhas.append({
            "sku": sku,
            # Alternativa rejeitada mantida no cálculo: é a comparação que
            # justifica a média simples adotada pelo motor. Apagá-la
            # esconderia a evidência da decisão.
            "demanda_ponderada": 0.5 * v30 / 30 + 0.3 * v90 / 90 + 0.2 * v180 / 180,  # alternativa rejeitada
            "demanda_media_180": v180 / 180,
            "dias_sem_venda_no_corte": (CORTE - datas.max()).days,
            "vendas_reais_90d_seguintes": int((depois["sku"] == sku).sum()),
        })
    d = pd.DataFrame(linhas)
    d["previsto_ponderado"] = d["demanda_ponderada"] * 90
    d["previsto_media"] = d["demanda_media_180"] * 90

    # MAE e viés só entre SKUs com previsão positiva: incluir quem já
    # estava morto no corte premiaria o método que prevê zero para todos
    # e esconderia o erro onde a decisão de reposição realmente acontece.
    ativos = d[d["previsto_ponderado"] > 0]
    def mae(col):
        """Erro médio absoluto por SKU da coluna de previsão indicada."""
        return float((ativos[col] - ativos["vendas_reais_90d_seguintes"]).abs().mean())
    def vies(col):
        """Viés médio por SKU: positivo indica previsão sistematicamente alta."""
        return float((ativos[col] - ativos["vendas_reais_90d_seguintes"]).mean())

    resultado = {
        "corte": str(CORTE.date()),
        "skus_no_corte": int(len(d)),
        "previsao_90d": {
            "unidades_reais": int(d["vendas_reais_90d_seguintes"].sum()),
            "unidades_previstas_recencia_rejeitada": round(float(d["previsto_ponderado"].sum()), 1),
            "unidades_previstas_media_180": round(float(d["previsto_media"].sum()), 1),
            "mae_por_sku_recencia_rejeitada": round(mae("previsto_ponderado"), 3),
            "mae_por_sku_media_180": round(mae("previsto_media"), 3),
            "vies_por_sku_recencia_rejeitada": round(vies("previsto_ponderado"), 3),
            "vies_por_sku_media_180": round(vies("previsto_media"), 3),
        },
        "flag_parado_morto": {},
    }
    # Os dois limiares do motor (parado aos 90 dias, morto aos 180) são
    # validados separadamente: se o retorno de venda já é raro aos 90
    # dias, promover cedo se justifica antes de o SKU virar morto.
    for limiar in (90, 180):
        marcados = d[d["dias_sem_venda_no_corte"] >= limiar]
        voltaram = int((marcados["vendas_reais_90d_seguintes"] > 0).sum())
        resultado["flag_parado_morto"][f"sem_venda_{limiar}d"] = {
            "skus_marcados": int(len(marcados)),
            "voltaram_a_vender_90d": voltaram,
            "pct_que_nao_voltou": round(100 * (1 - voltaram / max(len(marcados), 1)), 1),
        }

    (RAIZ / "dados" / "validacao.json").write_text(
        json.dumps(resultado, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(resultado, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
