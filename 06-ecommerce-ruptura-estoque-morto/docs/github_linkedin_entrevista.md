# GitHub / LinkedIn / entrevista — Projeto 6

## Descrição curta (GitHub)

BI para e-commerce: por SKU, giro, cobertura, ponto de reposição, risco de
ruptura, estoque morto e capital imobilizado — com lista de ações priorizadas
(repor/promover/liquidar/pausar compra) e impacto em R$. Python (CLI +
Streamlit), SQL equivalente testado, validação em holdout com vendas reais da
Olist; estoque/custo simulados e declarados.

## Post de LinkedIn (rascunho)

O lojista descobre a ruptura quando o produto já acabou — e o estoque morto
quando o dinheiro já ficou preso.

Peguei um vendedor real (anonimizado) da base pública da Olist: 154 SKUs,
884 itens vendidos em 180 dias. Com as vendas reais e um snapshot de estoque
simulado e declarado, rodei as regras clássicas de gestão de estoque do
jeito que elas deveriam chegar ao lojista: não como dashboard, mas como
lista de decisão.

O que apareceu: 27,1% do capital imobilizado estava em 24 SKUs sem vender
há mais de 6 meses. Liquidar a 40% de desconto devolveria mais caixa do que
o custo desse estoque. E, ao mesmo tempo, 7 SKUs da curva A estavam a dias
de romper — sobra onde não gira, falta onde gira, na mesma loja.

Dois testes que fiz antes de confiar nas regras, só com vendas reais:
→ Ponderar "recência" na previsão de demanda piorou o erro (viés de +40%).
  Rejeitei e fiquei com a média de 180 dias.
→ SKU há 90+ dias sem venda: 83,3% não voltaram a vender nos 90 dias
  seguintes. Esperar é a decisão errada; promover/liquidar cedo libera o caixa.

Ferramenta em Python (CLI + Streamlit), mesmas regras em SQL com teste de
equivalência, alerta em HTML pronto para o e-mail de segunda-feira.
Código e método no GitHub: [link]

#ecommerce #dados #python #estoque #bi

## Perguntas prováveis de entrevista

- **Por que média de 180 dias e não previsão com ML?** Porque validei em
  holdout e a alternativa "mais esperta" perdeu. ML entra quando houver
  sazonalidade, promoções e histórico suficientes para bater a média fora da
  amostra — e a estrutura (demanda_dia por SKU) já aceita trocar o estimador.
- **O estoque é simulado; o projeto vale?** A Olist não publica estoque do
  vendedor. Separei o que é real do que é simulado, com semente e modelo
  declarados, e validei em dados reais as duas premissas que sustentam as
  regras. Com a exportação do ERP, só quatro colunas mudam.
- **Como você prioriza ruptura x estoque morto?** Impacto estimado em R$ por
  ação, com definição declarada para cada uma (margem em risco via falta
  esperada; caixa de liquidação; capital excedente; carregamento evitável) —
  sem somar definições diferentes num número único desonesto.
- **E a cauda longa?** Fora da regra de cobertura, monitorada por dias sem
  venda. Repor cauda sem giro recente é como o estoque morto nasce.
