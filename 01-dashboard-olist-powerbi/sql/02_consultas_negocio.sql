-- ============================================================
-- Projeto 01 — Consultas de negócio do dashboard Olist
-- 'sql/02_consultas_negocio.sql'
--
-- Objetivo:
--   Responder às perguntas de negócio do dashboard diretamente no modelo
--   estrela, com as mesmas definições dos KPIs de
--   'dados/processados/resultados.json' e das medidas DAX, para SQL,
--   Power BI e documentação nunca divergirem.
--
-- Entradas:
--   Tabelas dim_data, dim_cliente, dim_produto, dim_vendedor, dim_status,
--   fato_itens e fato_pedidos de 'dados/processados/olist_estrela.db',
--   criadas por 'sql/01_criar_modelo_estrela.sql' e carregadas por
--   'dados/construir_modelo.py'. Testado em SQLite.
--
-- Saídas:
--   12 consultas somente de leitura (Q1 a Q12); nenhuma altera dados.
--
-- Definições aplicadas em todas as consultas de receita:
--   - Pedido válido: delivered/shipped/invoiced/approved. Exclui
--     canceled, unavailable, created e processing, que não geraram
--     receita efetiva.
--   - Receita = preço dos itens, sem frete. Frete é medida separada,
--     para o custo logístico não inflar a receita de mercadoria.
--   - Cada consulta usa o grão certo: categoria e vendedor no fato de
--     itens; entrega, atraso, avaliação e pagamento no fato de pedidos.
-- ============================================================

-- Q1. KPIs principais do dashboard.
-- Grão do pedido, com receita_pedido já agregada dos itens: nenhum join
-- com fato_itens, logo nenhum pedido é multiplicado. COUNT(DISTINCT)
-- é defensivo e deixa a intenção explícita. Ticket médio é receita
-- sobre pedidos válidos, na mesma definição do KPI publicado.
SELECT
    COUNT(DISTINCT p.order_id)              AS pedidos_validos,
    ROUND(SUM(p.receita_pedido), 2)         AS receita_sem_frete,
    ROUND(SUM(p.frete_pedido), 2)           AS frete_total,
    ROUND(SUM(p.receita_pedido) / COUNT(DISTINCT p.order_id), 2) AS ticket_medio
FROM fato_pedidos p
WHERE p.order_status IN ('delivered','shipped','invoiced','approved');

-- Q2. Receita e pedidos por mês (série temporal).
-- ano_mes vem de dim_data e ordena cronologicamente como texto AAAA-MM.
-- Mês sem pedido válido não aparece no resultado: para série com zeros
-- explícitos, partir de dim_data com LEFT JOIN.
SELECT d.ano_mes,
       COUNT(DISTINCT p.order_id)      AS pedidos,
       ROUND(SUM(p.receita_pedido), 2) AS receita
FROM fato_pedidos p
JOIN dim_data d ON d.data = p.data_compra
WHERE p.order_status IN ('delivered','shipped','invoiced','approved')
GROUP BY d.ano_mes
ORDER BY d.ano_mes;

-- Q3. Top 10 categorias por receita.
-- Categoria só existe no grão do item, por isso fato_itens: COUNT(*)
-- aqui conta itens vendidos, não pedidos. preco_medio_item é a média
-- simples por item, leitura de posicionamento de preço da categoria.
SELECT pr.categoria,
       COUNT(*)                        AS itens_vendidos,
       ROUND(SUM(i.receita_item), 2)   AS receita,
       ROUND(AVG(i.preco), 2)          AS preco_medio_item
FROM fato_itens i
JOIN dim_produto pr ON pr.product_id = i.product_id
WHERE i.order_status IN ('delivered','shipped','invoiced','approved')
GROUP BY pr.categoria
ORDER BY receita DESC
LIMIT 10;

-- Q4. Receita por UF do cliente, com participação percentual.
-- A função de janela SUM(...) OVER () calcula o total geral na mesma
-- passagem, sem subconsulta. Como o resultado é o top 10, as
-- participações exibidas somam menos de 100%.
SELECT c.uf_cliente,
       COUNT(DISTINCT p.order_id)      AS pedidos,
       ROUND(SUM(p.receita_pedido), 2) AS receita,
       ROUND(100.0 * SUM(p.receita_pedido) /
             SUM(SUM(p.receita_pedido)) OVER (), 2) AS participacao_pct
FROM fato_pedidos p
JOIN dim_cliente c ON c.customer_id = p.customer_id
WHERE p.order_status IN ('delivered','shipped','invoiced','approved')
GROUP BY c.uf_cliente
ORDER BY receita DESC
LIMIT 10;

-- Q5. Taxa de atraso e tempo de entrega, só entre pedidos entregues.
-- O denominador correto da taxa é quem foi entregue: pedido não
-- entregue não tem atraso observado. AVG(atrasado) sobre flag 0/1 é a
-- própria taxa; dias_entrega_media complementa com o prazo típico.
SELECT COUNT(*)                                   AS entregues,
       SUM(atrasado)                              AS atrasados,
       ROUND(100.0 * AVG(atrasado), 2)            AS taxa_atraso_pct,
       ROUND(AVG(dias_entrega), 2)                AS dias_entrega_media
FROM fato_pedidos
WHERE entregue = 1;

