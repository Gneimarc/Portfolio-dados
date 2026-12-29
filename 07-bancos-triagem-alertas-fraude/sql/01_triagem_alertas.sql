-- ============================================================================
-- Projeto 7 — Triagem e priorização de alertas de fraude (SQL)
-- Autor: Glaube Neimar Carneiro (físico e analista de dados, Curitiba/PR)
--
-- As mesmas regras do código Python ('src/triagem.py'), expressas em SQL
-- para rodar onde o alerta nasce: no banco de dados da operação. Dialeto:
-- PostgreSQL (window functions e FILTER; adapte para o seu SGBD se preciso).
--
-- Objetivo
--   Priorizar a fila de alertas abertos por perda esperada, sugerir a ação
--   de menor custo esperado e medir cobertura, saúde da fila e SLA, sem
--   exportar os alertas para fora do banco.
--
-- Entradas
--   Tabela 'alertas_fraude' (alerta com valor, score e desfecho quando
--   revisado) e tabela 'premissas_triagem' (custos da operação, uma linha).
--
-- Saídas
--   Cinco consultas: fila priorizada com justificativa, cobertura da
--   capacidade de revisão, saúde diária da fila, curva de captura
--   retrospectiva e alertas urgentes parados (SLA por risco).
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
--    Objetivo: contrato mínimo de dados para as consultas abaixo rodarem.
--    'desfecho' nulo marca alerta ainda aberto; preenchido, alimenta as
--    consultas retrospectivas. As premissas ficam em tabela própria para a
--    regra de decisão ser auditável e versionável, não constante escondida
--    no meio da consulta.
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
-- Mesmos padrões declarados em 'src/triagem.py': manter os dois lados em
-- sincronia é o que garante que SQL, CLI e app decidam igual.
CREATE TABLE IF NOT EXISTS premissas_triagem (
    custo_revisao       NUMERIC(10, 2) NOT NULL DEFAULT 15.00,
    custo_friccao       NUMERIC(10, 2) NOT NULL DEFAULT 60.00,
    multiplicador_perda NUMERIC(6, 2)  NOT NULL DEFAULT 1.00
);

-- ----------------------------------------------------------------------------
-- 1) Fila priorizada do dia: ordem de revisão + ação sugerida + justificativa
--    Objetivo: a lista que o analista trabalha, já na ordem certa.
--    Entrada: alertas abertos ('desfecho' nulo) + premissas de custo.
--    Saída: uma linha por alerta com posição, perda esperada, ação de
--    menor custo, justificativa com os três custos e cobertura acumulada.
--    Regra: ordenar por perda esperada descrescente (desempate por score);
--    a ação compara liberar/revisar/bloquear pelo custo esperado, com a
--    trava de nunca bloquear automaticamente acima de 5.000.
-- ----------------------------------------------------------------------------
-- 'premissas' isola a linha única de custos; 'pontuados' calcula, por
-- alerta aberto, a perda esperada e os custos de revisar e bloquear.
-- O CROSS JOIN é seguro porque 'premissas' tem uma linha só.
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
    -- Ordem do CASE importa no empate: liberar vence empate com as demais
    -- (não gastar analista nem friccionar cliente sem ganho), e bloquear
    -- só vence revisar se for estritamente mais barato e passar na trava.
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
    -- Cobertura acumulada: fração da perda esperada total já contida até
    -- esta posição da fila (window na mesma ordem da revisão). É o número
    -- que liga capacidade de revisão a risco coberto.
    ROUND((SUM(perda_esperada) OVER (ORDER BY perda_esperada DESC)
           / SUM(perda_esperada) OVER ())::numeric, 4) AS cobertura_acumulada
FROM pontuados
ORDER BY posicao_fila;

-- ----------------------------------------------------------------------------
-- 2) Corte pela capacidade do time: os N primeiros cobrem quanto da perda?
--    (troque 200 pela capacidade real de revisão do turno/dia)
--    Objetivo: dimensionar o turno — quanta perda esperada fica fora se o
--    time só alcança os N primeiros alertas da fila priorizada.
--    Saída: total da fila, perda contida no topo N e a fração coberta.
--    Regra: mesma ordenação da consulta 1; FILTER soma só o topo sem
--    precisar de subconsulta separada.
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
--    Objetivo: acompanhar, dia a dia, o quanto da fila revisada era ruído.
--    Entrada: alertas já revisados ('desfecho' preenchido).
--    Saída: alertas, fraudes confirmadas, falsos positivos, fração de
--    falso positivo e valor de fraude confirmado por dia.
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
--    Objetivo: provar, com o desfecho conhecido, que a ordem priorizada
--    captura o valor fraudado mais cedo que a ordem cronológica.
--    Saída: posição da fila em que cada meta de captura é atingida.
--    Regra: soma acumulada do valor de fraude na ordem de revisão,
--    normalizada pelo total; NULLIF evita divisão por zero sem fraude.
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
--    Objetivo: listar alertas abertos acima do limiar de urgência de perda
--    esperada, do maior para o menor, com o tempo de espera — a fila de
--    escalonamento do supervisor.
--    Regra: perda esperada >= 100 (limiar ajustável à operação); o tempo
--    de espera expõe o alerta urgente que a ordem cronológica enterraria.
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
