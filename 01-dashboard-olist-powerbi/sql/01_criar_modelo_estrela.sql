-- ============================================================
-- Projeto 01 - Dashboard Olist (Power BI / BI)
-- Modelo estrela (constelacao: 2 tabelas fato + dimensoes compartilhadas)
-- Compativel com SQLite (teste local) e adaptavel ao PostgreSQL
-- (no PostgreSQL, troque REAL por NUMERIC(12,2) e TEXT de data por DATE).
-- As tabelas sao populadas por dados/construir_modelo.py.
-- ============================================================

-- Dimensao calendario: 1 linha por dia. E a tabela que o Power BI
-- marca como "tabela de datas" para funcoes de inteligencia de tempo.
CREATE TABLE IF NOT EXISTS dim_data (
    data          TEXT PRIMARY KEY,   -- AAAA-MM-DD
    ano           INTEGER,
    trimestre     INTEGER,
    mes           INTEGER,
    ano_mes       TEXT,               -- AAAA-MM (ordenavel como texto)
    nome_mes      TEXT,
    dia           INTEGER,
    dia_semana    INTEGER,            -- 1=segunda ... 7=domingo
    fim_de_semana INTEGER             -- 1 = sabado/domingo
);

-- Dimensao cliente: grao = customer_id (um registro por pedido na fonte).
-- customer_unique_id identifica a PESSOA (pode repetir em varios pedidos):
-- e ele que deve ser contado para "clientes unicos".
CREATE TABLE IF NOT EXISTS dim_cliente (
    customer_id        TEXT PRIMARY KEY,
    customer_unique_id TEXT,
    cidade_cliente     TEXT,
    uf_cliente         TEXT
);

CREATE TABLE IF NOT EXISTS dim_produto (
    product_id   TEXT PRIMARY KEY,
    categoria    TEXT,
    categoria_en TEXT,
    peso_g       REAL,
    comprimento_cm REAL,
    altura_cm    REAL,
    largura_cm   REAL
);

CREATE TABLE IF NOT EXISTS dim_vendedor (
    seller_id       TEXT PRIMARY KEY,
    cidade_vendedor TEXT,
    uf_vendedor     TEXT
);

CREATE TABLE IF NOT EXISTS dim_status (
    order_status TEXT PRIMARY KEY,
    status_pt    TEXT
);

-- FATO ITENS: grao = 1 linha por ITEM de pedido.
-- Receita, frete e quantidade de itens nascem aqui.
-- NUNCA conte pedidos com COUNT(*) aqui: use COUNT(DISTINCT order_id).
CREATE TABLE IF NOT EXISTS fato_itens (
    order_id       TEXT,
    order_item_id  INTEGER,
    data_compra    TEXT,   -- FK dim_data.data
    customer_id    TEXT,   -- FK dim_cliente
    product_id     TEXT,   -- FK dim_produto
    seller_id      TEXT,   -- FK dim_vendedor
    order_status   TEXT,   -- FK dim_status
    preco          REAL,
    frete          REAL,
    receita_item   REAL,   -- = preco (receita sem frete)
    valor_total_item REAL, -- = preco + frete
    PRIMARY KEY (order_id, order_item_id)
);

-- FATO PEDIDOS: grao = 1 linha por PEDIDO.
-- Entrega, atraso, avaliacao e pagamento nascem aqui.
-- Separar este grao do grao de itens evita contar o mesmo pedido
-- varias vezes nas metricas de entrega/atraso.
CREATE TABLE IF NOT EXISTS fato_pedidos (
    order_id       TEXT PRIMARY KEY,
    data_compra    TEXT,   -- FK dim_data.data
    customer_id    TEXT,   -- FK dim_cliente
    order_status   TEXT,   -- FK dim_status
    tipo_pagamento TEXT,   -- pagamento principal (maior valor)
    parcelas       INTEGER,
    valor_pago     REAL,   -- soma de todos os pagamentos do pedido
    qtd_itens      INTEGER,
    receita_pedido REAL,   -- soma dos precos dos itens (sem frete)
    frete_pedido   REAL,
    nota_avaliacao REAL,   -- 1 a 5 (NULL se nao avaliado)
    dias_entrega   REAL,   -- compra -> entrega ao cliente
    dias_atraso    REAL,   -- entrega - prazo estimado (>0 = atrasou)
    entregue       INTEGER, -- 1 se status = delivered
    atrasado       INTEGER  -- 1 se entregue depois do prazo estimado
);

CREATE INDEX IF NOT EXISTS idx_itens_data    ON fato_itens(data_compra);
CREATE INDEX IF NOT EXISTS idx_itens_produto ON fato_itens(product_id);
CREATE INDEX IF NOT EXISTS idx_pedidos_data  ON fato_pedidos(data_compra);
