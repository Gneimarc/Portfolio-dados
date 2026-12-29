-- ============================================================
-- Projeto 01 — Dashboard Olist (Power BI / BI)
-- 'sql/01_criar_modelo_estrela.sql'
--
-- Objetivo:
--   Declarar o esquema do modelo estrela (constelação: 2 tabelas fato +
--   dimensões compartilhadas) que sustenta o dashboard e as consultas de
--   'sql/02_consultas_negocio.sql'.
--
-- Entradas:
--   Nenhuma leitura de dados: este arquivo só cria estrutura. A carga é
--   feita por 'dados/construir_modelo.py', que grava as mesmas tabelas em
--   'dados/processados/olist_estrela.db' e em CSV para o Power BI.
--
-- Saídas:
--   Tabelas dim_data, dim_cliente, dim_produto, dim_vendedor, dim_status,
--   fato_itens e fato_pedidos, mais 3 índices de apoio às consultas.
--
-- Decisões:
--   - Compatível com SQLite para teste local e adaptável ao PostgreSQL
--     (no PostgreSQL, trocar REAL por NUMERIC(12,2) e TEXT de data por
--     DATE, para dinheiro e data ganharem tipo próprio).
--   - CREATE TABLE IF NOT EXISTS torna a execução repetível sem erro,
--     mas não atualiza esquema de tabela já existente: mudança estrutural
--     exige recriar a tabela.
--   - Chaves estrangeiras são lógicas e documentadas coluna a coluna, sem
--     constraint declarada: a carga pode ocorrer em qualquer ordem e a
--     integridade é conferida pela consulta de auditoria Q12 de
--     'sql/02_consultas_negocio.sql'.
-- ============================================================

-- Dimensão calendário: 1 linha por dia, contínua, incluindo dias sem
-- venda. É a tabela que o Power BI marca como 'tabela de datas' para
-- funções de inteligência de tempo, e a que evita buracos na série
-- mensal. Atributos pré-calculados evitam derivar ano, trimestre e mês
-- em cada medida e em cada consulta.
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

-- Dimensão cliente: grão = customer_id (um registro por pedido na fonte).
-- customer_unique_id identifica a pessoa e pode repetir em vários pedidos:
-- é ele que deve ser contado para 'clientes únicos'. Cidade e UF ficam
-- nesta dimensão porque o recorte geográfico da receita é o do cliente.
CREATE TABLE IF NOT EXISTS dim_cliente (
    customer_id        TEXT PRIMARY KEY,
    customer_unique_id TEXT,
    cidade_cliente     TEXT,
    uf_cliente         TEXT
);

-- Dimensão produto: categoria em português e em inglês (a tradução da
-- fonte é preservada para conferência), mais peso e dimensões físicas
-- para análises de frete e logística. Produto sem categoria recebe
-- rótulo explícito na carga, em vez de nulo que some dos agrupamentos.
CREATE TABLE IF NOT EXISTS dim_produto (
    product_id   TEXT PRIMARY KEY,
    categoria    TEXT,
    categoria_en TEXT,
    peso_g       REAL,
    comprimento_cm REAL,
    altura_cm    REAL,
    largura_cm   REAL
);

-- Dimensão vendedor enxuta (chave, cidade, UF): sustenta ranking de
-- vendedores e recorte geográfico da oferta sem carregar atributo que
-- nenhuma medida usa.
CREATE TABLE IF NOT EXISTS dim_vendedor (
    seller_id       TEXT PRIMARY KEY,
    cidade_vendedor TEXT,
    uf_vendedor     TEXT
);

-- Dimensão status: o código original da fonte é a chave e o critério dos
-- filtros de medida; status_pt é só rótulo de exibição. Pedido cancelado
-- permanece no modelo para a taxa de cancelamento ser mensurável.
CREATE TABLE IF NOT EXISTS dim_status (
    order_status TEXT PRIMARY KEY,
    status_pt    TEXT
);

-- FATO ITENS: grão = 1 linha por item de pedido.
-- Receita, frete e quantidade de itens nascem aqui, porque categoria e
-- vendedor só existem neste grão. Nunca contar pedidos com COUNT(*) aqui:
-- usar COUNT(DISTINCT order_id). A chave primária composta
-- (order_id, order_item_id) impede o mesmo item entrar duas vezes e
-- duplicar receita. receita_item repete o preço com nome de medida para
-- deixar explícito que receita é sem frete; valor_total_item guarda
-- preço + frete para conferência com o valor pago.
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

-- FATO PEDIDOS: grão = 1 linha por pedido, garantido pela chave primária.
-- Entrega, atraso, avaliação e pagamento nascem aqui. Separar este grão
-- do grão de itens evita contar o mesmo pedido várias vezes nas métricas
-- de entrega e atraso. Pagamento principal é o de maior valor, para o mix
-- de pagamento contar cada pedido uma vez; valor_pago soma todos os
-- pagamentos. receita_pedido e frete_pedido já vêm agregados dos itens,
-- para KPI de ticket e receita por UF sem juntar o fato de itens. Flags
-- entregue e atrasado em 0/1: a média da flag é a taxa. Nota nula
-- significa 'não avaliado', diferente de nota zero.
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

-- Índices nos caminhos de junção e filtro mais usados pelas consultas
-- (data e produto nos itens, data nos pedidos): carga é em lote, então
-- o custo de manter índice na escrita é pequeno diante do ganho de
-- leitura no dashboard e nas consultas de negócio.
CREATE INDEX IF NOT EXISTS idx_itens_data    ON fato_itens(data_compra);
CREATE INDEX IF NOT EXISTS idx_itens_produto ON fato_itens(product_id);
CREATE INDEX IF NOT EXISTS idx_pedidos_data  ON fato_pedidos(data_compra);
