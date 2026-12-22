# Projeto 1 — Dashboard de E-commerce (Olist) em Power BI / BI

**Autor:** Glaube Neimar Carneiro · **Área:** Business Intelligence / varejo digital
**Ferramentas:** SQL (SQLite/PostgreSQL), Python (pandas), Power BI, DAX
**Dados:** Brazilian E-Commerce Public Dataset by Olist — **dados reais**
públicos, ~100 mil pedidos de set/2016 a out/2018, licença CC BY-NC-SA 4.0
(atribuição obrigatória, uso não comercial).

> Este README é a documentação de estudo do projeto: cada decisão está
> explicada, cada número é conferível e o passo a passo para reproduzir
> está em `docs/roteiro_powerbi.md`.

## 1. Objetivo

Construir, de ponta a ponta, o painel que um analista de BI entregaria para
a gestão de um marketplace: quanto vende, o que vende, onde vende, como
entrega e como o cliente avalia — com definições claras e números auditáveis.
É também o projeto que fecha a lacuna de Power BI pedida nas vagas.

## 2. Principais resultados (dados reais)

| Indicador | Valor |
|---|---|
| Pedidos válidos | 97.901 (de 99.441 no total) |
| Receita sem frete | **R$ 13.433.961,52** |
| Frete total | R$ 2.232.171,40 (16,62% da receita) |
| Ticket médio | R$ 137,22 |
| Clientes únicos | 94.699 (receita/cliente: R$ 141,86) |
| Itens vendidos | 111.744 (1,14 por pedido) |
| Taxa de atraso | **8,11%** (7.826 de 96.478 entregues) |
| Nota média | 4,09 — no prazo **4,29**, atrasado **2,57** |
| Entrega | mediana 10,22 dias; média 12,56 dias |
| Cancelamento | 0,63% (625 pedidos) |
| Maior categoria | beleza_saude (R$ 1.253.883,64) |
| Maior UF | SP, 38,23% da receita |
| Pagamento | cartão de crédito 75,48% (3,55 parcelas em média) |

Leitura executiva: a operação cresceu mais de 7× entre jan/2017 e ago/2018,
depende de aquisição (recompra quase zero: 1,03 pedido/cliente) e perde
satisfação principalmente por atraso de entrega. Detalhes e as 10 perguntas
de negócio respondidas: `docs/perguntas_negocio.md`.

## 3. Fonte e obtenção dos dados

- Fonte original: Kaggle, "Brazilian E-Commerce Public Dataset by Olist".
- Aqui os 8 CSVs foram baixados de um espelho público no Hugging Face por
  `dados/baixar_olist.py`, com SHA-256 registrado na execução; os tamanhos
  conferem com os da fonte (ex.: orders 17.654.914 bytes, items 15.438.671).
- Arquivos brutos em `dados/brutos/` (**não** versionar no GitHub: são
  grandes e têm licença própria; o script de download reproduz a base).
- Se o download falhar algum dia, `dados/gerar_sintetico.py` gera uma base
  sintética pequena com o mesmo esquema só para testar o pipeline.
  **Nenhum número deste projeto vem da base sintética.**

## 4. Modelo de dados (estrela / constelação)

Dois fatos compartilhando dimensões — porque receita e entrega têm grãos
diferentes e misturá-los é o erro clássico de BI:

```
                 dim_data ──────┬──────────────┐
                 dim_cliente ───┤              │
                 dim_status ────┤              │
                                ▼              ▼
   dim_produto ──► fato_itens        fato_pedidos
   dim_vendedor ─► (grão: item)      (grão: pedido)
```

| Tabela | Grão | Linhas | Papel |
|---|---|---|---|
| fato_itens | 1 item de pedido | 112.650 | receita, frete, categoria, vendedor |
| fato_pedidos | 1 pedido | 99.441 | entrega, atraso, nota, pagamento |
| dim_data | 1 dia | 774 | calendário / inteligência de tempo |
| dim_cliente | 1 customer_id | 99.441 | cidade/UF; pessoa = customer_unique_id |
| dim_produto | 1 produto | 32.951 | categoria e dimensões físicas |
| dim_vendedor | 1 vendedor | 3.095 | cidade/UF do vendedor |
| dim_status | 1 status | 8 | tradução dos status |

Relacionamentos 1:N dimensão → fato, direção única. DDL comentado em
`sql/01_criar_modelo_estrela.sql`; construção em `dados/construir_modelo.py`,
que exporta os CSVs prontos para o Power BI em `dados/processados/` e um
SQLite (`olist_estrela.db`) para testar o SQL.

