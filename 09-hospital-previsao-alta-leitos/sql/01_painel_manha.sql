-- Painel da manhã de altas e leitos (PostgreSQL; adapta fácil p/ outros SGBDs)
-- Esquema mínimo que o NIR/prontuário precisa expor. Sem dado pessoal no painel:
-- id_internacao é chave interna; nome/CPF nunca entram na ferramenta.
--
-- Objetivo: definir as tabelas de internações e previsões e as consultas
-- operacionais do painel das 7h, espelhando em SQL o que o núcleo Python
-- ('src/previsao_alta.py') calcula, para integração com o prontuário/NIR.
-- Entradas: exportação diária das internações e das previsões geradas pelo
-- modelo (probabilidade de alta hoje/até amanhã, dias restantes e ação).
-- Saídas: lista de ações do dia, resumo por especialidade, demanda esperada
-- de admissões, auditoria de calibração e indicadores mensais de fluxo.
-- Regra geral: 'data_alta' nula identifica quem está internado; previsões
-- são gravadas por dia de painel para permitir auditoria posterior.

-- Tabela de internações: uma linha por episódio, apenas com variáveis
-- conhecidas na admissão/manhã — nenhum total de fim de internação entra,
-- para não vazar informação posterior à decisão (mesma regra do modelo).
CREATE TABLE IF NOT EXISTS internacoes (
    id_internacao      BIGINT PRIMARY KEY,
    especialidade      TEXT NOT NULL,
    idade              INT,
    comorbidades       INT,
    gravidade          INT,               -- escala local 1..5 da manhã
    origem_emergencia  BOOLEAN,
    exame_pendente     BOOLEAN,           -- estado na manhã corrente
    parecer_pendente   BOOLEAN,
    data_admissao      DATE NOT NULL,
    data_alta          DATE,              -- NULL = ainda internado
    hora_alta          NUMERIC(5,2),
    limpeza_min        INT
);

-- Tabela de previsões: uma linha por paciente e dia de painel (chave
-- composta), de modo que o histórico previsto possa ser confrontado com o
-- realizado na consulta de auditoria, sem sobrescrever dias anteriores.
CREATE TABLE IF NOT EXISTS previsoes_alta (
    id_internacao            BIGINT REFERENCES internacoes(id_internacao),
    data_painel              DATE NOT NULL,
    p_alta_hoje              NUMERIC(5,4) NOT NULL,
    p_alta_ate_amanha        NUMERIC(5,4),
    dias_restantes_esperados NUMERIC(6,2),
    acao                     TEXT,
    PRIMARY KEY (id_internacao, data_painel)
);

-- 1) Lista de ações das 7h: alta provável travada por pendência primeiro.
-- Limiar de 0,35 concentra a reunião nos casos acionáveis; a ordenação põe
-- exame/parecer pendente no topo porque é o gargalo removível pela manhã.
SELECT i.id_internacao, i.especialidade, i.idade,
       CURRENT_DATE - i.data_admissao AS dias_ja,
       i.exame_pendente, i.parecer_pendente,
       p.p_alta_hoje, p.p_alta_ate_amanha, p.dias_restantes_esperados, p.acao
FROM internacoes i
JOIN previsoes_alta p
  ON p.id_internacao = i.id_internacao AND p.data_painel = CURRENT_DATE
WHERE i.data_alta IS NULL AND p.p_alta_hoje >= 0.35
ORDER BY (i.exame_pendente OR i.parecer_pendente) DESC, p.p_alta_hoje DESC;

-- 2) Resumo por especialidade: ocupação, altas esperadas, saldo do dia.
-- Altas esperadas somam probabilidades (valor esperado), e não contam só
-- quem passa do limiar: é a estimativa adequada para dimensionar leitos.
SELECT i.especialidade,
       COUNT(*)                                   AS ocupados_7h,
       ROUND(SUM(p.p_alta_hoje), 1)               AS altas_esperadas_hoje,
       COUNT(*) FILTER (WHERE p.p_alta_hoje >= 0.35) AS altas_provaveis,
       ROUND(SUM(p.p_alta_ate_amanha), 1)         AS leitos_liberando_ate_amanha
FROM internacoes i
JOIN previsoes_alta p
  ON p.id_internacao = i.id_internacao AND p.data_painel = CURRENT_DATE
WHERE i.data_alta IS NULL
GROUP BY i.especialidade
ORDER BY i.especialidade;

-- 3) Demanda esperada de admissões: média das últimas 8 semanas, mesmo dia
-- da semana. Janela de 8 semanas equilibra estabilidade e atualidade; o
-- mesmo dia da semana captura o padrão de eletivas e de pronto-socorro.
SELECT especialidade,
       ROUND(COUNT(*) / 8.0, 1) AS demanda_esperada_hoje
FROM internacoes
WHERE data_admissao >= CURRENT_DATE - INTERVAL '8 weeks'
  AND data_admissao <  CURRENT_DATE
  AND EXTRACT(DOW FROM data_admissao) = EXTRACT(DOW FROM CURRENT_DATE)
GROUP BY especialidade
ORDER BY especialidade;

-- 4) Auditoria do modelo: previsto vs. realizado por faixa de probabilidade
--    (rodar semanalmente; calibração é o que sustenta a confiança do NIR).
--    Dez faixas de largura fixa (0,0-0,1, ..., 0,9-1,0) nos últimos 90 dias:
--    divergência sistemática entre as duas colunas indica recalibração.
SELECT WIDTH_BUCKET(p.p_alta_hoje, 0, 1, 10)        AS decil,
       COUNT(*)                                      AS manhas,
       ROUND(AVG(p.p_alta_hoje), 3)                  AS p_media_prevista,
       ROUND(AVG((i.data_alta = p.data_painel)::int), 3) AS taxa_real_alta
FROM previsoes_alta p
JOIN internacoes i ON i.id_internacao = p.id_internacao
WHERE p.data_painel >= CURRENT_DATE - INTERVAL '90 days'
  AND i.data_alta IS NOT NULL
GROUP BY decil
ORDER BY decil;

-- 5) Indicadores de fluxo do mês: giro, permanência, alta antes do meio-dia.
-- Mês fechado anterior ao corrente, para comparar períodos completos;
-- permanência em dias inclusiva (+1) e limpeza média acompanham o efeito
-- do painel sobre a liberação antecipada de leitos.
SELECT especialidade,
       COUNT(*)                                            AS saidas_mes,
       ROUND(AVG(data_alta - data_admissao + 1), 2)        AS permanencia_media_dias,
       ROUND(100.0 * AVG((hora_alta < 12)::int), 1)        AS pct_alta_antes_12h,
       ROUND(AVG(limpeza_min), 0)                          AS limpeza_media_min
FROM internacoes
WHERE data_alta >= DATE_TRUNC('month', CURRENT_DATE) - INTERVAL '1 month'
  AND data_alta <  DATE_TRUNC('month', CURRENT_DATE)
GROUP BY especialidade
ORDER BY especialidade;