-- Q6. Atraso x avaliação: quanto o atraso derruba a nota.
-- COUNT(nota_avaliacao) conta só quem avaliou, porque COUNT de coluna
-- ignora nulos, enquanto COUNT(*) conta todos os entregues do grupo;
-- a média também ignora nulos, para 'não avaliado' não virar nota zero.
SELECT CASE WHEN atrasado = 1 THEN 'atrasado' ELSE 'no prazo' END AS grupo,
       COUNT(*)                        AS pedidos_entregues,
       COUNT(nota_avaliacao)           AS avaliados,
       ROUND(AVG(nota_avaliacao), 3)   AS nota_media
FROM fato_pedidos
WHERE entregue = 1
GROUP BY grupo;

-- Q7. Mix de pagamento e parcelamento médio.
-- tipo_pagamento é o pagamento principal do pedido, então cada pedido
-- entra uma vez e as participações somam 100%. Pedido sem pagamento é
-- excluído do denominador do mix pelo filtro IS NOT NULL.
SELECT tipo_pagamento,
       COUNT(*)                                   AS pedidos,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS participacao_pct,
       ROUND(AVG(parcelas), 2)                    AS parcelas_media,
       ROUND(AVG(valor_pago), 2)                  AS valor_pago_medio
FROM fato_pedidos
WHERE order_status IN ('delivered','shipped','invoiced','approved')
  AND tipo_pagamento IS NOT NULL
GROUP BY tipo_pagamento
ORDER BY pedidos DESC;

-- Q8. Clientes únicos e receita por cliente.
-- A contagem usa customer_unique_id, que identifica a pessoa; contar
-- customer_id contaria registros por pedido e subestimaria a receita
-- por cliente de quem compra mais de uma vez.
SELECT COUNT(DISTINCT c.customer_unique_id) AS clientes_unicos,
       ROUND(SUM(p.receita_pedido) / COUNT(DISTINCT c.customer_unique_id), 2)
           AS receita_por_cliente
FROM fato_pedidos p
JOIN dim_cliente c ON c.customer_id = p.customer_id
WHERE p.order_status IN ('delivered','shipped','invoiced','approved');

-- Q9. Taxa de cancelamento por mês.
-- Sem filtro de status de propósito: o denominador é todos os pedidos
-- do mês, e o numerador é o subconjunto cancelado. AVG sobre o CASE
-- 0/1 produz a taxa diretamente.
SELECT d.ano_mes,
       COUNT(*) AS pedidos,
       SUM(CASE WHEN p.order_status = 'canceled' THEN 1 ELSE 0 END) AS cancelados,
       ROUND(100.0 * AVG(CASE WHEN p.order_status = 'canceled' THEN 1 ELSE 0 END), 2)
           AS taxa_cancelamento_pct
FROM fato_pedidos p
JOIN dim_data d ON d.data = p.data_compra
GROUP BY d.ano_mes
ORDER BY d.ano_mes;

-- Q10. Top 10 vendedores por receita.
-- Vendedor só existe no grão do item; pedidos usa COUNT(DISTINCT
-- order_id) porque um pedido pode ter vários itens do mesmo vendedor
-- e deve contar uma vez.
SELECT v.seller_id, v.uf_vendedor,
       COUNT(DISTINCT i.order_id)    AS pedidos,
       ROUND(SUM(i.receita_item), 2) AS receita
FROM fato_itens i
JOIN dim_vendedor v ON v.seller_id = i.seller_id
WHERE i.order_status IN ('delivered','shipped','invoiced','approved')
GROUP BY v.seller_id, v.uf_vendedor
ORDER BY receita DESC
LIMIT 10;

-- Q11. Frete como percentual da receita, por UF: onde o frete pesa mais.
-- HAVING com mínimo de 500 pedidos evita que UF com poucos pedidos
-- distorça o ranking com percentual instável de amostra pequena.
SELECT c.uf_cliente,
       ROUND(SUM(p.receita_pedido), 2) AS receita,
       ROUND(SUM(p.frete_pedido), 2)   AS frete,
       ROUND(100.0 * SUM(p.frete_pedido) / SUM(p.receita_pedido), 2) AS frete_pct_receita
FROM fato_pedidos p
JOIN dim_cliente c ON c.customer_id = p.customer_id
WHERE p.order_status IN ('delivered','shipped','invoiced','approved')
GROUP BY c.uf_cliente
HAVING COUNT(*) >= 500
ORDER BY frete_pct_receita DESC;

-- Q12. Auditoria de qualidade: nulos e órfãos, em uma única linha.
-- Quatro subconsultas escalares quantificam pedidos sem nota, entregues
-- sem data de entrega, itens sem produto correspondente (LEFT JOIN com
-- chave nula) e pedidos sem itens. Rodar antes de confiar no painel:
-- número alto aqui invalida a leitura das consultas anteriores.
SELECT
    (SELECT COUNT(*) FROM fato_pedidos WHERE nota_avaliacao IS NULL) AS pedidos_sem_nota,
    (SELECT COUNT(*) FROM fato_pedidos WHERE entregue = 1 AND dias_entrega IS NULL)
        AS entregues_sem_data_entrega,
    (SELECT COUNT(*) FROM fato_itens i LEFT JOIN dim_produto pr
        ON pr.product_id = i.product_id WHERE pr.product_id IS NULL) AS itens_sem_produto,
    (SELECT COUNT(*) FROM fato_pedidos WHERE receita_pedido = 0) AS pedidos_sem_itens;
