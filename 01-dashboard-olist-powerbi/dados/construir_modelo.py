"""Constroi o modelo estrela (constelacao com 2 fatos) a partir dos CSVs brutos da Olist.

Saidas:
- dados/processados/*.csv  (tabelas prontas para importar no Power BI)
- dados/processados/olist_estrela.db (SQLite, para testar o SQL)
- dados/processados/resultados.json (KPIs calculados, usados na documentacao)

Decisoes de modelagem (detalhes no README):
- fato_itens: grao = 1 linha por item de pedido. Receita nasce aqui.
- fato_pedidos: grao = 1 linha por pedido. Entrega, atraso, avaliacao e pagamento nascem aqui.
  Separar os graos evita contar o mesmo pedido varias vezes nas metricas de entrega.
- Receita = preco do item (sem frete). Frete e medida separada.
- Pedidos cancelados ficam no modelo (dim_status), mas as medidas de receita
  do dashboard filtram status entregue/enviado/faturado/aprovado conforme documentado.
"""
import json
import pathlib
import sqlite3

import pandas as pd

RAIZ = pathlib.Path(__file__).resolve().parent.parent
BRUTOS = RAIZ / "dados" / "brutos"
SAIDA = RAIZ / "dados" / "processados"
SAIDA.mkdir(parents=True, exist_ok=True)

def ler(nome):
    return pd.read_csv(BRUTOS / nome)

pedidos = ler("olist_orders_dataset.csv")
itens = ler("olist_order_items_dataset.csv")
clientes = ler("olist_customers_dataset.csv")
produtos = ler("olist_products_dataset.csv")
vendedores = ler("olist_sellers_dataset.csv")
pagamentos = ler("olist_order_payments_dataset.csv")
avaliacoes = ler("olist_order_reviews_dataset.csv")
traducao = ler("product_category_name_translation.csv")

for col in ["order_purchase_timestamp", "order_approved_at", "order_delivered_carrier_date",
            "order_delivered_customer_date", "order_estimated_delivery_date"]:
    pedidos[col] = pd.to_datetime(pedidos[col], errors="coerce")
itens["shipping_limit_date"] = pd.to_datetime(itens["shipping_limit_date"], errors="coerce")

# ---------- dimensoes ----------
dim_cliente = (clientes[["customer_id", "customer_unique_id", "customer_city", "customer_state"]]
               .drop_duplicates("customer_id")
               .rename(columns={"customer_city": "cidade_cliente", "customer_state": "uf_cliente"}))

prod = produtos.merge(traducao, on="product_category_name", how="left")
dim_produto = pd.DataFrame({
    "product_id": prod["product_id"],
    "categoria": prod["product_category_name"].fillna("sem_categoria"),
    "categoria_en": prod["product_category_name_english"].fillna("unknown"),
    "peso_g": prod["product_weight_g"],
    "comprimento_cm": prod["product_length_cm"],
    "altura_cm": prod["product_height_cm"],
    "largura_cm": prod["product_width_cm"],
}).drop_duplicates("product_id")

dim_vendedor = (vendedores[["seller_id", "seller_city", "seller_state"]]
                .drop_duplicates("seller_id")
                .rename(columns={"seller_city": "cidade_vendedor", "seller_state": "uf_vendedor"}))

datas = pd.date_range(pedidos["order_purchase_timestamp"].min().normalize(),
                      pedidos["order_purchase_timestamp"].max().normalize(), freq="D")
dim_data = pd.DataFrame({
    "data": datas,
    "ano": datas.year,
    "trimestre": datas.quarter,
    "mes": datas.month,
    "ano_mes": datas.strftime("%Y-%m"),
    "nome_mes": datas.strftime("%b"),
    "dia": datas.day,
    "dia_semana": datas.dayofweek + 1,  # 1=segunda ... 7=domingo
    "fim_de_semana": (datas.dayofweek >= 5).astype(int),
})
dim_data["data"] = dim_data["data"].dt.date

