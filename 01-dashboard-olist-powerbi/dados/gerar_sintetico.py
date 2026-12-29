"""Fallback: gera uma base SINTÉTICA pequena com o mesmo esquema dos CSVs da Olist.

Objetivo:
    Exercitar o pipeline de ponta a ponta quando a base real não está
    disponível, sem alterar nenhum nome de arquivo ou de coluna.

Entradas:
    Argumento opcional com a pasta de saída, no comando
    'python3 gerar_sintetico.py [pasta_saida]'. Sem argumento, a saída vai
    para 'dados/sintetico/', separada de 'dados/brutos/' para nunca
    sobrescrever a base real baixada por 'baixar_olist.py'.

Saídas:
    Os 8 CSVs com os mesmos nomes da fonte real (200 clientes, 80 produtos,
    30 vendedores e 500 pedidos com 1 item, 1 pagamento e 1 avaliação cada),
    prontos para serem consumidos por 'construir_modelo.py'.

Números sintéticos servem para validar o pipeline, NUNCA para apresentar
como resultado de negócio. Semente fixa torna a geração reproduzível.
"""
import pathlib, random, sys
import pandas as pd

# Semente fixa: a mesma base é gerada em qualquer máquina, o que permite
# comparar a saída do pipeline entre execuções.
random.seed(42)
# Pasta de saída parametrizável para testes isolados; o padrão fica fora
# de 'dados/brutos/' justamente para não contaminar a base real.
saida = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path(__file__).parent / "sintetico"
saida.mkdir(parents=True, exist_ok=True)
# Domínios reduzidos de propósito: bastam para exercitar agrupamentos por
# UF e por categoria sem inflar o tamanho da base de contingência.
ufs = ["SP", "RJ", "MG", "PR", "RS", "SC", "BA"]
cats = ["beleza_saude", "informatica_acessorios", "cama_mesa_banho", "esporte_lazer"]
# customer_unique_id repete a cada 2 registros (i//2): reproduz a pessoa
# com mais de um customer_id e exercita a contagem de clientes únicos.
clientes = [{"customer_id": f"c{i}", "customer_unique_id": f"u{i//2}",
             "customer_zip_code_prefix": 80000, "customer_city": "curitiba",
             "customer_state": random.choice(ufs)} for i in range(200)]
# Atributos físicos fixos: o esquema exige as colunas, mas o pipeline de
# contingência não depende da variação de peso e dimensões.
produtos = [{"product_id": f"p{i}", "product_category_name": random.choice(cats),
             "product_name_lenght": 20, "product_description_lenght": 200,
             "product_photos_qty": 2, "product_weight_g": 500,
             "product_length_cm": 20, "product_height_cm": 10, "product_width_cm": 15}
            for i in range(80)]
# Vendedores concentrados em uma UF: o cruzamento cliente x vendedor
# continua exercitado sem ampliar o domínio geográfico.
vendedores = [{"seller_id": f"s{i}", "seller_zip_code_prefix": 1000,
               "seller_city": "sao paulo", "seller_state": "SP"} for i in range(30)]
# As quatro listas acumulam as tabelas transacionais em memória e só são
# gravadas ao final, já com as chaves order_id consistentes entre si.
pedidos, itens, pagamentos, avaliacoes = [], [], [], []
# 500 pedidos: volume suficiente para agregações mensais e por categoria
# retornarem linhas, mantendo a geração instantânea.
for i in range(500):
    # Compra espalhada por cerca de 600 dias a partir de 2017-01-01 para
    # a dimensão de datas e a série mensal terem extensão realista.
    compra = pd.Timestamp("2017-01-01") + pd.Timedelta(days=random.randint(0, 600))
    # Entrega entre 3 e 25 dias contra prazo fixo de 15 dias: a mistura
    # gera pedidos no prazo e atrasados, condição para testar a taxa de
    # atraso e a relação atraso x nota.
    entrega = compra + pd.Timedelta(days=random.randint(3, 25))
    estimado = compra + pd.Timedelta(days=15)
    oid = f"o{i}"
    pedidos.append({"order_id": oid, "customer_id": f"c{random.randint(0,199)}",
                    "order_status": "delivered", "order_purchase_timestamp": compra,
                    "order_approved_at": compra, "order_delivered_carrier_date": compra,
                    "order_delivered_customer_date": entrega,
                    "order_estimated_delivery_date": estimado})
    # Preço e frete em faixas plausíveis de e-commerce, com 2 casas para
    # reproduzir o formato monetário da fonte real.
    preco = round(random.uniform(20, 400), 2); frete = round(random.uniform(5, 40), 2)
    itens.append({"order_id": oid, "order_item_id": 1, "product_id": f"p{random.randint(0,79)}",
                  "seller_id": f"s{random.randint(0,29)}", "shipping_limit_date": compra,
                  "price": preco, "freight_value": frete})
    # Pagamento único igual a preço + frete: fecha o valor do pedido sem
    # introduzir a complexidade de múltiplos meios na base de contingência.
    pagamentos.append({"order_id": oid, "payment_sequential": 1, "payment_type": "credit_card",
                       "payment_installments": random.randint(1, 6), "payment_value": preco + frete})
    # Nota correlacionada com o atraso (5 no prazo, 1 a 3 atrasado): a
    # relação que o dashboard mede precisa existir também nesta base.
    avaliacoes.append({"review_id": f"r{i}", "order_id": oid,
                       "review_score": 5 if entrega <= estimado else random.randint(1, 3),
                       "review_comment_title": "", "review_comment_message": "",
                       "review_creation_date": entrega, "review_answer_timestamp": entrega})
# Nomes de arquivo idênticos aos da fonte real: 'construir_modelo.py'
# consome esta base sem nenhuma adaptação de código.
for nome, linhas in [("olist_customers_dataset", clientes), ("olist_products_dataset", produtos),
                     ("olist_sellers_dataset", vendedores), ("olist_orders_dataset", pedidos),
                     ("olist_order_items_dataset", itens), ("olist_order_payments_dataset", pagamentos),
                     ("olist_order_reviews_dataset", avaliacoes)]:
    pd.DataFrame(linhas).to_csv(saida / f"{nome}.csv", index=False)
# Tradução identidade (categoria em português igual à inglesa): mantém o
# arquivo de tradução presente e o join do modelo funcional.
pd.DataFrame({"product_category_name": cats, "product_category_name_english": cats}).to_csv(
    saida / "product_category_name_translation.csv", index=False)
# Aviso explícito no terminal para a base sintética não ser confundida
# com a real em nenhuma etapa seguinte.
print(f"base sintetica (500 pedidos) em {saida} - NAO usar como resultado real")
