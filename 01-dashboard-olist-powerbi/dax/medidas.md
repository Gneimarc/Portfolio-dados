# Medidas DAX — explicadas uma a uma

Todas as medidas assumem o modelo estrela deste projeto:
`fato_itens` (grão: item), `fato_pedidos` (grão: pedido), `dim_data`
(marcada como tabela de datas), `dim_cliente`, `dim_produto`, `dim_vendedor`,
`dim_status`. Relacionamentos 1:N da dimensão para os fatos, direção única.

**Convenção central:** pedido válido = status em
`delivered, shipped, invoiced, approved`. Para não repetir esse filtro em
toda medida, crie primeiro a medida-base e derive as outras dela.

> Formato sugerido em cada medida. No Power BI: clique na tabela
> `fato_pedidos` → **Nova medida** → cole o código → ajuste o formato.

---

## 1. Receita (medida-base)

```dax
Receita =
CALCULATE (
    SUM ( fato_itens[receita_item] ),
    fato_itens[order_status] IN { "delivered", "shipped", "invoiced", "approved" }
)
```
- **O que faz:** soma o preço dos itens (sem frete) só de pedidos válidos.
- **Por quê no fato_itens:** receita nasce no item. Somar `receita_pedido`
  do fato_pedidos também funciona, mas o fato_itens permite cortar por
  categoria e vendedor — o fato_pedidos não tem produto.
- **Formato:** moeda R$ com 2 casas. **Valor esperado sem filtros: R$ 13.433.961,52.**

## 2. Frete total

```dax
Frete =
CALCULATE (
    SUM ( fato_itens[frete] ),
    fato_itens[order_status] IN { "delivered", "shipped", "invoiced", "approved" }
)
```
Esperado: **R$ 2.232.171,40**. Frete nunca entra na receita: misturar os dois
infla o ticket e esconde o custo logístico.

## 3. Pedidos

```dax
Pedidos =
CALCULATE (
    DISTINCTCOUNT ( fato_pedidos[order_id] ),
    fato_pedidos[order_status] IN { "delivered", "shipped", "invoiced", "approved" }
)
```
- **Por quê DISTINCTCOUNT e fato_pedidos:** contar linhas do fato_itens
  contaria itens, não pedidos (111.744 itens ≠ 97.901 pedidos).
- Esperado: **97.901**.

## 4. Ticket médio

```dax
Ticket Medio = DIVIDE ( [Receita], [Pedidos] )
```
- `DIVIDE` em vez de `/`: retorna em branco se o denominador for zero,
  em vez de erro. Esperado: **R$ 137,22**.

## 5. Clientes únicos

```dax
Clientes Unicos = DISTINCTCOUNT ( dim_cliente[customer_unique_id] )
```
- **Armadilha clássica da Olist:** `customer_id` muda a cada pedido;
  quem identifica a pessoa é `customer_unique_id`. Contar `customer_id`
  daria ~99 mil "clientes" falsos. Esperado (com filtro de válidos via
  relacionamento): **94.699**. Sem filtro de status o número sobe um pouco;
  documente qual versão você mostra.

## 6. Receita por cliente

```dax
Receita por Cliente = DIVIDE ( [Receita], [Clientes Unicos] )
```
Esperado: **R$ 141,86**. Ticket médio × pedidos por cliente ≈ este valor;
a diferença entre os dois mostra recompra (aqui, quase não há: 97.901
pedidos para 94.699 clientes).

## 7. Itens vendidos e itens por pedido

```dax
Itens Vendidos =
CALCULATE (
    COUNTROWS ( fato_itens ),
    fato_itens[order_status] IN { "delivered", "shipped", "invoiced", "approved" }
)

Itens por Pedido = DIVIDE ( [Itens Vendidos], [Pedidos] )
```
Esperado: **111.744 itens; 1,14 item/pedido**.

## 8. Taxa de atraso

