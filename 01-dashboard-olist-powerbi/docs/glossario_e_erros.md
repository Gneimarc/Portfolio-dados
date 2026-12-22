# Glossário e erros comuns

## Glossário rápido
- **Grão:** o que uma linha da tabela representa. fato_itens = 1 item;
  fato_pedidos = 1 pedido. Quase todo erro de BI nasce de grão errado.
- **Modelo estrela:** fatos no centro, dimensões ao redor, relacionamentos
  1:N. **Constelação:** dois ou mais fatos compartilhando dimensões (nosso caso).
- **Medida DAX:** cálculo avaliado no contexto do visual (filtros da página,
  do gráfico e das segmentações). Diferente de coluna calculada, que é
  calculada linha a linha na atualização.
- **Contexto de filtro:** o conjunto de filtros ativos quando a medida é
  calculada. `CALCULATE` é a função que modifica esse contexto.
- **Ticket médio:** receita ÷ pedidos. **Taxa de atraso:** atrasados ÷ entregues.
- **Customer_unique_id:** identidade da pessoa na Olist; `customer_id` é por pedido.

## Erros comuns (e como evitar)
1. **Contar pedidos no fato_itens com COUNTROWS** → conta itens (111.744)
   em vez de pedidos (97.901). Use DISTINCTCOUNT no fato_pedidos.
2. **Somar receita com frete** → infla ticket e esconde custo logístico.
   Receita e frete são medidas separadas.
3. **Esquecer o filtro de status** → cancelados entram na receita.
   A medida-base já filtra; derive as outras dela.
4. **Contar clientes por customer_id** → ~99 mil "clientes" falsos.
   Use customer_unique_id.
5. **Não marcar a tabela de datas** → DATEADD/TOTALYTD retornam branco/erro.
6. **Relacionamento bidirecional sem necessidade** → filtros vazando entre
   fatos e números que mudam sem explicação. Mantenha direção única.
7. **Ler a cauda da série como queda** → set–out/2018 está incompleto na
   base; filtre a série até ago/2018 e documente o corte.
8. **Média de nota com nulos virando zero** → no DAX, AVERAGE ignora nulos;
   no SQL, AVG também. Se você preencher nulo com 0, a nota despenca.
9. **Dividir com `/` em vez de DIVIDE** → erro de divisão por zero em
   recortes vazios. DIVIDE retorna branco.
10. **Publicar sem declarar a fonte** → os dados são da Olist, licença
    CC BY-NC-SA 4.0: atribuição obrigatória, uso não comercial.

## Decisões deste projeto (e alternativas)
- **Dois fatos em vez de um:** um fato único no grão de item obrigaria
  DISTINCTCOUNT em toda métrica de pedido e duplicaria nota/atraso por item.
  Dois fatos deixam cada medida no seu grão natural.
- **Pagamento principal:** pedidos podem ter vários pagamentos; guardamos o
  tipo de maior valor + soma total. Alternativa seria uma ponte
  pedido×pagamento — mais fiel, mais complexa para o painel.
- **Avaliação mais recente por pedido:** duplicidades raras; manter a última
  evita contar o mesmo pedido duas vezes na nota.
- **Receita sem frete:** segue a prática de marketplace (frete é repasse/
  custo logístico). Se a empresa definir receita bruta com frete, basta
  somar as duas medidas — por isso elas são separadas.
