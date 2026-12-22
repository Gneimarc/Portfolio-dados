# Especificação do dashboard hospitalar (reaproveita o Projeto 1)

Mesma lógica do dashboard Olist: modelo estrela, medidas nomeadas, páginas
por pergunta — não por tabela.

## Modelo
- `fato_internacao` (1 linha por alta): dias de permanência, óbito, reinternou_30d
- `fato_censo_diario` (1 linha por dia x especialidade): paciente-dia, leitos, saídas, espera, cancelamentos
- Dimensões: `dim_calendario`, `dim_especialidade`, `dim_faixa_etaria`
- Medidas DAX equivalentes: Ocupação % = DIVIDE(SUM(paciente_dia), SUM(leitos));
  Giro = DIVIDE(SUM(saidas), MAX(leitos)); Reinternação 30d % =
  DIVIDE(COUNTROWS(FILTER(fato, reinternou_30d=1)), COUNTROWS(elegíveis))

## Páginas
1. **Visão executiva** — KPIs: ocupação hoje, permanência média, reinternação
   30d, mortalidade, espera média, cancelamentos; semáforo 85% na ocupação.
2. **Fluxo e leitos** — ocupação por especialidade (linha 14d), giro x
   permanência (dispersão), mapa de calor mês x especialidade.
3. **Qualidade assistencial** — reinternação por especialidade/idade,
   mortalidade, permanência; funil com limites de controle por volume.
4. **Risco de reinternação** — distribuição do score, calibração por decil,
   lista de altas de alto risco para busca ativa (sem dado pessoal no portfólio).
5. **Cirurgias** — agendadas x canceladas, cancelamento x ocupação da UTI.

## Filtros (slicers)
Período, especialidade, faixa etária, tipo de admissão (eletiva/emergência).
Regra de ouro herdada do Projeto 1: todo KPI mostra numerador, denominador
e período no tooltip — indicador sem denominador é opinião.
