-- ============================================================================
-- Projeto 7 — Triagem e priorização de alertas de fraude (SQL)
-- Autor: Glaube Neimar Carneiro (físico e analista de dados, Curitiba/PR)
--
-- As mesmas regras do código Python (src/triagem.py), expressas em SQL para
-- rodar onde o alerta nasce: no banco de dados da operação. Dialeto:
-- PostgreSQL (window functions e FILTER; adapte para o seu SGBD se preciso).
--
-- Regra central:
--   perda_esperada = p_fraude * valor * multiplicador_perda
--   ação = menor custo esperado entre
--     liberar  -> perda_esperada
--     revisar  -> custo_revisao            (tempo do analista)
--     bloquear -> (1 - p_fraude) * custo_friccao   (cliente legítimo barrado)
-- ============================================================================

-- ----------------------------------------------------------------------------
-- 0) Estrutura mínima esperada (ajuste aos nomes reais da sua operação)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS alertas_fraude (
    alerta_id       BIGINT PRIMARY KEY,
    criado_em       TIMESTAMP NOT NULL,          -- quando o antifraude alertou
    cliente_id      BIGINT NOT NULL,
    valor           NUMERIC(14, 2) NOT NULL,     -- valor da transação
    p_fraude        DOUBLE PRECISION NOT NULL,   -- score do modelo, 0..1
    canal           TEXT,                        -- pix, cartao, boleto...
    desfecho        TEXT                         -- NULL até revisar;
);                                               -- 'fraude' | 'legitimo'

-- Premissas de custo da operação (uma linha; versionar mudanças).
CREATE TABLE IF NOT EXISTS premissas_triagem (
    custo_revisao       NUMERIC(10, 2) NOT NULL DEFAULT 15.00,
    custo_friccao       NUMERIC(10, 2) NOT NULL DEFAULT 60.00,
    multiplicador_perda NUMERIC(6, 2)  NOT NULL DEFAULT 1.00
);

-- ----------------------------------------------------------------------------
-- 1) Fila priorizada do dia: ordem de revisão + ação sugerida + justificativa
-- ----------------------------------------------------------------------------
WITH premissas AS (SELECT * FROM premissas_triagem LIMIT 1),
pontuados AS (
    SELECT
        a.alerta_id,
        a.criado_em,
        a.cliente_id,
        a.canal,
        a.valor,
        a.p_fraude,
        a.p_fraude * a.valor * p.multiplicador_perda        AS perda_esperada,
        p.custo_revisao                                     AS custo_revisar,
        (1 - a.p_fraude) * p.custo_friccao                  AS custo_bloquear
    FROM alertas_fraude a
    CROSS JOIN premissas p
    WHERE a.desfecho IS NULL                                -- só fila aberta
)
SELECT
    ROW_NUMBER() OVER (ORDER BY perda_esperada DESC, p_fraude DESC) AS posicao_fila,
    alerta_id,
    criado_em,
    cliente_id,
    canal,
    valor,
    ROUND(p_fraude::numeric, 4)        AS p_fraude,
    ROUND(perda_esperada::numeric, 2)  AS perda_esperada,
    CASE
        WHEN perda_esperada <= LEAST(custo_revisar, custo_bloquear) THEN 'liberar'
        -- Trava: acima de 5.000, nunca bloquear automaticamente (humano decide).
        WHEN custo_bloquear <= custo_revisar AND valor <= 5000      THEN 'bloquear'
        ELSE 'revisar'
    END AS acao_sugerida,
    -- Justificativa auditável, no mesmo espírito da CLI/app.
    FORMAT('P(fraude)=%s%%; valor=%s; perda esperada=%s; custos liberar=%s, revisar=%s, bloquear=%s',
           ROUND((p_fraude * 100)::numeric, 1), valor,
           ROUND(perda_esperada::numeric, 2), ROUND(perda_esperada::numeric, 2),
           custo_revisar, ROUND(custo_bloquear::numeric, 2)) AS justificativa,
    -- Cobertura acumulada: quanto da perda esperada já está acima nesta posição.
    ROUND((SUM(perda_esperada) OVER (ORDER BY perda_esperada DESC)
           / SUM(perda_esperada) OVER ())::numeric, 4) AS cobertura_acumulada
FROM pontuados
ORDER BY posicao_fila;