dim_status = pd.DataFrame({"order_status": sorted(pedidos["order_status"].dropna().unique())})
dim_status["status_pt"] = dim_status["order_status"].map({
    "delivered": "entregue", "shipped": "enviado", "canceled": "cancelado",
    "unavailable": "indisponivel", "invoiced": "faturado", "processing": "processando",
    "created": "criado", "approved": "aprovado"}).fillna(dim_status["order_status"])

# ---------- fato_itens (grao: item do pedido) ----------
fato_itens = itens.merge(
    pedidos[["order_id", "customer_id", "order_status", "order_purchase_timestamp"]],
    on="order_id", how="left")
fato_itens = pd.DataFrame({
    "order_id": fato_itens["order_id"],
    "order_item_id": fato_itens["order_item_id"],
    "data_compra": fato_itens["order_purchase_timestamp"].dt.date,
    "customer_id": fato_itens["customer_id"],
    "product_id": fato_itens["product_id"],
    "seller_id": fato_itens["seller_id"],
    "order_status": fato_itens["order_status"],
    "preco": fato_itens["price"],
    "frete": fato_itens["freight_value"],
    "receita_item": fato_itens["price"],
    "valor_total_item": fato_itens["price"] + fato_itens["freight_value"],
})

# ---------- fato_pedidos (grao: pedido) ----------
# pagamento principal = tipo com maior valor no pedido; valor pago = soma
pag = pagamentos.sort_values("payment_value", ascending=False)
principal = pag.drop_duplicates("order_id")[["order_id", "payment_type", "payment_installments"]]
soma_pag = pagamentos.groupby("order_id", as_index=False).agg(
    valor_pago=("payment_value", "sum"), qtd_pagamentos=("payment_sequential", "count"))
# avaliacao: 1 por pedido (a mais recente quando ha duplicidade)
aval = avaliacoes.copy()
aval["review_creation_date"] = pd.to_datetime(aval["review_creation_date"], errors="coerce")
aval = aval.sort_values("review_creation_date").drop_duplicates("order_id", keep="last")[
    ["order_id", "review_score"]]
tot_itens = itens.groupby("order_id", as_index=False).agg(
    qtd_itens=("order_item_id", "count"), receita_pedido=("price", "sum"), frete_pedido=("freight_value", "sum"))

fp = pedidos.merge(principal, on="order_id", how="left").merge(soma_pag, on="order_id", how="left") \
            .merge(aval, on="order_id", how="left").merge(tot_itens, on="order_id", how="left")
fp["dias_entrega"] = (fp["order_delivered_customer_date"] - fp["order_purchase_timestamp"]).dt.total_seconds() / 86400
fp["dias_atraso"] = (fp["order_delivered_customer_date"] - fp["order_estimated_delivery_date"]).dt.total_seconds() / 86400
fp["entregue"] = (fp["order_status"] == "delivered").astype(int)
fp["atrasado"] = ((fp["order_status"] == "delivered") & (fp["dias_atraso"] > 0)).astype(int)
fato_pedidos = pd.DataFrame({
    "order_id": fp["order_id"],
    "data_compra": fp["order_purchase_timestamp"].dt.date,
    "customer_id": fp["customer_id"],
    "order_status": fp["order_status"],
    "tipo_pagamento": fp["payment_type"],
    "parcelas": fp["payment_installments"],
    "valor_pago": fp["valor_pago"],
    "qtd_itens": fp["qtd_itens"].fillna(0).astype(int),
    "receita_pedido": fp["receita_pedido"].fillna(0),
    "frete_pedido": fp["frete_pedido"].fillna(0),
    "nota_avaliacao": fp["review_score"],
    "dias_entrega": fp["dias_entrega"].round(2),
    "dias_atraso": fp["dias_atraso"].round(2),
    "entregue": fp["entregue"],
    "atrasado": fp["atrasado"],
})