### Definições que valem para o projeto inteiro
- **Pedido válido:** status `delivered, shipped, invoiced, approved`.
- **Receita:** soma do preço dos itens, **sem frete** (frete é medida à parte).
- **Cliente único:** `customer_unique_id` (o `customer_id` muda por pedido).
- **Atrasado:** entregue depois da data estimada (`dias_atraso > 0`).
- **Pagamento principal:** tipo de maior valor no pedido; valor pago = soma.
- **Nota:** avaliação mais recente quando há duplicidade para o pedido.

## 5. SQL

`sql/02_consultas_negocio.sql` traz 12 consultas comentadas: KPIs, série
mensal, top categorias, receita por UF com participação (window function),
atraso, atraso × nota, mix de pagamento, clientes únicos, cancelamento por
mês, top vendedores, frete % por UF e auditoria de qualidade (nulos/órfãos).
Todas foram **executadas** sobre o SQLite gerado; resultados reais em
`docs/resultados_consultas.md`. A auditoria encontrou, por exemplo, 768
pedidos sem nota e 775 pedidos sem itens — tratados nas definições acima.

## 6. DAX

`dax/medidas.md` documenta 15 medidas uma a uma (receita, frete, pedidos,
ticket médio, clientes únicos, itens, taxa de atraso, avaliação, tempos de
entrega, cancelamento, crescimento mensal, YTD, % do total, frete % receita),
com o porquê de cada função e um **checklist de valores esperados** para
conferir o painel sem filtros antes de montar qualquer gráfico.

## 7. O painel (3 páginas)

Prévia visual em `mockup_dashboard.html` (gráficos gerados dos dados reais
por `dados/gerar_graficos.py`, estilo claro azul/verde):

1. **Visão geral** — 6 cartões de KPI, receita mensal, top 10 categorias,
   segmentações de ano, UF e categoria.
2. **Logística e satisfação** — atraso, tempo de entrega, nota por grupo
   (no prazo × atrasado), frete % por UF, mix de pagamento.
3. **Produto e vendedor** — participação por categoria, top 10 vendedores,
   preço médio × volume.

Roteiro clique a clique para construir no Power BI Desktop:
`docs/roteiro_powerbi.md`.

## 8. Como reproduzir

```bash
cd 01-dashboard-olist-powerbi
python3 dados/baixar_olist.py        # baixa os CSVs reais (ou use o sintético)
python3 dados/construir_modelo.py    # gera modelo estrela + resultados.json
python3 dados/gerar_graficos.py      # gráficos do mockup
sqlite3 dados/processados/olist_estrela.db < sql/02_consultas_negocio.sql
```
Depois, importe `dados/processados/*.csv` no Power BI seguindo o roteiro.

## 9. Limitações honestas

- Dados históricos (2016–2018): descrevem aquela operação, não a Olist atual.
- Pontas da série incompletas (2016 esparso; set–out/2018 cortado): a série
  do painel é filtrada até ago/2018 e o corte está documentado.
- Sem custo dos produtos: não há margem/lucro, só receita e frete.
- Pagamento principal simplifica pedidos com múltiplos meios de pagamento.

## 10. Arquivos

```
01-dashboard-olist-powerbi/
├── README.md                  <- este arquivo
├── mockup_dashboard.html      <- prévia do painel com números reais
├── dados/
│   ├── baixar_olist.py        <- download dos dados reais
│   ├── gerar_sintetico.py     <- fallback sintético (só teste)
│   ├── construir_modelo.py    <- modelo estrela + KPIs
│   ├── gerar_graficos.py      <- gráficos do mockup
│   ├── brutos/                <- CSVs originais (não versionar)
│   └── processados/           <- tabelas do modelo + SQLite + resultados.json
├── sql/                       <- DDL + 12 consultas de negócio testadas
├── dax/medidas.md             <- 15 medidas DAX explicadas
├── imagens/                   <- 5 gráficos do mockup
└── docs/                      <- roteiro Power BI, perguntas de negócio,
                                  glossário/erros, textos GitHub/LinkedIn/entrevista,
                                  resultados das consultas
```

**Próximo passo de estudo:** abrir o Power BI Desktop e seguir
`docs/roteiro_powerbi.md` até o checklist de medidas bater; depois montar
as 3 páginas e salvar os prints em `imagens/`.
