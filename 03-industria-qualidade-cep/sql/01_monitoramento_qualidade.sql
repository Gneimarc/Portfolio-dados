-- ============================================================================
-- Monitoramento de qualidade por turno, linha e produto (PostgreSQL)
-- ============================================================================
-- Objetivo
--   Consultas de acompanhamento rotineiro do processo de usinagem analisado
--   neste projeto (diâmetro nominal de 25,00 mm, especificação de 24,90 a
--   25,10 mm): resumo recente por turno e linha, médias de subgrupo para a
--   carta X-barra, Pareto mensal de defeitos, alerta de subgrupos fora dos
--   limites de controle e índices de capacidade aproximados por produto.
--   São as mesmas leituras produzidas em Python por 'src/analise_cep.py',
--   aqui expressas em SQL para execução direta sobre a base de medições,
--   como ocorreria em um painel conectado ao banco da planta.
--
-- Entradas
--   Tabela esperada: medicoes(id, coletado_em, turno, linha, produto,
--   subgrupo, diametro_mm, defeito), com uma linha por peça medida.
--   A coluna defeito é texto com o tipo de defeito ou NULL quando a peça
--   não apresentou defeito. As consultas são somente de leitura.
--
-- Saídas
--   Cinco conjuntos de resultados, um por consulta numerada abaixo,
--   prontos para painel de BI, exportação ou conferência manual.
-- ============================================================================

-- 1) Resumo por turno e linha: média, desvio, % fora de especificação
--    Janela móvel de 7 dias para refletir o desempenho corrente, sem diluir
--    um problema recente no histórico longo. O percentual fora de
--    especificação usa a média de um indicador binário (1 quando a medição
--    está fora de 24,90-25,10 mm), técnica padrão para taxa em SQL.
--    A ordenação pelo pior percentual coloca o turno/linha crítico no topo.
SELECT turno, linha,
       COUNT(*)                                   AS n_medicoes,
       ROUND(AVG(diametro_mm)::numeric, 4)        AS media_mm,
       ROUND(STDDEV_SAMP(diametro_mm)::numeric,4) AS desvio_mm,
       ROUND(100.0*AVG((diametro_mm NOT BETWEEN 24.90 AND 25.10)::int), 2)
                                                  AS pct_fora_especificacao
FROM medicoes
WHERE coletado_em >= CURRENT_DATE - INTERVAL '7 days'
GROUP BY turno, linha
ORDER BY pct_fora_especificacao DESC;

-- 2) Médias de subgrupo prontas para a carta X-barra (exportar p/ BI/Python)
--    Agrega as peças de cada subgrupo racional em média e amplitude, que são
--    os dois pontos plotados nas cartas X-barra e R. O instante inicial do
--    subgrupo acompanha o resultado para permitir eixo temporal no painel.
--    Sem filtro de data: a série completa é a entrada da carta, e o recorte
--    de exibição fica a cargo da ferramenta que plota.
SELECT subgrupo, MIN(coletado_em) AS inicio,
       COUNT(*) AS n,
       ROUND(AVG(diametro_mm)::numeric,4) AS media,
       ROUND((MAX(diametro_mm)-MIN(diametro_mm))::numeric,4) AS amplitude
FROM medicoes
GROUP BY subgrupo
ORDER BY subgrupo;

-- 3) Pareto de defeitos do mês (com % e % acumulado via window function)
--    A CTE cont conta as ocorrências por tipo de defeito no mês corrente,
--    excluindo peças sem defeito. Sobre essa contagem, as funções de janela
--    calculam o percentual de cada tipo e o percentual acumulado na ordem
--    decrescente, que é a leitura de priorização do Pareto: os primeiros
--    tipos até a faixa de 80% concentram o esforço de ação corretiva.
WITH cont AS (
  SELECT defeito, COUNT(*) AS n FROM medicoes
  WHERE defeito IS NOT NULL
    AND coletado_em >= DATE_TRUNC('month', CURRENT_DATE)
  GROUP BY defeito)
SELECT defeito, n,
       ROUND(100.0*n/SUM(n) OVER (),1) AS pct,
       ROUND(100.0*SUM(n) OVER (ORDER BY n DESC)/SUM(n) OVER (),1) AS pct_acumulado
FROM cont ORDER BY n DESC;

-- 4) Alerta simples: subgrupos cuja média rompeu os limites da Fase I
--    Regra de Nelson 1 aplicada em SQL: lista os subgrupos cuja média saiu
--    da faixa de controle estimada na Fase I estável. Os limites literais
--    (24,9778 e 25,0204) são os calculados para este processo em
--    'src/analise_cep.py'; em outro processo, substituem-se pelos limites
--    da respectiva Fase I. O filtro em HAVING atua sobre a média agregada,
--    e não sobre medições individuais, como manda a carta X-barra.
SELECT subgrupo, ROUND(AVG(diametro_mm)::numeric,4) AS media
FROM medicoes
GROUP BY subgrupo
HAVING AVG(diametro_mm) > 25.0204 OR AVG(diametro_mm) < 24.9778
ORDER BY subgrupo;

-- 5) Cpk por produto (sigma dentro do subgrupo aproximado pelo desvio geral;
--    para o cálculo formal use R-barra/d2, como no código Python)
--    Aproximação operacional dos índices de capacidade: Cp compara a faixa
--    de especificação (0,20 mm) com 6 desvios do processo, e Cpk usa a
--    distância da média ao limite mais próximo, penalizando descentramento.
--    O desvio geral mistura variação dentro e entre subgrupos, portanto o
--    resultado é uma triagem rápida por produto; o valor formal, com sigma
--    de dentro do subgrupo via R-barra/d2, é o calculado em
--    'src/analise_cep.py'.
SELECT produto,
       ROUND(((25.10-24.90)/(6*STDDEV_SAMP(diametro_mm)))::numeric,2) AS cp_aprox,
       ROUND((LEAST(25.10-AVG(diametro_mm), AVG(diametro_mm)-24.90)
              /(3*STDDEV_SAMP(diametro_mm)))::numeric,2) AS cpk_aprox
FROM medicoes GROUP BY produto;