tabelas = {"dim_data": dim_data, "dim_cliente": dim_cliente, "dim_produto": dim_produto,
           "dim_vendedor": dim_vendedor, "dim_status": dim_status,
           "fato_itens": fato_itens, "fato_pedidos": fato_pedidos}
for nome, df in tabelas.items():
    df.to_csv(SAIDA / f"{nome}.csv", index=False)
    print(nome, len(df), "linhas")

con = sqlite3.connect(SAIDA / "olist_estrela.db")
for nome, df in tabelas.items():
    df.to_sql(nome, con, if_exists="replace", index=False)
con.close()

# ---------- KPIs (mesmas definicoes das medidas DAX) ----------
validos = fato_pedidos[fato_pedidos["order_status"].isin(["delivered", "shipped", "invoiced", "approved"])]
itens_validos = fato_itens[fato_itens["order_status"].isin(["delivered", "shipped", "invoiced", "approved"])]
entregues = fato_pedidos[fato_pedidos["entregue"] == 1]
receita = float(itens_validos["receita_item"].sum())
n_pedidos = int(validos["order_id"].nunique())
clientes_unicos = int(dim_cliente[dim_cliente["customer_id"].isin(validos["customer_id"])]["customer_unique_id"].nunique())
res = {
    "fonte": "Olist Brazilian E-Commerce Public Dataset (dados reais, 2016-2018)",
    "periodo": [str(pedidos["order_purchase_timestamp"].min().date()),
                str(pedidos["order_purchase_timestamp"].max().date())],
    "pedidos_total": int(len(fato_pedidos)),
    "pedidos_validos": n_pedidos,
    "itens_validos": int(len(itens_validos)),
    "receita_sem_frete": round(receita, 2),
    "frete_total": round(float(itens_validos["frete"].sum()), 2),
    "ticket_medio": round(receita / n_pedidos, 2),
    "clientes_unicos": clientes_unicos,
    "receita_por_cliente": round(receita / clientes_unicos, 2),
    "entregues": int(len(entregues)),
    "taxa_atraso_pct": round(100 * entregues["atrasado"].mean(), 2),
    "dias_entrega_mediana": round(float(entregues["dias_entrega"].median()), 2),
    "nota_media": round(float(fato_pedidos["nota_avaliacao"].mean()), 3),
    "nota_media_atrasados": round(float(entregues[entregues["atrasado"] == 1]["nota_avaliacao"].mean()), 3),
    "nota_media_no_prazo": round(float(entregues[entregues["atrasado"] == 0]["nota_avaliacao"].mean()), 3),
    "cancelados": int((fato_pedidos["order_status"] == "canceled").sum()),
    "taxa_cancelamento_pct": round(100 * (fato_pedidos["order_status"] == "canceled").mean(), 2),
}
# top categorias e UFs
cat = itens_validos.merge(dim_produto[["product_id", "categoria"]], on="product_id", how="left")
res["top_categorias"] = (cat.groupby("categoria")["receita_item"].sum().sort_values(ascending=False)
                         .head(10).round(2).to_dict())
uf = validos.merge(dim_cliente[["customer_id", "uf_cliente"]], on="customer_id", how="left")
res["receita_por_uf_top10"] = (uf.groupby("uf_cliente")["receita_pedido"].sum()
                               .sort_values(ascending=False).head(10).round(2).to_dict())
res["pagamento_mix_pct"] = (validos["tipo_pagamento"].value_counts(normalize=True) * 100).round(2).to_dict()
mensal = validos.copy()
mensal["ano_mes"] = pd.to_datetime(mensal["data_compra"]).dt.strftime("%Y-%m")
res["receita_mensal"] = mensal.groupby("ano_mes")["receita_pedido"].sum().round(2).to_dict()
(SAIDA / "resultados.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps(res, ensure_ascii=False, indent=2)[:3000])
