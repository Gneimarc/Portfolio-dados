-- ============================================================================
-- Projeto 4 — Painel de indicadores hospitalares (PostgreSQL)
-- ============================================================================
-- Objetivo
--   Consultas do painel de indicadores hospitalares: indicadores
--   assistenciais (permanência, reinternação em 30 dias e mortalidade) e
--   operacionais (ocupação, giro de leito, espera e cancelamentos), mais
--   alerta diário de ocupação e estratificação etária da reinternação.
--   São as mesmas definições calculadas em Python por
--   'src/analise_hospital.py', aqui expressas em SQL para execução direta
--   sobre as tabelas carregadas no banco, como em um painel hospitalar.
--
-- Entradas
--   Tabelas esperadas, carregadas a partir dos arquivos em 'dados/':
--     internacoes(especialidade, faixa_etaria, dias_permanencia, obito,
--                 reinternou_30d, data_alta), com uma linha por internação
--                 e indicadores binários obito e reinternou_30d;
--     censo_diario(data, especialidade, leitos, leitos_ocupados, entradas,
--                  saidas, paciente_dia, espera_media_min,
--                  cirurgias_agendadas, cirurgias_canceladas), com uma
--                  linha por dia e especialidade.
--   A coluna obito_hospice, usada nos filtros, marca óbito ou transferência
--   para hospice. As consultas são somente de leitura.
--
-- Saídas
--   Quatro conjuntos de resultados, um por consulta numerada abaixo,
--   prontos para painel de BI ou conferência manual.
-- ============================================================================

-- 1) Indicadores assistenciais por especialidade e mês de alta
--    Reinternação: denominador EXCLUI óbitos (quem morreu não reinterna).
--    O filtro de elegibilidade (NOT obito_hospice) é aplicado antes da
--    agregação para que permanência, reinternação e mortalidade sejam
--    lidas sobre a mesma população elegível. As taxas usam a média do
--    indicador binário multiplicada por 100, técnica padrão para percentual
--    em SQL. O mês é o da alta, que é quando o risco de reinternação começa
--    a contar.
SELECT especialidade,
       DATE_TRUNC('month', data_alta)                    AS mes,
       COUNT(*)                                          AS altas,
       ROUND(AVG(dias_permanencia),2)                    AS permanencia_media,
       ROUND(100.0*AVG(reinternou_30d),2)                AS reinternacao_30d_pct,
       ROUND(100.0*AVG(obito),2)                         AS mortalidade_pct
FROM internacoes
WHERE NOT obito_hospice  -- elegíveis para reinternação
GROUP BY 1,2 ORDER BY 1,2;

-- 2) Operacional por especialidade e mês: ocupação, giro, espera, cancelamentos
--    Ocupação = paciente-dia / leito-dia. Giro = saídas / leitos no período.
--    A ocupação soma paciente-dia e leito-dia do mês, em vez de tirar média
--    de percentuais diários, para ponderar corretamente meses e
--    especialidades de tamanhos distintos. A permanência implícita
--    (paciente-dia por saída) permite conferir coerência entre censo e
--    fluxo. O NULLIF no denominador dos cancelamentos evita divisão por
--    zero em especialidades sem cirurgia agendada no mês.
SELECT especialidade,
       DATE_TRUNC('month', data)                         AS mes,
       ROUND(100.0*SUM(paciente_dia)/SUM(leitos),1)      AS ocupacao_pct,
       ROUND(SUM(saidas)::numeric/MAX(leitos),2)         AS giro_leito_mes,
       ROUND(SUM(paciente_dia)::numeric/SUM(saidas),2)   AS permanencia_implicita,
       ROUND(AVG(espera_media_min),0)                    AS espera_media_min,
       ROUND(100.0*SUM(cirurgias_canceladas)
             /NULLIF(SUM(cirurgias_agendadas),0),1)      AS cancelamento_pct
FROM censo_diario GROUP BY 1,2 ORDER BY 1,2;

-- 3) Alerta diário: especialidades acima de 85% de ocupação (risco de espera/cancelamento)
--    Lista operacional do dia a dia: acima de 85% de ocupação, espera e
--    cancelamentos passam a crescer de forma acelerada, como mostra a
--    análise de dispersão em 'src/analise_hospital.py'. A ordenação por
--    data decrescente e ocupação decrescente coloca no topo os casos mais
--    recentes e mais críticos. A espera do dia acompanha o alerta para
--    leitura imediata do impacto.
SELECT data, especialidade,
       ROUND(100.0*leitos_ocupados/leitos,1) AS ocupacao_pct, espera_media_min
FROM censo_diario
WHERE leitos_ocupados::numeric/leitos > 0.85
ORDER BY data DESC, ocupacao_pct DESC;

-- 4) Funil de risco de reinternação por faixa etária (ajuste de case-mix simples)
--    Estratificação etária da reinternação sobre a população elegível, com
--    o volume de altas ao lado da taxa para julgar a estabilidade de cada
--    faixa. É a leitura mínima de case-mix antes de comparar especialidades
--    ou períodos com perfis etários diferentes.
SELECT faixa_etaria, COUNT(*) AS altas,
       ROUND(100.0*AVG(reinternou_30d),1) AS reinternacao_30d_pct
FROM internacoes WHERE NOT obito_hospice
GROUP BY 1 ORDER BY 1;
