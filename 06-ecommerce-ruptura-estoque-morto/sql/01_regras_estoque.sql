-- =====================================================================
-- Projeto 6 — Regras de ruptura / estoque morto em SQL (equivalente ao
-- src/ferramenta.py, para rodar direto no banco do ERP/BI).
-- Dialeto: SQLite (testado em tests/test_sql_equivalente.py); a sintaxe
-- de CTE/CASE porta para PostgreSQL/MySQL com ajustes mínimos.
-- Tabela de entrada esperada: entrada_skus (ver dados/entrada_skus.csv)
--   sku, categoria, vendas_30d, vendas_90d, vendas_180d, dias_sem_venda,
--   preco_medio, sigma_demanda_dia, estoque_atual, estoque_em_transito,
--   custo_unitario, lead_time_dias
-- =====================================================================

WITH base AS (
    SELECT
        *,
        vendas_180d / 180.0                                   AS demanda_dia,
        preco_medio - custo_unitario                          AS margem_unitaria,
        estoque_atual + estoque_em_transito                   AS estoque_disponivel,
        estoque_atual * custo_unitario                        AS capital_imobilizado,
        vendas_180d * preco_medio                             AS receita_180d
    FROM entrada_skus
),
abc AS (
    SELECT
        *,
        CASE
            WHEN (SUM(receita_180d) OVER (ORDER BY receita_180d DESC) - receita_180d)
                 / SUM(receita_180d) OVER () < 0.80 THEN 'A'
            WHEN (SUM(receita_180d) OVER (ORDER BY receita_180d DESC) - receita_180d)
                 / SUM(receita_180d) OVER () < 0.95 THEN 'B'
            ELSE 'C'
        END AS curva_abc
    FROM base
),
metricas AS (
    SELECT
        *,
        CASE WHEN demanda_dia > 0 THEN estoque_atual / demanda_dia END AS cobertura_dias,
        -- nível de serviço por curva: A=95% (z=1,645), B=90% (1,282), C=85% (1,036)
        (CASE curva_abc WHEN 'A' THEN 1.645 WHEN 'B' THEN 1.282 ELSE 1.036 END)
            * sigma_demanda_dia * SQRT(lead_time_dias)        AS estoque_seguranca,
        CASE
            WHEN dias_sem_venda >= 180 AND estoque_atual > 0 THEN 'morto'
            WHEN dias_sem_venda >= 90  AND estoque_atual > 0 THEN 'parado'
            WHEN demanda_dia > 0 AND estoque_atual / demanda_dia > 180 THEN 'excesso'
            ELSE 'saudavel'
        END AS classe_estoque
    FROM abc
),
regras AS (
    SELECT
        *,
        demanda_dia * lead_time_dias + estoque_seguranca       AS ponto_reposicao
    FROM metricas
)
SELECT
    sku,
    categoria,
    curva_abc,
    classe_estoque,
    ROUND(demanda_dia, 4)          AS demanda_dia,
    ROUND(cobertura_dias, 1)       AS cobertura_dias,
    ROUND(ponto_reposicao, 2)      AS ponto_reposicao,
    ROUND(capital_imobilizado, 2)  AS capital_imobilizado,
    CASE
        -- REPOR JÁ: curva A/B, demanda recente comprovada, abaixo do ponto
        WHEN curva_abc IN ('A', 'B') AND vendas_90d >= 2
             AND estoque_disponivel <= ponto_reposicao THEN 'REPOR_JA'
        WHEN classe_estoque = 'morto' THEN 'LIQUIDAR'
        WHEN curva_abc IN ('A', 'B') AND estoque_atual >= 2
             AND ((cobertura_dias > 90 AND vendas_90d >= 1)
                  OR classe_estoque = 'parado') THEN 'PROMOVER'
        WHEN curva_abc IN ('A', 'B') AND vendas_90d >= 1
             AND cobertura_dias > 60 THEN 'PAUSAR_COMPRA'
        ELSE 'MONITORAR'
    END AS acao,
    CASE
        WHEN classe_estoque = 'morto'
            THEN ROUND(estoque_atual * preco_medio * 0.60, 2)  -- liquidação a 40% off
        WHEN curva_abc IN ('A', 'B') AND estoque_atual >= 2
             AND ((cobertura_dias > 90 AND vendas_90d >= 1)
                  OR classe_estoque = 'parado')
            THEN ROUND(MAX(estoque_atual - 60 * demanda_dia, 0) * custo_unitario, 2)
        ELSE 0
    END AS impacto_estimado_rs_parcial
    -- Nota: o impacto de REPOR_JA (falta esperada, função de perda da
    -- Normal) e o risco de ruptura ficam no Python; em SQL puro exigiriam
    -- uma UDF de CDF Normal. A classificação da ação é idêntica.
FROM regras
ORDER BY capital_imobilizado DESC;
