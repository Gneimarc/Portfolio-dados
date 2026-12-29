-- ============================================================
-- Projeto 2 — Monitoramento de carteira de crédito (PostgreSQL)
-- 'sql/01_monitoramento_carteira.sql'
--
-- Objetivo:
--   Monitorar a carteira pontuada pelo modelo de risco: calibração das
--   faixas, perda esperada para provisão, simulação de política de
--   cutoff, concentração de exposição, fila de revisão manual e safra.
--
-- Entradas:
--   Tabela carteira_scored, carregada de 'dados/carteira_scored.csv',
--   gerado por 'src/analise_credito.py', com probabilidade prevista de
--   mau pagador (prob_mau_cv, fora da dobra de validação), score de 0 a
--   1.000, faixa de risco A a D, valor do crédito e o desfecho observado
--   mau_pagador. Em operação, a probabilidade viria do modelo em produção
--   e mau_pagador seria o atraso observado, por exemplo 90+ dias.
--
-- Saídas:
--   6 consultas somente de leitura; nenhuma altera a carteira.
--
-- Convenções:
--   - Dialeto PostgreSQL (generate_series, FILTER, conversão com ::int).
--   - Custo assimétrico 5:1 da UCI: aprovar mau pagador custa 5, recusar
--     bom pagador custa 1, a mesma matriz de 'src/analise_credito.py'.
--   - LGD de 50% é premissa explícita da perda esperada, não estimativa
--     da base; variar a premissa muda a provisão proporcionalmente.
-- ============================================================

-- 1) Inadimplência por faixa de risco: o modelo separa bem?
--    Taxa real crescente de A para D evidencia ordenação de risco; a
--    probabilidade média prevista ao lado da taxa real mostra a
--    calibração faixa a faixa. exposicao_total dimensiona quanto de
--    crédito está em cada faixa, não só quantos clientes.
SELECT faixa_risco,
       COUNT(*)                              AS clientes,
       ROUND(AVG(mau_pagador), 4)            AS taxa_inadimplencia,
       SUM(valor_credito)                    AS exposicao_total,
       ROUND(AVG(prob_mau_cv), 4)            AS prob_media_prevista
FROM carteira_scored
GROUP BY faixa_risco
ORDER BY faixa_risco;

-- 2) Perda esperada (EL = PD x LGD x EAD) por faixa, base da provisão.
--    PD é a probabilidade prevista de cada cliente, LGD assumida de 50%
--    e EAD o valor do crédito. O produto é calculado cliente a cliente e
--    somado, preservando a heterogeneidade dentro da faixa, em vez de
--    aplicar a PD média sobre a exposição total.
SELECT faixa_risco,
       COUNT(*) AS clientes,
       ROUND(SUM(prob_mau_cv * 0.50 * valor_credito), 2) AS perda_esperada
FROM carteira_scored
GROUP BY faixa_risco
ORDER BY faixa_risco;

-- 3) Simulação de política de cutoff: aprovar só prob_mau abaixo do corte.
--    generate_series monta a grade de cortes e o CROSS JOIN aplica cada
--    política sobre a mesma carteira, tornando os cenários comparáveis.
--    FILTER restringe a inadimplência aos aprovados de cada corte, que é
--    a carteira que efetivamente entraria. O custo 5:1 mostra o ponto em
--    que apertar o corte deixa de compensar.
WITH cortes AS (SELECT generate_series(0.10, 0.90, 0.10) AS corte)
SELECT c.corte,
       ROUND(AVG((p.prob_mau_cv < c.corte)::int), 4)              AS taxa_aprovacao,
       ROUND(AVG(p.mau_pagador) FILTER (WHERE p.prob_mau_cv < c.corte), 4)
                                                                  AS inadimplencia_aprovados,
       SUM(CASE WHEN p.prob_mau_cv <  c.corte AND p.mau_pagador = 1 THEN 5
                WHEN p.prob_mau_cv >= c.corte AND p.mau_pagador = 0 THEN 1
                ELSE 0 END)                                       AS custo_5_para_1
FROM cortes c CROSS JOIN carteira_scored p
GROUP BY c.corte
ORDER BY c.corte;

-- 4) Concentração de exposição por faixa (risco de cauda).
-- A função de janela SUM(...) OVER () dá o total da carteira na mesma
-- passagem. Participação alta nas faixas C e D significa que poucos
-- clientes concentram a perda potencial, mesmo com inadimplência média
-- sob controle.
SELECT faixa_risco,
       ROUND(100.0 * SUM(valor_credito) / SUM(SUM(valor_credito)) OVER (), 2)
           AS pct_exposicao
FROM carteira_scored
GROUP BY faixa_risco
ORDER BY faixa_risco;

-- 5) Alerta operacional: clientes com probabilidade alta para revisão
-- manual antes de qualquer aprovação. Ordenado do maior risco para o
-- menor e limitado a 20 linhas, tamanho de fila tratável por analista;
-- as colunas exibidas são o contexto mínimo da decisão (conta,
-- histórico, duração, valor, idade, probabilidade, score e faixa).
SELECT conta_corrente, historico_credito, duracao_meses, valor_credito,
       idade, ROUND(prob_mau_cv, 3) AS prob_mau, score_0_1000, faixa_risco
FROM carteira_scored
WHERE prob_mau_cv >= 0.40
ORDER BY prob_mau_cv DESC
LIMIT 20;

-- 6) Safra (vintage): inadimplência por duração contratada.
--    A base não tem data de concessão, então a duração é o proxy de safra
--    disponível e também variável de risco por si: prazo maior expõe o
--    crédito por mais tempo. Em operação, agrupar por mês de concessão e
--    acompanhar a curva de atraso mês a mês de cada safra. Grupos com
--    poucos clientes pedem cautela na leitura da taxa.
SELECT duracao_meses,
       COUNT(*) AS clientes,
       ROUND(AVG(mau_pagador), 4) AS taxa_inadimplencia
FROM carteira_scored
GROUP BY duracao_meses
ORDER BY duracao_meses;
