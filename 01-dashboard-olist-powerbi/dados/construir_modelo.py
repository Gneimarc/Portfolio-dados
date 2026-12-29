"""Constrói o modelo estrela (constelação com 2 fatos) a partir dos CSVs brutos da Olist.

Objetivo:
    Transformar as 8 tabelas brutas da fonte em um modelo dimensional
    pronto para o Power BI e para consultas SQL, com os KPIs do dashboard
    calculados pelas mesmas definições das medidas DAX e das consultas de
    'sql/02_consultas_negocio.sql'.

Entradas:
    Os CSVs de 'dados/brutos/' obtidos por 'dados/baixar_olist.py'
    (pedidos, itens, clientes, produtos, vendedores, pagamentos,
    avaliações e tradução de categorias). Sem parâmetros de linha de
    comando; a base bruta nunca é alterada por este script.

Saídas:
    - 'dados/processados/dim_data.csv', 'dim_cliente.csv', 'dim_produto.csv',
      'dim_vendedor.csv' e 'dim_status.csv' (dimensões);
    - 'dados/processados/fato_itens.csv' e 'fato_pedidos.csv' (fatos);
    - 'dados/processados/olist_estrela.db' (SQLite com as mesmas tabelas,
      para executar e conferir o SQL do projeto);
    - 'dados/processados/resultados.json' (KPIs calculados, fonte dos
      números da documentação e dos gráficos de 'dados/gerar_graficos.py').

Decisões de modelagem (detalhes no README):
    - fato_itens: grão = 1 linha por item de pedido. Receita nasce aqui.
    - fato_pedidos: grão = 1 linha por pedido. Entrega, atraso, avaliação
      e pagamento nascem aqui. Separar os grãos evita contar o mesmo
      pedido várias vezes nas métricas de entrega.
    - Receita = preço do item, sem frete. Frete é medida separada, para o
      custo logístico não inflar a receita de mercadoria.
    - Pedidos cancelados ficam no modelo (dim_status), para a taxa de
      cancelamento ser mensurável; as medidas de receita filtram os
      status entregue/enviado/faturado/aprovado, conforme documentado.

Execução: 'python3 dados/construir_modelo.py', após 'dados/baixar_olist.py'.
"""
import json
import pathlib
import sqlite3

import pandas as pd

# Caminhos ancorados na localização deste arquivo, e não na pasta de
# trabalho: a execução funciona de qualquer diretório.
RAIZ = pathlib.Path(__file__).resolve().parent.parent
BRUTOS = RAIZ / "dados" / "brutos"
SAIDA = RAIZ / "dados" / "processados"
# Cria 'dados/processados/' na primeira execução; exist_ok=True mantém
# as reexecuções idempotentes, sobrescrevendo as saídas anteriores.
SAIDA.mkdir(parents=True, exist_ok=True)

def ler(nome):
    """Lê um CSV bruto pelo nome, a partir de 'dados/brutos/'.

    Centralizar a leitura garante que toda tabela da fonte venha da
    mesma pasta e com os mesmos parâmetros padrão do pandas.
    """
    return pd.read_csv(BRUTOS / nome)

# Leitura integral da fonte, sem filtro: o recorte de pedidos válidos é
# decisão de medida (KPI e dashboard), não de carga, para cancelamentos
# e status raros continuarem auditáveis no modelo.
pedidos = ler("olist_orders_dataset.csv")
itens = ler("olist_order_items_dataset.csv")
clientes = ler("olist_customers_dataset.csv")
produtos = ler("olist_products_dataset.csv")
vendedores = ler("olist_sellers_dataset.csv")
pagamentos = ler("olist_order_payments_dataset.csv")
avaliacoes = ler("olist_order_reviews_dataset.csv")
traducao = ler("product_category_name_translation.csv")

# Conversão de datas com errors='coerce': valor inválido ou ausente vira
# NaT em vez de derrubar a carga; as métricas de prazo tratam o nulo como
# ausência de observação, e a auditoria SQL quantifica esses casos.
for col in ["order_purchase_timestamp", "order_approved_at", "order_delivered_carrier_date",
            "order_delivered_customer_date", "order_estimated_delivery_date"]:
    pedidos[col] = pd.to_datetime(pedidos[col], errors="coerce")
