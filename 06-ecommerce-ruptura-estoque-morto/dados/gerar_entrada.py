#!/usr/bin/env python3
"""
Gera a tabela de entrada por SKU da loja-modelo.

O QUE É REAL (Olist Brazilian E-Commerce Public Dataset, reaproveitado do
Projeto 01): vendas por SKU nas janelas de 30/90/180 dias, data da última
venda, preço médio praticado, categoria e o desvio-padrão da demanda diária.
A loja-modelo é um vendedor real anonimizado da base (móveis/decoração,
catálogo amplo), fotografado em 31/08/2018.

O QUE É SIMULADO E DECLARADO (a Olist não publica estoque, custo nem prazo
de fornecedor do vendedor): estoque atual, estoque em trânsito, custo
unitário (margem bruta sorteada entre 35% e 50%) e lead time de reposição.
Semente fixa (42) => reproduzível. Num cliente real, essas quatro colunas
vêm da exportação do ERP/plataforma; o resto do pipeline não muda.

Uso:
    python dados/gerar_entrada.py [--brutos CAMINHO_PARA_CSVS_OLIST]
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

RAIZ = Path(__file__).resolve().parent.parent
BRUTOS_PADRAO = RAIZ.parent / "01-dashboard-olist-powerbi" / "dados" / "brutos"

DATA_REFERENCIA = pd.Timestamp("2018-08-31")  # "hoje" da fotografia
# Vendedor real anonimizado: 154 SKUs no catálogo, 884 itens vendidos nos
# 180 dias anteriores à referência, foco em móveis/decoração (categoria em
# que estoque parado custa caro pelo volume ocupado).
SELLER_ID = "1025f0e2d44d7041d6cf58b6550e0bfa"
STATUS_VALIDOS = ["delivered", "shipped", "invoiced", "processing", "approved"]
SEMENTE = 42


def carregar_vendas(brutos: Path) -> pd.DataFrame:
    """Itens vendidos pela loja-modelo até a data de referência (dados reais)."""
    itens = pd.read_csv(brutos / "olist_order_items_dataset.csv")
    pedidos = pd.read_csv(
        brutos / "olist_orders_dataset.csv", parse_dates=["order_purchase_timestamp"]
    )
    produtos = pd.read_csv(brutos / "olist_products_dataset.csv")
    df = (
        itens.merge(
            pedidos[["order_id", "order_status", "order_purchase_timestamp"]],
            on="order_id",
        )
        .merge(produtos[["product_id", "product_category_name"]], on="product_id", how="left")
    )
    df = df[
        (df["seller_id"] == SELLER_ID)
        & df["order_status"].isin(STATUS_VALIDOS)
        & (df["order_purchase_timestamp"] <= DATA_REFERENCIA)
    ].copy()
    return df.rename(columns={"product_id": "sku", "product_category_name": "categoria"})


def agregar_por_sku(vendas: pd.DataFrame) -> pd.DataFrame:
    """Demanda real por SKU: janelas, última venda, preço e volatilidade."""
    ref = DATA_REFERENCIA
    linhas = []
    for sku, g in vendas.groupby("sku"):
        datas = g["order_purchase_timestamp"]
        # Série diária dos últimos 180 dias (com zeros) -> sigma da demanda.
        serie = (
            g.set_index("order_purchase_timestamp")
            .resample("D")
            .size()
            .reindex(pd.date_range(ref - pd.Timedelta(days=179), ref, freq="D"), fill_value=0)
        )
        linhas.append(
            {
                "sku": sku,
                "categoria": g["categoria"].mode().iloc[0],
                "vendas_30d": int((datas > ref - pd.Timedelta(days=30)).sum()),
                "vendas_90d": int((datas > ref - pd.Timedelta(days=90)).sum()),
                "vendas_180d": int((datas > ref - pd.Timedelta(days=180)).sum()),
                "vendas_total": int(len(g)),
                "ultima_venda": datas.max().date().isoformat(),
                "dias_sem_venda": int((ref - datas.max()).days),
                "preco_medio": round(float(g["price"].mean()), 2),
                "sigma_demanda_dia": round(float(serie.std(ddof=1)), 4),
            }
        )
    return pd.DataFrame(linhas)


def simular_estoque(df: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    """
    Snapshot de estoque/custo/lead time SIMULADO (declarado no README).

    Modelo gerador, sem ajuste fino para "dar resultado bonito":
    - SKU ativo: cobertura-alvo ~ LogNormal(mediana 35 dias, sigma 0,75),
      truncada em [0, 240] dias; estoque = demanda_dia_180 x cobertura (arredondado).
      A dispersão larga é o ponto: numa loja real sem regra de reposição,
      convive SKU com 3 dias de cobertura e SKU com 300.
    - SKU sem venda há 180+ dias: sobra residual ~ Poisson(4) unidades
      (parte já zerou, parte ficou encalhada).
    - Custo = preço x U(0,50; 0,65)  => margem bruta entre 35% e 50%.
    - Lead time: móveis 14-28 dias; demais categorias 7-15 dias.
    - 20% dos SKUs ativos têm reposição em trânsito.
    """
    df = df.copy()
    demanda_dia = df["vendas_180d"] / 180.0
    cobertura_alvo = np.clip(rng.lognormal(mean=np.log(35), sigma=0.75, size=len(df)), 0, 240)
    estoque_ativo = np.maximum(np.round(demanda_dia * cobertura_alvo),
                               np.where(df["vendas_90d"] > 0, 1, 0))  # anúncio ativo tem >=1 un.
    estoque_inativo = rng.poisson(4, size=len(df))
    df["estoque_atual"] = np.where(df["vendas_180d"] > 0, estoque_ativo, estoque_inativo).astype(int)

    df["custo_unitario"] = (df["preco_medio"] * rng.uniform(0.50, 0.65, size=len(df))).round(2)
    df["lead_time_dias"] = np.where(
        df["categoria"].str.contains("moveis|casa|construcao", na=False),
        rng.integers(14, 29, size=len(df)),
        rng.integers(7, 16, size=len(df)),
    )
    tem_transito = (rng.random(len(df)) < 0.20) & (df["vendas_180d"] > 0)
    df["estoque_em_transito"] = np.where(
        tem_transito,
        np.round(demanda_dia * df["lead_time_dias"] * rng.uniform(0.5, 1.5, size=len(df))),
        0,
    ).astype(int)
    df["fonte_demanda_preco"] = "real_olist"
    df["fonte_estoque_custo_lead"] = "simulado_semente_42"
    return df


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--brutos", type=Path, default=BRUTOS_PADRAO)
    args = ap.parse_args()

    vendas = carregar_vendas(args.brutos)
    entrada = simular_estoque(agregar_por_sku(vendas), np.random.default_rng(SEMENTE))
    entrada = entrada.sort_values("vendas_180d", ascending=False).reset_index(drop=True)

    destino = RAIZ / "dados" / "entrada_skus.csv"
    entrada.to_csv(destino, index=False)
    print(f"Loja-modelo: {len(vendas)} itens reais vendidos até {DATA_REFERENCIA.date()}")
    print(f"SKUs no catálogo: {len(entrada)} | ativos em 180d: {(entrada.vendas_180d > 0).sum()}"
          f" | sem venda há 180+d: {(entrada.dias_sem_venda >= 180).sum()}")
    print(f"Gravado: {destino}")


if __name__ == "__main__":
    main()
