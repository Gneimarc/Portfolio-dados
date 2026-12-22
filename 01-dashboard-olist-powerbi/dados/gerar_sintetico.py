"""Fallback: gera uma base SINTETICA pequena com o mesmo esquema dos CSVs da Olist.

Use apenas se o download dos dados reais falhar (dados/baixar_olist.py).
Numeros sinteticos servem para testar o pipeline, NUNCA para apresentar
como resultado de negocio. Semente fixa = reproduzivel.
Uso: python3 gerar_sintetico.py [pasta_saida]  (padrao: dados/sintetico/)
"""
import pathlib, random, sys
import pandas as pd

random.seed(42)
saida = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path(__file__).parent / "sintetico"
saida.mkdir(parents=True, exist_ok=True)
ufs = ["SP", "RJ", "MG", "PR", "RS", "SC", "BA"]
cats = ["beleza_saude", "informatica_acessorios", "cama_mesa_banho", "esporte_lazer"]
clientes = [{"customer_id": f"c{i}", "customer_unique_id": f"u{i//2}",
             "customer_zip_code_prefix": 80000, "customer_city": "curitiba",
             "customer_state": random.choice(ufs)} for i in range(200)]
produtos = [{"product_id": f"p{i}", "product_category_name": random.choice(cats),
             "product_name_lenght": 20, "product_description_lenght": 200,
             "product_photos_qty": 2, "product_weight_g": 500,
             "product_length_cm": 20, "product_height_cm": 10, "product_width_cm": 15}
            for i in range(80)]
vendedores = [{"seller_id": f"s{i}", "seller_zip_code_prefix": 1000,
               "seller_city": "sao paulo", "seller_state": "SP"} for i in range(30)]
pedidos, itens, pagamentos, avaliacoes = [], [], [], []
for i in range(500):
    compra = pd.Timestamp("2017-01-01") + pd.Timedelta(days=random.randint(0, 600))
    entrega = compra + pd.Timedelta(days=random.randint(3, 25))
    estimado = compra + pd.Timedelta(days=15)
    oid = f"o{i}"
    pedidos.append({"order_id": oid, "customer_id": f"c{random.randint(0,199)}",
                    "order_status": "delivered", "order_purchase_timestamp": compra,
                    "order_approved_at": compra, "order_delivered_carrier_date": compra,
                    "order_delivered_customer_date": entrega,
                    "order_estimated_delivery_date": estimado})
    preco = round(random.uniform(20, 400), 2); frete = round(random.uniform(5, 40), 2)
    itens.append({"order_id": oid, "order_item_id": 1, "product_id": f"p{random.randint(0,79)}",
                  "seller_id": f"s{random.randint(0,29)}", "shipping_limit_date": compra,
                  "price": preco, "freight_value": frete})
    pagamentos.append({"order_id": oid, "payment_sequential": 1, "payment_type": "credit_card",
                       "payment_installments": random.randint(1, 6), "payment_value": preco + frete})
    avaliacoes.append({"review_id": f"r{i}", "order_id": oid,
                       "review_score": 5 if entrega <= estimado else random.randint(1, 3),
                       "review_comment_title": "", "review_comment_message": "",
                       "review_creation_date": entrega, "review_answer_timestamp": entrega})
for nome, linhas in [("olist_customers_dataset", clientes), ("olist_products_dataset", produtos),
                     ("olist_sellers_dataset", vendedores), ("olist_orders_dataset", pedidos),
                     ("olist_order_items_dataset", itens), ("olist_order_payments_dataset", pagamentos),
                     ("olist_order_reviews_dataset", avaliacoes)]:
    pd.DataFrame(linhas).to_csv(saida / f"{nome}.csv", index=False)
pd.DataFrame({"product_category_name": cats, "product_category_name_english": cats}).to_csv(
    saida / "product_category_name_translation.csv", index=False)
print(f"base sintetica (500 pedidos) em {saida} - NAO usar como resultado real")