itens["shipping_limit_date"] = pd.to_datetime(itens["shipping_limit_date"], errors="coerce")

# ---------- dimensões ----------
# Cada dimensão é deduplicada pela sua chave antes de virar tabela:
# chave repetida na dimensão multiplicaria linhas do fato em qualquer
# junção e inflaria receita e contagens.
# Grão da fonte é customer_id (um registro por pedido); customer_unique_id
# identifica a pessoa e é a chave correta para contar clientes únicos.
# Cidade e UF são renomeadas para o português do modelo, sem tocar nas
# chaves, que precisam casar com os fatos.
dim_cliente = (clientes[["customer_id", "customer_unique_id", "customer_city", "customer_state"]]
               .drop_duplicates("customer_id")
               .rename(columns={"customer_city": "cidade_cliente", "customer_state": "uf_cliente"}))

# Junção à esquerda com a tradução: produto sem categoria traduzida
# permanece na dimensão, em vez de desaparecer do modelo.
prod = produtos.merge(traducao, on="product_category_name", how="left")
# Categoria ausente recebe rótulo explícito ('sem_categoria'/'unknown'):
# grupo nulo some de agrupamentos e de segmentadores do dashboard,
# enquanto o rótulo mantém a receita visível e auditável. Peso e
# dimensões físicas seguem para análises de frete e logística.
dim_produto = pd.DataFrame({
    "product_id": prod["product_id"],
    "categoria": prod["product_category_name"].fillna("sem_categoria"),
    "categoria_en": prod["product_category_name_english"].fillna("unknown"),
    "peso_g": prod["product_weight_g"],
    "comprimento_cm": prod["product_length_cm"],
    "altura_cm": prod["product_height_cm"],
    "largura_cm": prod["product_width_cm"],
}).drop_duplicates("product_id")

# Dimensão de vendedor enxuta (chave, cidade, UF): é o suficiente para
# ranking de vendedores e recorte geográfico da oferta.
dim_vendedor = (vendedores[["seller_id", "seller_city", "seller_state"]]
                .drop_duplicates("seller_id")
                .rename(columns={"seller_city": "cidade_vendedor", "seller_state": "uf_vendedor"}))

# Calendário contínuo, um dia por linha, do primeiro ao último pedido:
# dias sem venda precisam existir para a série temporal não ter buracos
# e para o Power BI reconhecer a tabela de datas. normalize() zera a
# hora para o grão ser o dia, não o instante da compra.
datas = pd.date_range(pedidos["order_purchase_timestamp"].min().normalize(),
                      pedidos["order_purchase_timestamp"].max().normalize(), freq="D")
# Atributos de calendário pré-calculados (ano, trimestre, mês, ano_mes,
# dia da semana, fim de semana) evitam recalcular a mesma derivação em
# cada medida DAX e em cada consulta SQL. ano_mes em texto AAAA-MM
# ordena cronologicamente como texto.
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

# Status deduplicados e ordenados, com rótulo em português para exibição;
# o código original permanece como chave porque é ele que os filtros de
# medida usam, estável mesmo se o rótulo mudar. Status fora do mapa
# mantém o próprio código como rótulo, em vez de virar nulo.
dim_status = pd.DataFrame({"order_status": sorted(pedidos["order_status"].dropna().unique())})
dim_status["status_pt"] = dim_status["order_status"].map({
    "delivered": "entregue", "shipped": "enviado", "canceled": "cancelado",
    "unavailable": "indisponivel", "invoiced": "faturado", "processing": "processando",
    "created": "criado", "approved": "aprovado"}).fillna(dim_status["order_status"])

# ---------- fato_itens (grão: item do pedido) ----------
# A junção com pedidos traz cliente, status e data da compra para o grão
# do item; é à esquerda para item órfão (sem pedido correspondente)
# permanecer visível na auditoria, com chaves nulas, em vez de sumir.
fato_itens = itens.merge(
    pedidos[["order_id", "customer_id", "order_status", "order_purchase_timestamp"]],
    on="order_id", how="left")
