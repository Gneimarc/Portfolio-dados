-- Monitoramento de qualidade por turno/linha/produto (PostgreSQL)
-- Tabela esperada: medicoes(id, coletado_em, turno, linha, produto, subgrupo,
--                           diametro_mm, defeito)  -- defeito: texto ou NULL

-- 1) Resumo por turno e linha: média, desvio, % fora de especificação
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
SELECT subgrupo, MIN(coletado_em) AS inicio,
       COUNT(*) AS n,
       ROUND(AVG(diametro_mm)::numeric,4) AS media,
       ROUND((MAX(diametro_mm)-MIN(diametro_mm))::numeric,4) AS amplitude
FROM medicoes
GROUP BY subgrupo
ORDER BY subgrupo;

-- 3) Pareto de defeitos do mês (com % e % acumulado via window function)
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
--    (troque 24.9778/25.0204 pelos limites calculados no seu processo)
SELECT subgrupo, ROUND(AVG(diametro_mm)::numeric,4) AS media
FROM medicoes
GROUP BY subgrupo
HAVING AVG(diametro_mm) > 25.0204 OR AVG(diametro_mm) < 24.9778
ORDER BY subgrupo;

-- 5) Cpk por produto (sigma dentro do subgrupo aproximado pelo desvio geral;
--    para o cálculo formal use R-barra/d2, como no código Python)
SELECT produto,
       ROUND(((25.10-24.90)/(6*STDDEV_SAMP(diametro_mm)))::numeric,2) AS cp_aprox,
       ROUND((LEAST(25.10-AVG(diametro_mm), AVG(diametro_mm)-24.90)
              /(3*STDDEV_SAMP(diametro_mm)))::numeric,2) AS cpk_aprox
FROM medicoes GROUP BY produto;