-- ----------------------------------------------------------------------------
-- 2) Corte pela capacidade do time: os N primeiros cobrem quanto da perda?
--    (troque 200 pela capacidade real de revisão do turno/dia)
-- ----------------------------------------------------------------------------
WITH premissas AS (SELECT * FROM premissas_triagem LIMIT 1),
fila AS (
    SELECT
        a.alerta_id,
        a.p_fraude * a.valor * p.multiplicador_perda AS perda_esperada,
        ROW_NUMBER() OVER (
            ORDER BY a.p_fraude * a.valor * p.multiplicador_perda DESC
        ) AS posicao
    FROM alertas_fraude a CROSS JOIN premissas p
    WHERE a.desfecho IS NULL
)
SELECT
    COUNT(*)                                        AS alertas_na_fila,
    ROUND(SUM(perda_esperada)::numeric, 2)          AS perda_esperada_total,
    ROUND(SUM(perda_esperada) FILTER (WHERE posicao <= 200)::numeric, 2)
                                                    AS perda_esperada_top200,
    ROUND((SUM(perda_esperada) FILTER (WHERE posicao <= 200)
           / SUM(perda_esperada))::numeric, 4)      AS cobertura_top200
FROM fila;

-- ----------------------------------------------------------------------------
-- 3) Saúde da fila (retrospectivo): taxa de falso positivo e precisão por ação
--    É o termômetro da dor: se >90% da fila é legítimo, a ordem de revisão
--    importa mais que qualquer ajuste fino de limiar.
-- ----------------------------------------------------------------------------
SELECT
    DATE_TRUNC('day', criado_em)                       AS dia,
    COUNT(*)                                           AS alertas,
    COUNT(*) FILTER (WHERE desfecho = 'fraude')        AS fraudes_confirmadas,
    COUNT(*) FILTER (WHERE desfecho = 'legitimo')      AS falsos_positivos,
    ROUND(AVG(CASE WHEN desfecho = 'legitimo' THEN 1.0 ELSE 0 END)::numeric, 4)
                                                       AS pct_falso_positivo,
    ROUND(SUM(valor) FILTER (WHERE desfecho = 'fraude')::numeric, 2)
                                                       AS valor_fraude_confirmado
FROM alertas_fraude
WHERE desfecho IS NOT NULL
GROUP BY 1
ORDER BY 1 DESC;

-- ----------------------------------------------------------------------------
-- 4) Curva de captura retrospectiva: revisando na ordem priorizada, em que
--    posição capturamos 50/80/90% do valor fraudado? (comparar com FIFO
--    trocando o ORDER BY da window para criado_em)
-- ----------------------------------------------------------------------------
WITH premissas AS (SELECT * FROM premissas_triagem LIMIT 1),
ordenados AS (
    SELECT
        a.alerta_id,
        CASE WHEN a.desfecho = 'fraude' THEN a.valor ELSE 0 END AS valor_fraude,
        ROW_NUMBER() OVER (
            ORDER BY a.p_fraude * a.valor * p.multiplicador_perda DESC
        ) AS posicao
    FROM alertas_fraude a CROSS JOIN premissas p
    WHERE a.desfecho IS NOT NULL
),
acumulado AS (
    SELECT
        posicao,
        SUM(valor_fraude) OVER (ORDER BY posicao)
            / NULLIF(SUM(valor_fraude) OVER (), 0) AS pct_valor_capturado
    FROM ordenados
)
SELECT
    MIN(posicao) FILTER (WHERE pct_valor_capturado >= 0.50) AS alertas_p_50pct_valor,
    MIN(posicao) FILTER (WHERE pct_valor_capturado >= 0.80) AS alertas_p_80pct_valor,
    MIN(posicao) FILTER (WHERE pct_valor_capturado >= 0.90) AS alertas_p_90pct_valor,
    COUNT(*)                                                AS total_alertas
FROM acumulado;

-- ----------------------------------------------------------------------------
-- 5) SLA por risco: alertas de alta perda esperada esperando há muito tempo
--    são o vazamento silencioso da fila cronológica.
-- ----------------------------------------------------------------------------
WITH premissas AS (SELECT * FROM premissas_triagem LIMIT 1)
SELECT
    a.alerta_id,
    a.criado_em,
    EXTRACT(EPOCH FROM (NOW() - a.criado_em)) / 60 AS minutos_esperando,
    a.valor,
    ROUND(a.p_fraude::numeric, 4) AS p_fraude,
    ROUND((a.p_fraude * a.valor * p.multiplicador_perda)::numeric, 2)
        AS perda_esperada
FROM alertas_fraude a CROSS JOIN premissas p
WHERE a.desfecho IS NULL
  AND a.p_fraude * a.valor * p.multiplicador_perda >= 100   -- limiar de urgência
ORDER BY perda_esperada DESC;