# receita_item repete o preço com nome de medida: deixa explícito no
# modelo que receita é sem frete, e valor_total_item guarda preço + frete
# para conferência com o valor pago. data_compra em data (sem hora)
# casa com a chave de dim_data.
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

# ---------- fato_pedidos (grão: pedido) ----------
# Um pedido pode ter vários pagamentos e avaliações; tudo é agregado
# para 1 linha por pedido ANTES das junções, para nenhuma junção
# multiplicar o pedido e inflar contagens de entrega e atraso.
# Pagamento principal = tipo com maior valor no pedido (define o mix de
# pagamento sem duplicar o pedido); valor pago = soma de todos.
# Ordenar por valor decrescente e manter a primeira linha de cada pedido
# seleciona o pagamento principal; parcelas vêm desse mesmo pagamento.
pag = pagamentos.sort_values("payment_value", ascending=False)
principal = pag.drop_duplicates("order_id")[["order_id", "payment_type", "payment_installments"]]
# Soma e contagem de pagamentos por pedido: o total pago confere com
# receita + frete, e a contagem evidencia pedidos com múltiplos meios.
soma_pag = pagamentos.groupby("order_id", as_index=False).agg(
    valor_pago=("payment_value", "sum"), qtd_pagamentos=("payment_sequential", "count"))
# Avaliação: 1 por pedido, a mais recente quando há duplicidade, porque a
# última nota é a que reflete a experiência final do cliente.
aval = avaliacoes.copy()
aval["review_creation_date"] = pd.to_datetime(aval["review_creation_date"], errors="coerce")
aval = aval.sort_values("review_creation_date").drop_duplicates("order_id", keep="last")[
    ["order_id", "review_score"]]
# Totais de itens agregados por pedido (quantidade, receita e frete):
# permitem KPI de ticket e receita por UF no grão do pedido, sem juntar
# o fato de itens e duplicar o pedido.
tot_itens = itens.groupby("order_id", as_index=False).agg(
    qtd_itens=("order_item_id", "count"), receita_pedido=("price", "sum"), frete_pedido=("freight_value", "sum"))

# Junções à esquerda a partir de pedidos: pedido sem pagamento, sem
# avaliação ou sem itens continua no fato, com nulos que a auditoria
# quantifica, em vez de ser descartado silenciosamente.
fp = pedidos.merge(principal, on="order_id", how="left").merge(soma_pag, on="order_id", how="left") \
            .merge(aval, on="order_id", how="left").merge(tot_itens, on="order_id", how="left")
# Prazos em dias fracionários (segundos / 86400): preservam a hora da
# compra e da entrega, em vez de arredondar para dias inteiros e perder
# a distinção entre entregar no início ou no fim do prazo.
fp["dias_entrega"] = (fp["order_delivered_customer_date"] - fp["order_purchase_timestamp"]).dt.total_seconds() / 86400
fp["dias_atraso"] = (fp["order_delivered_customer_date"] - fp["order_estimated_delivery_date"]).dt.total_seconds() / 86400
# Flags 0/1 para entregue e atrasado: a média da flag é a taxa, e a soma
# é a contagem, o que simplifica DAX, SQL e os KPIs abaixo. Atrasado só
# existe para pedido entregue, pois sem entrega não há atraso observado.
fp["entregue"] = (fp["order_status"] == "delivered").astype(int)
fp["atrasado"] = ((fp["order_status"] == "delivered") & (fp["dias_atraso"] > 0)).astype(int)
# Ausência de itens vira zero em quantidade, receita e frete (soma de
# nada é zero), mas valor pago e nota mantêm nulo: não ter avaliação é
# diferente de nota zero, e a média precisa ignorar quem não avaliou.
# Prazos arredondados a 2 casas só para apresentação; as flags acima já
# foram calculadas sobre os valores integrais.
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

# Dicionário único de tabelas: CSV e SQLite são gravados do mesmo objeto
# em memória, garantindo que as duas saídas nunca divirjam.
tabelas = {"dim_data": dim_data, "dim_cliente": dim_cliente, "dim_produto": dim_produto,
           "dim_vendedor": dim_vendedor, "dim_status": dim_status,
           "fato_itens": fato_itens, "fato_pedidos": fato_pedidos}
