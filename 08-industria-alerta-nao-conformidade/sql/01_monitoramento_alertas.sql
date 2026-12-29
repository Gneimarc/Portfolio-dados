-- ============================================================================
-- Monitoramento de alerta precoce de não conformidade (PostgreSQL)
-- ============================================================================
-- Fluxo pensado para a fábrica:
--   1. medições em processo por lote entram em 'medicoes_processo'
--      (amostra do inspetor/operador + sensores da máquina);
--   2. a ferramenta Python pontua e grava em 'alertas_lote'
--      (escore, semáforo, ação recomendada, custo estimado);
--   3. a inspeção final grava o desfecho em 'inspecao_final';
--   4. as consultas abaixo fecham o ciclo: o alerta acertou? com quanta
--      antecedência? quanto custou / quanto evitou? por turno e linha?
-- Sem o passo 4, alerta vira ruído que o chão de fábrica aprende a ignorar.
--
-- Objetivo
--   Fechar o ciclo do alerta precoce no banco da fábrica: fila do turno,
--   precisão/recall por turno, antecedência por ciclo de ferramenta, custo
--   semanal da não conformidade e revisão dos falsos negativos.
--
-- Entradas
--   Tabelas 'medicoes_processo', 'alertas_lote' e 'inspecao_final',
--   ligadas pela chave 'lote' (estrutura criada abaixo).
--
-- Saídas
--   Cinco consultas de monitoramento, uma por pergunta operacional:
--   o que está em risco agora, o alerta acerta, com quanta antecedência,
--   quanto custa e onde ele falhou.
-- ============================================================================

-- Medições em processo: o que existe ANTES da inspeção final. É a tabela
-- de entrada da pontuação; nenhuma coluna daqui depende do desfecho.
CREATE TABLE IF NOT EXISTS medicoes_processo (
    lote                    INTEGER PRIMARY KEY,
    turno                   CHAR(1)      NOT NULL,          -- A / B / C
    linha                   VARCHAR(10)  NOT NULL,
    ciclo_ferramenta        INTEGER      NOT NULL,
    media_amostra_mm        NUMERIC(8,4) NOT NULL,          -- amostra em processo
    desvio_amostra_mm       NUMERIC(8,4) NOT NULL,
    temperatura_c           NUMERIC(6,1),
    vibracao_mm_s           NUMERIC(6,2),
    desgaste_ferramenta_pct NUMERIC(5,1),
    registrado_em           TIMESTAMP    NOT NULL DEFAULT now()
);

-- Alertas pontuados pela ferramenta: escore, subescores e ação. Guardar os
-- subescores permite auditar depois por que o alerta disparou; o CHECK
-- fixa o vocabulário do semáforo. 'acao_executada' registra se o turno
-- de fato agiu, separando qualidade do alerta de adesão da operação.
CREATE TABLE IF NOT EXISTS alertas_lote (
    lote                       INTEGER PRIMARY KEY REFERENCES medicoes_processo(lote),
    escore_risco               NUMERIC(5,1) NOT NULL,       -- 0 a 100
    semaforo                   VARCHAR(10)  NOT NULL CHECK (semaforo IN ('verde','amarelo','vermelho')),
    sub_margem                 NUMERIC(5,1),
    sub_ewma                   NUMERIC(5,1),
    sub_tendencia              NUMERIC(5,1),
    sub_sensores               NUMERIC(5,1),
    frac_defeituosa_esperada   NUMERIC(6,4),
    custo_se_nc_final_rs       NUMERIC(12,2),
    custo_acao_rs              NUMERIC(12,2),
    acao_recomendada           TEXT,
    acao_executada             BOOLEAN      NOT NULL DEFAULT FALSE,
    pontuado_em                TIMESTAMP    NOT NULL DEFAULT now()
);

-- Inspeção final: o desfecho, conhecido só no fim. A fração fora de
-- especificação é coluna gerada para nunca divergir da contagem de
-- defeituosas; 'lote_nao_conforme' aplica o critério declarado (> 2%).
CREATE TABLE IF NOT EXISTS inspecao_final (
    lote                        INTEGER PRIMARY KEY REFERENCES medicoes_processo(lote),
    pecas_lote                  INTEGER NOT NULL,
    defeituosas                 INTEGER NOT NULL,
    frac_fora_espec             NUMERIC(6,4) GENERATED ALWAYS AS
                                (defeituosas::numeric / NULLIF(pecas_lote, 0)) STORED,
    lote_nao_conforme           BOOLEAN NOT NULL,           -- critério: > 2% fora
    custo_retrabalho_refugo_rs  NUMERIC(12,2),
    inspecionado_em             TIMESTAMP NOT NULL DEFAULT now()
);

-- ----------------------------------------------------------------------------
-- 1) Fila do turno: lotes em risco AGORA, antes da inspeção final
--    Objetivo: a lista acionável do turno, do maior risco para o menor.
--    Regra: semáforo amarelo/vermelho e ainda sem registro na inspeção
--    final (LEFT JOIN com desfecho nulo é o anti-join dos lotes abertos).
-- ----------------------------------------------------------------------------
SELECT m.lote, m.turno, m.linha, a.escore_risco, a.semaforo,
       a.frac_defeituosa_esperada, a.custo_se_nc_final_rs, a.acao_recomendada
FROM alertas_lote a
JOIN medicoes_processo m USING (lote)
LEFT JOIN inspecao_final f USING (lote)
WHERE a.semaforo IN ('amarelo', 'vermelho')
  AND f.lote IS NULL                       -- ainda não passou pela inspeção final
ORDER BY a.escore_risco DESC;

