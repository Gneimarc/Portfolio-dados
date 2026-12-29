-- =====================================================================
-- Gestão de calibrações de laboratório (PostgreSQL)
--
-- Objetivo
-- --------
-- Modelo mínimo de dados e consultas operacionais para controlar o
-- parque de instrumentos de um laboratório de calibração: cadastro com
-- erro máximo admissível (MPE) e intervalo, histórico de calibrações
-- com incerteza expandida e rastreabilidade, vencimentos, decisão de
-- aceitação com banda de guarda, erro normalizado En de comparações
-- interlaboratoriais, deriva do erro entre calibrações e deriva do
-- padrão de verificação. As regras de decisão são as mesmas de
-- 'src/analise_metrologia.py', para o banco e a análise nunca divergirem.
--
-- Entradas
-- --------
-- Três tabelas criadas neste arquivo ('instrumentos', 'calibracoes' e
-- 'padrao_verificacao'), populadas pelo processo de calibração. As
-- consultas de vencimento usam CURRENT_DATE como data de referência;
-- para reproduzir os exemplos da documentação, substituir CURRENT_DATE
-- por DATE '2026-12-22'.
--
-- Saídas
-- ------
-- Seis consultas numeradas: (1) vencimentos próximos e vencidos,
-- (2) decisão de aceitação da última calibração com TUR, (3) En das
-- comparações interlaboratoriais, (4) histórico com variação do erro,
-- (5) resumo do parque por grandeza e status e (6) deriva mensal do
-- padrão de verificação por regressão.
-- =====================================================================

-- Cadastro do parque: uma linha por instrumento. O MPE e o intervalo
-- ficam no cadastro (não na calibração) porque são atributos do
-- instrumento e da política do laboratório; a calibração registra o
-- resultado obtido contra esses limites.
CREATE TABLE instrumentos (
    id               TEXT PRIMARY KEY,          -- ex.: 'T-042'
    descricao        TEXT NOT NULL,
    grandeza         TEXT NOT NULL,             -- temperatura, massa, pressão...
    resolucao        NUMERIC NOT NULL,
    mpe              NUMERIC NOT NULL,          -- erro máximo admissível (±)
    intervalo_meses  INT NOT NULL DEFAULT 12,
    local            TEXT,
    -- Status fechado por CHECK: impede grafias livres ('Ativo', 'ativo ')
    -- que quebrariam silenciosamente os filtros das consultas. 'segregado'
    -- é o instrumento fora de uso aguardando decisão; 'baixado', o retirado
    -- do parque sem apagar o histórico.
    status           TEXT NOT NULL DEFAULT 'ativo'
                     CHECK (status IN ('ativo','em_calibracao','segregado','baixado'))
);

-- Histórico de calibrações: uma linha por calibração e ponto calibrado.
-- Guardar erro e incerteza expandida U com o fator k é o que permite
-- reavaliar decisões passadas e calcular En e banda de guarda depois;
-- 'padrao_id' registra o padrão usado, elo de rastreabilidade exigido
-- em auditoria. 'proxima_data' é gravada na calibração (e não calculada
-- na consulta) porque o intervalo pode ser ajustado caso a caso pela
-- regra de deriva, divergindo do intervalo padrão do cadastro.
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

-- Série do padrão de verificação (check standard): medições periódicas
-- do mesmo padrão para carta de controle e estimativa de deriva. A
-- chave composta (padrao_id, data) impede duas leituras do mesmo padrão
-- no mesmo dia, que distorceriam a regressão da consulta 6.
CREATE TABLE padrao_verificacao (
    padrao_id TEXT NOT NULL,
    data      DATE NOT NULL,
    valor     NUMERIC NOT NULL,
    PRIMARY KEY (padrao_id, data)
);

-- 1) Vencimentos nos próximos 60 dias (e vencidos), com dias restantes
-- Por que JOIN LATERAL com LIMIT 1: interessa só a calibração mais
-- recente de cada instrumento; sem isso, calibrações antigas já
-- substituídas apareceriam como vencidas. Instrumentos fora de uso
-- ('em_calibracao', 'segregado', 'baixado') ficam fora da lista porque
-- não geram ação de agendamento. 'dias_restantes' negativo indica
-- vencido, e a ordenação por 'proxima_data' põe o mais atrasado no topo.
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
-- A banda de guarda igual a U desconta a incerteza da decisão: só aprova
-- quem está dentro do MPE mesmo no pior caso do intervalo de incerteza,
-- e só reprova quem está fora mesmo no melhor caso. A zona condicional
-- é o risco compartilhado, que exige decisão registrada do laboratório.
-- O TUR (MPE/U) acompanha a decisão porque TUR baixo indica decisão
-- frágil: a incerteza consome fração grande da faixa admissível.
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
-- En compara a divergência entre laboratório e referência com as
-- incertezas declaradas pelos dois, combinadas em quadratura. Acima de
-- 1, a divergência não cabe nas incertezas: há viés ou incerteza
-- subestimada em algum dos lados, mesmo que o erro esteja dentro do
-- MPE. Só entram calibrações com comparação registrada ('erro_ref'
-- preenchido) e a ordenação decrescente põe o pior caso primeiro.
SELECT instrumento_id, data_calibracao, erro, erro_ref,
       ROUND((ABS(erro - erro_ref)
              / SQRT(incerteza_U^2 + incerteza_ref^2))::numeric, 2) AS en
FROM calibracoes
WHERE erro_ref IS NOT NULL
ORDER BY en DESC;

-- 4) Histórico de um instrumento: deriva do erro entre calibrações
-- LAG sobre a janela particionada por instrumento e ponto compara cada
-- calibração com a anterior do mesmo ponto — comparar pontos diferentes
-- misturaria erro de faixa com deriva temporal. A variação entre
-- calibrações sucessivas é o insumo para ajustar o intervalo: deriva
-- consistente e crescente pede intervalo menor antes de o erro atingir
-- o MPE. A primeira calibração de cada série retorna variação nula.
SELECT instrumento_id, data_calibracao, ponto, erro, incerteza_U,
       erro - LAG(erro) OVER (PARTITION BY instrumento_id, ponto
                              ORDER BY data_calibracao) AS variacao_erro
FROM calibracoes
ORDER BY instrumento_id, ponto, data_calibracao;

-- 5) Resumo por status e grandeza (painel do laboratório)
-- Contagem simples do parque para o painel de gestão: quantos
-- instrumentos de cada grandeza estão ativos, em calibração, segregados
-- ou baixados. É a consulta de conferência rápida de capacidade e de
-- itens parados aguardando decisão.
SELECT grandeza, status, COUNT(*) AS instrumentos
FROM instrumentos
GROUP BY grandeza, status
ORDER BY grandeza, status;

-- 6) Deriva do padrão de verificação: inclinação por regressão (regr_slope)
-- A inclinação da regressão do valor contra o tempo estima a deriva
-- mensal do padrão; é o número que alimenta a regra de intervalo de
-- calibração (deriva projetada no intervalo não deve passar de 1/3 do
-- MPE). O tempo entra em meses: EXTRACT(EPOCH ...) converte a data em
-- segundos e a divisão por 2629746 (segundos de um mês médio de
-- 30,44 dias) coloca a inclinação direto em unidade por mês.
-- 'meses_observados' acompanha para a deriva não ser lida sem o tamanho
-- da série que a sustenta.
SELECT padrao_id,
       ROUND(regr_slope(valor, EXTRACT(EPOCH FROM data) / 2629746)::numeric, 5)
           AS deriva_por_mes,
       COUNT(*) AS meses_observados
FROM padrao_verificacao
GROUP BY padrao_id;