# CSV sem índice: a coluna de índice do pandas não é dado do modelo e
# viraria coluna espúria na importação do Power BI. A contagem de linhas
# impressa é a primeira conferência de carga de cada tabela.
for nome, df in tabelas.items():
    df.to_csv(SAIDA / f"{nome}.csv", index=False)
    print(nome, len(df), "linhas")

# SQLite com as mesmas tabelas, substituídas por completo a cada execução
# (if_exists='replace'): a base de teste do SQL reflete sempre a última
# carga, sem resíduo de execução anterior.
con = sqlite3.connect(SAIDA / "olist_estrela.db")
for nome, df in tabelas.items():
    df.to_sql(nome, con, if_exists="replace", index=False)
con.close()

# ---------- KPIs (mesmas definições das medidas DAX) ----------
# Pedido válido = entregue, enviado, faturado ou aprovado. Cancelado,
# indisponível, criado e processando ficam fora da receita, mas dentro
# do modelo para as taxas de cancelamento e de qualidade.
# Os dois fatos são filtrados pelo mesmo conjunto de status: receita de
# itens e contagem de pedidos precisam falar do mesmo universo para o
# ticket médio ser coerente.
validos = fato_pedidos[fato_pedidos["order_status"].isin(["delivered", "shipped", "invoiced", "approved"])]
itens_validos = fato_itens[fato_itens["order_status"].isin(["delivered", "shipped", "invoiced", "approved"])]
entregues = fato_pedidos[fato_pedidos["entregue"] == 1]
receita = float(itens_validos["receita_item"].sum())
n_pedidos = int(validos["order_id"].nunique())
# Clientes únicos contam customer_unique_id (a pessoa), restrito a quem
# tem pedido válido; contar customer_id contaria pedidos, não pessoas.
clientes_unicos = int(dim_cliente[dim_cliente["customer_id"].isin(validos["customer_id"])]["customer_unique_id"].nunique())
# Dicionário de resultados com arredondamento apenas na apresentação
# (2 casas em moeda e percentuais, 3 na nota): os cálculos internos
# usam os valores integrais. nota_media_atrasados x nota_media_no_prazo
# quantifica o efeito do atraso sobre a avaliação, só entre entregues.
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
# Recortes de ranking: categoria só existe no grão do item, por isso o
# top de categorias parte de itens_validos; UF parte do grão do pedido
# para a receita do pedido entrar uma única vez.
cat = itens_validos.merge(dim_produto[["product_id", "categoria"]], on="product_id", how="left")
res["top_categorias"] = (cat.groupby("categoria")["receita_item"].sum().sort_values(ascending=False)
                         .head(10).round(2).to_dict())
uf = validos.merge(dim_cliente[["customer_id", "uf_cliente"]], on="customer_id", how="left")
res["receita_por_uf_top10"] = (uf.groupby("uf_cliente")["receita_pedido"].sum()
                               .sort_values(ascending=False).head(10).round(2).to_dict())
# Mix pelo pagamento principal de cada pedido válido, em percentual do
# total de pedidos: soma 100% porque cada pedido entra uma vez.
res["pagamento_mix_pct"] = (validos["tipo_pagamento"].value_counts(normalize=True) * 100).round(2).to_dict()
# Série mensal derivada de data_compra no formato AAAA-MM, que ordena
# cronologicamente como texto e casa com dim_data.ano_mes.
mensal = validos.copy()
mensal["ano_mes"] = pd.to_datetime(mensal["data_compra"]).dt.strftime("%Y-%m")
res["receita_mensal"] = mensal.groupby("ano_mes")["receita_pedido"].sum().round(2).to_dict()
# JSON com ensure_ascii=False e indentação: arquivo legível e conferível
# por pessoa, fonte dos números da documentação e dos gráficos.
(SAIDA / "resultados.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
# Impressão truncada dos KPIs no terminal: confirma a execução sem
# despejar o dicionário inteiro no registro.
print(json.dumps(res, ensure_ascii=False, indent=2)[:3000])
