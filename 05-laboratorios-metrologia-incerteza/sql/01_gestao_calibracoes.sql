-- Projeto 5 — Gestão de calibrações (PostgreSQL)
-- Cenário: laboratório de calibração. Tabelas mínimas para controlar
-- instrumentos, calibrações, vencimentos, En e deriva do padrão.
-- Datas de referência usam CURRENT_DATE; troque por DATE '2026-12-22'
-- para reproduzir os exemplos da documentação.

CREATE TABLE instrumentos (
    id               TEXT PRIMARY KEY,          -- ex.: 'T-042'
    descricao        TEXT NOT NULL,
    grandeza         TEXT NOT NULL,             -- temperatura, massa, pressão...
    resolucao        NUMERIC NOT NULL,
    mpe              NUMERIC NOT NULL,          -- erro máximo admissível (±)
    intervalo_meses  INT NOT NULL DEFAULT 12,
    local            TEXT,
    status           TEXT NOT NULL DEFAULT 'ativo'
                     CHECK (status IN ('ativo','em_calibracao','segregado','baixado'))
);

CREATE TABLE calibracoes (
    id              SERIAL PRIMARY KEY,
    instrumento_id  TEXT NOT NULL REFERENCES instrumentos(id),
    data_calibracao DATE NOT NULL,
    ponto           NUMERIC NOT NULL,           -- ponto calibrado (ex.: 50 °C)
    erro            NUMERIC NOT NULL,           -- indicação - referência
    incerteza_U     NUMERIC NOT NULL,           -- expandida, k informado
    fator_k         NUMERIC NOT NULL DEFAULT 2,
    erro_ref        NUMERIC,                    -- comparação interlaboratorial
    incerteza_ref   NUMERIC,
    certificado     TEXT,
    padrao_id       TEXT,                       -- padrão usado (rastreabilidade)
    proxima_data    DATE NOT NULL
);

CREATE TABLE padrao_verificacao (
    padrao_id TEXT NOT NULL,
    data      DATE NOT NULL,
    valor     NUMERIC NOT NULL,
    PRIMARY KEY (padrao_id, data)
);

-- 1) Vencimentos nos próximos 60 dias (e vencidos), com dias restantes
SELECT i.id, i.descricao, i.local, c.data_calibracao, c.proxima_data,
       c.proxima_data - CURRENT_DATE AS dias_restantes
FROM instrumentos i
JOIN LATERAL (SELECT * FROM calibracoes
              WHERE instrumento_id = i.id
              ORDER BY data_calibracao DESC LIMIT 1) c ON TRUE
WHERE i.status = 'ativo'
  AND c.proxima_data <= CURRENT_DATE + INTERVAL '60 days'
ORDER BY c.proxima_data;

-- 2) Status de aceitação da última calibração, com banda de guarda = U
--    APROVADO: |erro| + U <= MPE | REPROVADO: |erro| - U > MPE | senão CONDICIONAL
SELECT i.id, c.ponto, c.erro, c.incerteza_U, i.mpe,
       CASE WHEN ABS(c.erro) + c.incerteza_U <= i.mpe THEN 'APROVADO'
            WHEN ABS(c.erro) - c.incerteza_U >  i.mpe THEN 'REPROVADO'
            ELSE 'CONDICIONAL' END AS decisao,
       ROUND((i.mpe / c.incerteza_U)::numeric, 2) AS tur
FROM instrumentos i
JOIN LATERAL (SELECT * FROM calibracoes
              WHERE instrumento_id = i.id
              ORDER BY data_calibracao DESC LIMIT 1) c ON TRUE
ORDER BY i.id;

-- 3) Erro normalizado En (comparação interlaboratorial): |En| > 1 exige ação
SELECT instrumento_id, data_calibracao, erro, erro_ref,
       ROUND((ABS(erro - erro_ref)
              / SQRT(incerteza_U^2 + incerteza_ref^2))::numeric, 2) AS en
FROM calibracoes
WHERE erro_ref IS NOT NULL
ORDER BY en DESC;

-- 4) Histórico de um instrumento: deriva do erro entre calibrações
SELECT instrumento_id, data_calibracao, ponto, erro, incerteza_U,
       erro - LAG(erro) OVER (PARTITION BY instrumento_id, ponto
                              ORDER BY data_calibracao) AS variacao_erro
FROM calibracoes
ORDER BY instrumento_id, ponto, data_calibracao;

-- 5) Resumo por status e grandeza (painel do laboratório)
SELECT grandeza, status, COUNT(*) AS instrumentos
FROM instrumentos
GROUP BY grandeza, status
ORDER BY grandeza, status;

-- 6) Deriva do padrão de verificação: inclinação por regressão (regr_slope)
SELECT padrao_id,
       ROUND(regr_slope(valor, EXTRACT(EPOCH FROM data) / 2629746)::numeric, 5)
           AS deriva_por_mes,
       COUNT(*) AS meses_observados
FROM padrao_verificacao
GROUP BY padrao_id;
