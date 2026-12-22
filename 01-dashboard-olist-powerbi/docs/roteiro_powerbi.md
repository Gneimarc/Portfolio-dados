# Roteiro clique a clique — reproduzir no Power BI Desktop

Tempo estimado: 60–90 min na primeira vez. Pré-requisito: Power BI Desktop
instalado (grátis) e a pasta `dados/processados/` com os 7 CSVs do modelo.

## Etapa 1 — Importar as tabelas (10 min)

1. Abra o Power BI Desktop → **Página inicial → Obter dados → Texto/CSV**.
2. Importe um arquivo de cada vez: `dim_data.csv`, `dim_cliente.csv`,
   `dim_produto.csv`, `dim_vendedor.csv`, `dim_status.csv`,
   `fato_itens.csv`, `fato_pedidos.csv`.
3. Em cada importação, clique em **Transformar dados** (não em Carregar) e confira:
   - `data_compra` e `dim_data[data]` como tipo **Data**;
   - `preco`, `frete`, `receita_item`, `valor_pago` como **Número decimal**;
   - IDs (`order_id`, `customer_id`...) como **Texto** — nunca número.
4. **Página inicial → Fechar e aplicar**.

> Erro comum: o Power BI somar IDs ou transformar data em hierarquia
> automática. Desative em **Arquivo → Opções → Carregamento de dados →
> desmarcar "Data/hora automática"**.

## Etapa 2 — Relacionamentos (10 min)

Na **Exibição de modelo**, arraste para criar (sempre dimensão → fato, 1:N,
direção de filtro única):

| De (1) | Para (N) |
|---|---|
| dim_data[data] | fato_itens[data_compra] |
| dim_data[data] | fato_pedidos[data_compra] |
| dim_cliente[customer_id] | fato_itens[customer_id] |
| dim_cliente[customer_id] | fato_pedidos[customer_id] |
| dim_produto[product_id] | fato_itens[product_id] |
| dim_vendedor[seller_id] | fato_itens[seller_id] |
| dim_status[order_status] | fato_itens[order_status] |
| dim_status[order_status] | fato_pedidos[order_status] |

Depois: clique com o botão direito em `dim_data` → **Marcar como tabela de
datas** → coluna `data`. Sem isso, as medidas de tempo (DAX 12 e 13) falham.

## Etapa 3 — Medidas DAX (20 min)

1. Clique na tabela `fato_pedidos` → **Nova medida** e cole, uma a uma, as
   medidas de `dax/medidas.md` (comece pela Receita).
2. Formate cada uma: moeda, percentual ou número, conforme o guia.
3. Monte uma tabela de conferência com todas as medidas e compare com o
   checklist no fim de `dax/medidas.md`. **Só avance quando bater.**

## Etapa 4 — Página 1: Visão geral (15 min)

- 6 cartões no topo: Receita, Pedidos, Ticket médio, Clientes únicos,
  Taxa de atraso, Avaliação média.
- Gráfico de linhas: `dim_data[ano_mes]` × Receita (filtre 2017-01 a 2018-08
  no painel de filtros, para não mostrar a cauda incompleta).
- Barras horizontais: Top 10 categorias por receita (filtro Top N = 10).
- Segmentações (slicers) à esquerda: ano, UF do cliente, categoria.
- Título da página e caixa de texto com a definição: "Receita sem frete;
  pedidos válidos = entregues/enviados/faturados/aprovados".

## Etapa 5 — Página 2: Logística e satisfação (15 min)

- Cartões: Pedidos entregues, Taxa de atraso, Dias de entrega (mediana),
  Avaliação média.
- Barras: Avaliação média por grupo (crie coluna calculada em fato_pedidos:
  `Grupo Entrega = IF ( fato_pedidos[atrasado] = 1, "Atrasado", "No prazo" )`).
- Tabela: UF × Taxa de atraso × Frete % receita × Avaliação média.
- Barras: mix de pagamento (tipo_pagamento × Pedidos).

## Etapa 6 — Página 3: Produto e vendedor (10 min)

- Tabela: categoria × Receita × Receita % do total × Ticket médio.
- Barras: Top 10 vendedores por receita.
- Dispersão (opcional): preço médio do item × itens vendidos, por categoria.

## Etapa 7 — Acabamento e publicação no portfólio (10 min)

1. Tema claro azul/verde: **Exibição → Temas** ou ajuste manual das cores
   (#1565C0 azul, #00897B verde) para combinar com sua identidade.
2. Confira cada visual clicando nele e lendo a dica de ferramenta.
3. Salve como `dashboard_olist.pbix` nesta pasta do projeto.
4. Exporte prints das 3 páginas para `imagens/` e use no GitHub/LinkedIn.
5. **Não** publique no Power BI Service com dados que você não possa expor —
   aqui são dados públicos da Olist, com atribuição (CC BY-NC-SA 4.0).
