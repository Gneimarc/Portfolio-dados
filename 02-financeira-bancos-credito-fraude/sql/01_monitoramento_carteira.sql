-- Projeto 2 — Monitoramento de carteira de crédito (PostgreSQL)
-- Pressupõe a tabela carteira_scored carregada de dados/carteira_scored.csv
-- (gerada por src/analise_credito.py). Em produção, prob_mau viria do modelo
-- em operação e mau_pagador seria o atraso observado (ex.: 90+ dias).

-- 1) Inadimplência por faixa de risco: o modelo separa bem?
--    Esperado: taxa real crescente de A para D (calibração/ordenação).
SELECT faixa_risco,
       COUNT(*)                              AS clientes,
       ROUND(AVG(mau_pagador), 4)            AS taxa_inadimplencia,
       SUM(valor_credito)                    AS exposicao_total,
       ROUND(AVG(prob_mau_cv), 4)            AS prob_media_prevista
FROM carteira_scored
GROUP BY faixa_risco
ORDER BY faixa_risco;

-- 2) Perda esperada (EL = PD x LGD x EAD) por faixa.
--    PD = probabilidade média de inadimplência; LGD assumida de 50%;
--    EAD = valor do crédito. É a conta que o banco provisiona (PDD).
SELECT faixa_risco,
       COUNT(*) AS clientes,
       ROUND(SUM(prob_mau_cv * 0.50 * valor_credito), 2) AS perda_esperada
FROM carteira_scored
GROUP BY faixa_risco
ORDER BY faixa_risco;

-- 3) Simulação de política de cutoff: aprovar só prob_mau < corte.
--    Mostra aprovação, inadimplência da carteira aprovada e custo 5:1.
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

-- 4) Concentração de exposição nos piores scores (risco de cauda).
SELECT faixa_risco,
       ROUND(100.0 * SUM(valor_credito) / SUM(SUM(valor_credito)) OVER (), 2)
           AS pct_exposicao
FROM carteira_scored
GROUP BY faixa_risco
ORDER BY faixa_risco;

-- 5) Alerta operacional: clientes aprovados com prob alta (revisar manualmente).
SELECT conta_corrente, historico_credito, duracao_meses, valor_credito,
       idade, ROUND(prob_mau_cv, 3) AS prob_mau, score_0_1000, faixa_risco
FROM carteira_scored
WHERE prob_mau_cv >= 0.40
ORDER BY prob_mau_cv DESC
LIMIT 20;

-- 6) Safra (vintage): inadimplência por duração contratada — proxy de safra
--    nesta base sem data de concessão. Em produção, agrupar por mês de safra
--    e acompanhar a curva de atraso mês a mês.
SELECT duracao_meses,
       COUNT(*) AS clientes,
       ROUND(AVG(mau_pagador), 4) AS taxa_inadimplencia
FROM carteira_scored
GROUP BY duracao_meses
ORDER BY duracao_meses;