-- ----------------------------------------------------------------------------
-- 2) O alerta está acertando? Precisão/recall por turno (últimos 30 dias)
--    Precisão no horizonte de 3 lotes: alerta seguido de NC no lote ou nos
--    3 seguintes conta como acerto — alerta precoce não é falso positivo.
--    Objetivo: qualidade do alerta por turno, para separar problema de
--    regra de problema de operação em um turno específico.
--    Regra: EXISTS testa o horizonte sem duplicar linhas do lote; NULLIF
--    protege os denominadores quando um turno não teve alerta ou NC.
-- ----------------------------------------------------------------------------
WITH base AS (
    SELECT m.lote, m.turno,
           (a.semaforo <> 'verde') AS alerta,
           f.lote_nao_conforme     AS nc,
           EXISTS (SELECT 1 FROM inspecao_final f2
                   WHERE f2.lote BETWEEN m.lote AND m.lote + 3
                     AND f2.lote_nao_conforme) AS nc_horizonte_3
    FROM medicoes_processo m
    JOIN alertas_lote a USING (lote)
    JOIN inspecao_final f USING (lote)
    WHERE m.registrado_em >= now() - INTERVAL '30 days'
)
SELECT turno,
       COUNT(*)                                                   AS lotes,
       SUM(nc::int)                                               AS lotes_nc,
       SUM(alerta::int)                                           AS alertas,
       ROUND(AVG((alerta AND nc)::int)::numeric
             / NULLIF(AVG(alerta::int), 0), 3)                    AS precisao_mesmo_lote,
       ROUND(SUM((alerta AND nc_horizonte_3)::int)::numeric
             / NULLIF(SUM(alerta::int), 0), 3)                    AS precisao_horizonte_3,
       ROUND(SUM((alerta AND nc)::int)::numeric
             / NULLIF(SUM(nc::int), 0), 3)                        AS recall_alerta
FROM base
GROUP BY turno
ORDER BY turno;

-- ----------------------------------------------------------------------------
-- 3) Antecedência por ciclo de ferramenta: quantos lotes antes da 1ª
--    reprovação o alerta já tinha disparado?
--    Objetivo: medir o 'precoce' do alerta ciclo a ciclo de desgaste.
--    Regra: primeiro lote NC e primeiro lote alertado de cada ciclo; o
--    LEFT JOIN mantém no resultado o ciclo sem alerta prévio (antecedência
--    nula), que é exatamente o ciclo a investigar.
-- ----------------------------------------------------------------------------
WITH primeiro_nc AS (
    SELECT m.ciclo_ferramenta, MIN(m.lote) AS lote_primeiro_nc
    FROM medicoes_processo m
    JOIN inspecao_final f USING (lote)
    WHERE f.lote_nao_conforme
    GROUP BY m.ciclo_ferramenta
),
primeiro_alerta AS (
    SELECT m.ciclo_ferramenta, MIN(m.lote) AS lote_primeiro_alerta
    FROM medicoes_processo m
    JOIN alertas_lote a USING (lote)
    WHERE a.semaforo <> 'verde'
    GROUP BY m.ciclo_ferramenta
)
SELECT n.ciclo_ferramenta, n.lote_primeiro_nc, a.lote_primeiro_alerta,
       n.lote_primeiro_nc - a.lote_primeiro_alerta AS antecedencia_lotes
FROM primeiro_nc n
LEFT JOIN primeiro_alerta a USING (ciclo_ferramenta)
ORDER BY n.ciclo_ferramenta;

-- ----------------------------------------------------------------------------
-- 4) Custo da não conformidade por semana: o que a inspeção final pegou
--    tarde vs. o que os alertas custaram (ações executadas)
--    Objetivo: a conta semanal para a gestão — custo tardio, custo das
--    ações executadas e NCs que passaram sem alerta.
--    Regra: só ações marcadas como executadas entram no custo do alerta,
--    para não cobrar intervenção que o turno não fez.
-- ----------------------------------------------------------------------------
SELECT DATE_TRUNC('week', m.registrado_em)::date        AS semana,
       COUNT(*)                                         AS lotes,
       SUM(f.lote_nao_conforme::int)                    AS lotes_nc,
       SUM(f.custo_retrabalho_refugo_rs)                AS custo_nc_tardia_rs,
       SUM(CASE WHEN a.acao_executada THEN a.custo_acao_rs ELSE 0 END)
                                                        AS custo_acoes_rs,
       SUM(CASE WHEN a.semaforo = 'verde' AND f.lote_nao_conforme
                THEN 1 ELSE 0 END)                      AS nc_sem_alerta
FROM medicoes_processo m
JOIN alertas_lote a USING (lote)
JOIN inspecao_final f USING (lote)
GROUP BY 1
ORDER BY 1;

-- ----------------------------------------------------------------------------
-- 5) NC sem alerta (falso negativo): revisar regra/limiar a cada ocorrência
--    Objetivo: listar cada reprovação que o semáforo deixou verde, com
--    medições e subescores, para a revisão de regra partir do caso real.
--    Regra: lote não conforme na inspeção final com semáforo verde.
-- ----------------------------------------------------------------------------
SELECT m.lote, m.turno, m.media_amostra_mm, m.desvio_amostra_mm,
       m.temperatura_c, m.vibracao_mm_s, a.escore_risco,
       a.sub_margem, a.sub_ewma, a.sub_tendencia, a.sub_sensores,
       f.frac_fora_espec
FROM medicoes_processo m
JOIN alertas_lote a USING (lote)
JOIN inspecao_final f USING (lote)
WHERE f.lote_nao_conforme AND a.semaforo = 'verde'
ORDER BY m.lote;