```dax
Pedidos Entregues = CALCULATE ( COUNTROWS ( fato_pedidos ), fato_pedidos[entregue] = 1 )

Pedidos Atrasados = CALCULATE ( COUNTROWS ( fato_pedidos ), fato_pedidos[atrasado] = 1 )

Taxa de Atraso = DIVIDE ( [Pedidos Atrasados], [Pedidos Entregues] )
```
- Denominador = só entregues (quem não foi entregue não pode atrasar ainda).
- Esperado: **7.826 / 96.478 = 8,11%**. Formato: percentual com 2 casas.

## 9. Avaliação média

```dax
Avaliacao Media = AVERAGE ( fato_pedidos[nota_avaliacao] )
```
Esperado: **4,09** (4,086). `AVERAGE` ignora nulos — 768 pedidos sem nota
não puxam a média para baixo. Cortando por atraso: no prazo **4,29**,
atrasado **2,57**. É o gráfico mais importante do painel.

## 10. Tempo médio/mediana de entrega

```dax
Dias Entrega Media =
CALCULATE ( AVERAGE ( fato_pedidos[dias_entrega] ), fato_pedidos[entregue] = 1 )

Dias Entrega Mediana =
CALCULATE ( MEDIAN ( fato_pedidos[dias_entrega] ), fato_pedidos[entregue] = 1 )
```
Esperado: média **12,56 dias**, mediana **10,22 dias**. Mediana < média
indica cauda longa de entregas muito demoradas — mostre as duas.

## 11. Taxa de cancelamento

```dax
Taxa de Cancelamento =
DIVIDE (
    CALCULATE ( COUNTROWS ( fato_pedidos ), fato_pedidos[order_status] = "canceled" ),
    COUNTROWS ( fato_pedidos )
)
```
Esperado: **625 / 99.441 = 0,63%**. Aqui o denominador é TODOS os pedidos,
não só os válidos — cancelado é justamente o que o filtro de válidos exclui.

## 12. Receita mês anterior e crescimento (inteligência de tempo)

```dax
Receita Mes Anterior =
CALCULATE ( [Receita], DATEADD ( dim_data[data], -1, MONTH ) )

Crescimento Mensal % =
DIVIDE ( [Receita] - [Receita Mes Anterior], [Receita Mes Anterior] )
```
- Exige `dim_data` marcada como tabela de datas e relacionamento ativo
  com os dois fatos. Sem isso, `DATEADD` retorna erro ou branco.
- Cuidado com os extremos da base: set–dez/2016 é esparso e set–out/2018
  está incompleto; crescimento nesses meses não significa nada.

## 13. Receita acumulada no ano (YTD)

```dax
Receita YTD = TOTALYTD ( [Receita], dim_data[data] )
```

## 14. Participação da categoria (% do total)

```dax
Receita % do Total =
DIVIDE (
    [Receita],
    CALCULATE ( [Receita], ALL ( dim_produto[categoria] ) )
)
```
- `ALL` remove o filtro de categoria do denominador, mantendo os demais
  filtros (período, UF). É o padrão para "% do total" em tabela.

## 15. Frete como % da receita

```dax
Frete % Receita = DIVIDE ( [Frete], [Receita] )
```
Esperado geral: **16,62%**. Por UF passa de 26% no Maranhão — onde o frete
come a margem. Ótima medida para a página de logística.

---

### Checklist de conferência (sem nenhum filtro no painel)

| Medida | Valor esperado |
|---|---|
| Receita | R$ 13.433.961,52 |
| Frete | R$ 2.232.171,40 |
| Pedidos | 97.901 |
| Ticket médio | R$ 137,22 |
| Itens vendidos | 111.744 |
| Pedidos entregues | 96.478 |
| Taxa de atraso | 8,11% |
| Avaliação média | 4,09 |
| Taxa de cancelamento | 0,63% |

Se algum cartão não bater, o problema quase sempre é: relacionamento
faltando, filtro de status esquecido ou contagem no grão errado.
