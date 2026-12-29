-- =====================================================================
-- Regras de ruptura / estoque morto em SQL
--
-- Objetivo
-- --------
-- Reproduzir, direto no banco do ERP/BI, a classificação de ações do
-- motor em Python ('src/ferramenta.py'): curva ABC, classe de estoque,
-- ponto de reposição e ação primária por SKU (REPOR_JA, LIQUIDAR,
-- PROMOVER, PAUSAR_COMPRA ou MONITORAR), com o impacto estimado das
-- ações que a aritmética SQL expressa sem função estatística externa.
-- A equivalência da classificação com o Python é provada por
-- 'tests/test_sql_equivalente.py' sobre a entrada completa.
--
-- Entradas
-- --------
-- Tabela 'entrada_skus' (ver 'dados/entrada_skus.csv'), uma linha por
-- SKU, com as colunas: sku, categoria, vendas_30d, vendas_90d,
-- vendas_180d, dias_sem_venda, preco_medio, sigma_demanda_dia,
-- estoque_atual, estoque_em_transito, custo_unitario, lead_time_dias.
-- Os limiares de política são os padrões de 'Parametros' em
-- 'src/ferramenta.py' (morto aos 180 dias, parado aos 90, promover
-- acima de 90 dias de cobertura, pausar acima de 60, liquidação a 40%
-- de desconto); ajustar a política exige ajustar os dois lados e rodar
-- o teste de equivalência.
--
-- Saídas
-- ------
-- Uma linha por SKU com curva ABC, classe de estoque, demanda diária,
-- cobertura em dias, ponto de reposição, capital imobilizado, ação e
-- impacto estimado parcial, ordenada do maior para o menor capital
-- imobilizado. Dialeto: SQLite (o do teste de equivalência); a sintaxe
-- de CTE/CASE porta para PostgreSQL/MySQL com ajustes mínimos.
-- =====================================================================

-- Etapa 1 — base: métricas elementares por SKU.
-- Demanda diária pela média de 180 dias, mesma definição do Python: a
-- validação em holdout mostrou que ponderar recência enviesa a previsão
-- para cima nesta loja. Estoque disponível soma o trânsito porque
-- mercadoria a caminho já cobre parte da demanda do lead time e não
-- deve disparar compra duplicada. Receita de 180 dias é a base da curva
-- ABC da etapa seguinte.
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
-- Etapa 2 — curva ABC pela receita de 180 dias.
-- A classe é decidida pelo acumulado ANTES do SKU (soma acumulada menos
-- a receita do próprio SKU): quem cruza os 80% da receita ainda é A, e
-- quem cruza os 95% ainda é B. Sem subtrair a própria receita, o SKU
-- que fecha a faixa cairia de classe justamente por ser grande,
-- perdendo nível de serviço na etapa seguinte.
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
-- Etapa 3 — cobertura, estoque de segurança e classe de estoque.
-- Cobertura só existe com demanda positiva; sem giro, retorna nulo e a
-- classificação passa a depender de dias sem venda, como no Python.
-- Estoque de segurança = z · sigma · raiz do lead time, com nível de
-- serviço por curva: proteger a cauda C no mesmo nível da A
-- imobilizaria capital onde a ruptura custa pouco. Classe de estoque:
-- morto e parado olham para o passado (tempo sem venda, com estoque em
-- mãos); excesso olha para o futuro (vende, mas há mais de 180 dias de
-- cobertura); o restante é saudável.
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
-- Etapa 4 — ponto de reposição.
-- Demanda esperada durante o lead time mais o estoque de segurança:
-- abaixo desse nível de estoque disponível, a probabilidade de romper
-- antes de a reposição chegar supera o risco aceito para a curva.
regras AS (
    SELECT
        *,
        demanda_dia * lead_time_dias + estoque_seguranca       AS ponto_reposicao
    FROM metricas
)
-- Saída: ação primária exclusiva, na ordem de prioridade do CASE.
-- A ordem dos WHEN é a regra de desempate: repor antes de liquidar
-- (SKU morto não repõe), liquidar antes de promover, promover antes de
-- pausar compra. REPOR, PROMOVER e PAUSAR exigem curva A/B e demanda
-- recente comprovada porque cobertura de cauda longa é ruído, e repor
-- cauda sem giro é como o estoque morto nasce; SKU C é tratado por dias
-- sem venda, via classe de estoque.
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
        -- REPOR_JA: curva A/B, demanda recente comprovada (vendas_90d >= 2)
        -- e estoque disponível no ponto de reposição ou abaixo dele.
        WHEN curva_abc IN ('A', 'B') AND vendas_90d >= 2
             AND estoque_disponivel <= ponto_reposicao THEN 'REPOR_JA'
        -- LIQUIDAR: estoque morto (180+ dias sem venda, com unidades em
        -- mãos); esperar não recupera a venda, só mantém o capital preso.
        WHEN classe_estoque = 'morto' THEN 'LIQUIDAR'
        -- PROMOVER: SKU A/B com pelo menos 2 unidades, cobertura acima de
        -- 90 dias ainda girando, ou já parado — promoção para liberar o
        -- excedente antes de ele virar estoque morto.
        WHEN curva_abc IN ('A', 'B') AND estoque_atual >= 2
             AND ((cobertura_dias > 90 AND vendas_90d >= 1)
                  OR classe_estoque = 'parado') THEN 'PROMOVER'
        -- PAUSAR_COMPRA: cobertura acima de 60 dias em SKU A/B com giro
        -- recente; não é problema de venda, é compra que deve esperar o
        -- estoque baixar.
        WHEN curva_abc IN ('A', 'B') AND vendas_90d >= 1
             AND cobertura_dias > 60 THEN 'PAUSAR_COMPRA'
        -- MONITORAR: nenhuma regra disparou; o SKU segue na rotina sem
        -- ação nesta revisão.
        ELSE 'MONITORAR'
    END AS acao,
    CASE
        -- Impacto de LIQUIDAR: receita potencial da liquidação a 40% de
        -- desconto sobre o preço médio — o caixa que volta se vender tudo.
        WHEN classe_estoque = 'morto'
            THEN ROUND(estoque_atual * preco_medio * 0.60, 2)  -- liquidação a 40% off
        -- Impacto de PROMOVER: capital excedente acima de 60 dias de
        -- cobertura, a custo — o montante preso que a promoção precisa
        -- liberar. MAX(..., 0) impede excedente negativo para SKU parado
        -- com cobertura já abaixo do teto.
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
