# Textos prontos — GitHub, LinkedIn e entrevista

## Descrição do repositório (GitHub)
Dashboard de e-commerce com dados públicos da Olist (2016–2018): modelo
estrela com dois fatos (itens e pedidos), SQL testado, medidas DAX
documentadas e painel Power BI de vendas, logística e satisfação.
Receita analisada: R$ 13,43 milhões em 97.901 pedidos válidos.

## Post de LinkedIn (copiar e adaptar)
Concluí o primeiro projeto do meu portfólio de dados: um dashboard de
e-commerce construído sobre os dados públicos da Olist.

O que eu fiz:
• Modelei os dados em estrela, com dois fatos (itens e pedidos) para não
  misturar grãos — o erro mais comum em BI;
• Escrevi e testei 12 consultas SQL de negócio;
• Documentei 15 medidas DAX uma a uma (receita, ticket médio, taxa de
  atraso, avaliação, crescimento mensal...);
• Montei o painel em Power BI com páginas de visão geral, logística e produto.

O achado que mais me chamou atenção: 8,11% dos pedidos entregues atrasaram,
e a nota média do cliente cai de 4,29 para 2,57 quando isso acontece.
Entrega no prazo é, disparado, a maior alavanca de satisfação da operação.

Código e documentação completa no meu GitHub: [link]
Dados: Brazilian E-Commerce Public Dataset by Olist (CC BY-NC-SA 4.0).

#PowerBI #SQL #BusinessIntelligence #AnaliseDeDados #DAX

## Roteiro de entrevista (2 minutos)
1. **Contexto:** "Peguei os dados públicos da Olist, cerca de 100 mil
   pedidos de 2016 a 2018, para construir um painel de BI de ponta a ponta."
2. **Modelagem:** "Separei dois fatos: itens, para receita e categoria; e
   pedidos, para entrega, atraso e avaliação. Misturar os grãos contaria o
   mesmo pedido várias vezes nas métricas de entrega."
3. **Definições:** "Receita sem frete, pedido válido excluindo cancelados,
   cliente único pelo customer_unique_id — cada definição está documentada
   e conferível por SQL."
4. **Achado:** "8,11% de atraso, e a nota cai de 4,29 para 2,57 nos
   atrasados. Também vi recompra quase zero: 1,03 pedido por cliente."
5. **Limites:** "A base é histórica e as pontas da série são incompletas;
   eu filtro a série e documento o corte em vez de mostrar uma queda falsa."
6. **Próximo passo:** "Se fosse produção, eu ligaria o painel a uma fonte
   atualizada, criaria alertas de atraso por UF/vendedor e testaria o
   impacto de reduzir o prazo estimado nas regiões de frete mais alto."

## Perguntas prováveis e respostas curtas
- *"Por que dois fatos?"* → grãos diferentes; ver item 2 acima.
- *"Como você garante que o número está certo?"* → cada medida DAX tem o
  equivalente em SQL testado e um checklist de valores esperados.
- *"O que é contexto de filtro?"* → os filtros ativos no visual; CALCULATE
  modifica esse contexto, é assim que a medida de receita exclui cancelados
  mesmo sem segmentação de status na página.
