-- ============================================================
-- Consultas de negocio (testadas em SQLite sobre olist_estrela.db)
-- Definicao de pedido valido: delivered/shipped/invoiced/approved
-- (exclui canceled, unavailable, created, processing).
-- Receita = preco dos itens, SEM frete. Frete e medida separada.
-- ============================================================

-- Q1. KPIs principais do dashboard
SELECT
    COUNT(DISTINCT p.order_id)              AS pedidos_validos,
    ROUND(SUM(p.receita_pedido), 2)         AS receita_sem_frete,
    ROUND(SUM(p.frete_pedido), 2)           AS frete_total,
    ROUND(SUM(p.receita_pedido) / COUNT(DISTINCT p.order_id), 2) AS ticket_medio
FROM fato_pedidos p
WHERE p.order_status IN ('delivered','shipped','invoiced','approved');

-- Q2. Receita e pedidos por mes (serie temporal)
SELECT d.ano_mes,
       COUNT(DISTINCT p.order_id)      AS pedidos,
       ROUND(SUM(p.receita_pedido), 2) AS receita
FROM fato_pedidos p
JOIN dim_data d ON d.data = p.data_compra
WHERE p.order_status IN ('delivered','shipped','invoiced','approved')
GROUP BY d.ano_mes
ORDER BY d.ano_mes;

-- Q3. Top 10 categorias por receita (grao de item!)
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

-- Q4. Receita por UF do cliente + participacao (%)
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

-- Q5. Taxa de atraso e tempo de entrega (so pedidos entregues)
SELECT COUNT(*)                                   AS entregues,
       SUM(atrasado)                              AS atrasados,
       ROUND(100.0 * AVG(atrasado), 2)            AS taxa_atraso_pct,
       ROUND(AVG(dias_entrega), 2)                AS dias_entrega_media
FROM fato_pedidos
WHERE entregue = 1;

-- Q6. Atraso x avaliacao: o atraso derruba a nota?
SELECT CASE WHEN atrasado = 1 THEN 'atrasado' ELSE 'no prazo' END AS grupo,
       COUNT(*)                        AS pedidos_entregues,
       COUNT(nota_avaliacao)           AS avaliados,
       ROUND(AVG(nota_avaliacao), 3)   AS nota_media
FROM fato_pedidos
WHERE entregue = 1
GROUP BY grupo;

-- Q7. Mix de pagamento e parcelamento medio no cartao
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

-- Q8. Clientes unicos e receita por cliente (customer_unique_id!)
SELECT COUNT(DISTINCT c.customer_unique_id) AS clientes_unicos,
       ROUND(SUM(p.receita_pedido) / COUNT(DISTINCT c.customer_unique_id), 2)
           AS receita_por_cliente
FROM fato_pedidos p
JOIN dim_cliente c ON c.customer_id = p.customer_id
WHERE p.order_status IN ('delivered','shipped','invoiced','approved');

-- Q9. Taxa de cancelamento por mes
SELECT d.ano_mes,
       COUNT(*) AS pedidos,
       SUM(CASE WHEN p.order_status = 'canceled' THEN 1 ELSE 0 END) AS cancelados,
       ROUND(100.0 * AVG(CASE WHEN p.order_status = 'canceled' THEN 1 ELSE 0 END), 2)
           AS taxa_cancelamento_pct
FROM fato_pedidos p
JOIN dim_data d ON d.data = p.data_compra
GROUP BY d.ano_mes
ORDER BY d.ano_mes;

-- Q10. Top 10 vendedores por receita
SELECT v.seller_id, v.uf_vendedor,
       COUNT(DISTINCT i.order_id)    AS pedidos,
       ROUND(SUM(i.receita_item), 2) AS receita
FROM fato_itens i
JOIN dim_vendedor v ON v.seller_id = i.seller_id
WHERE i.order_status IN ('delivered','shipped','invoiced','approved')
GROUP BY v.seller_id, v.uf_vendedor
ORDER BY receita DESC
LIMIT 10;

-- Q11. Frete como % da receita, por UF (onde o frete pesa mais)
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

-- Q12. Auditoria de qualidade: nulos e orfaos (rode antes de confiar no painel)
SELECT
    (SELECT COUNT(*) FROM fato_pedidos WHERE nota_avaliacao IS NULL) AS pedidos_sem_nota,
    (SELECT COUNT(*) FROM fato_pedidos WHERE entregue = 1 AND dias_entrega IS NULL)
        AS entregues_sem_data_entrega,
    (SELECT COUNT(*) FROM fato_itens i LEFT JOIN dim_produto pr
        ON pr.product_id = i.product_id WHERE pr.product_id IS NULL) AS itens_sem_produto,
    (SELECT COUNT(*) FROM fato_pedidos WHERE receita_pedido = 0) AS pedidos_sem_itens;
