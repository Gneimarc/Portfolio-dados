# Textos prontos — GitHub, LinkedIn e entrevista

## Descrição curta do repositório (GitHub)

> Risco de crédito com dados públicos reais (German Credit/UCI): EDA,
> regressão logística interpretável, métricas para classe desbalanceada,
> cutoff ótimo pela matriz de custo 5:1, score por faixas e SQL de
> monitoramento de carteira. Python + scikit-learn + PostgreSQL.

## Post de LinkedIn (rascunho)

Construí um modelo de risco de crédito com a base pública German Credit
(1.000 clientes) para modelar como um banco decide aprovar ou recusar.

O que aprendi na prática:
• Acurácia engana: aprovar todo mundo acerta 70% e quebra o banco.
• O erro de aprovar quem não paga custa ~5x o de recusar quem pagaria —
  por isso o corte de decisão não é 0,5, e sim 0,40 neste caso.
• Modelo bom ordena e calibra: na faixa de menor risco, a inadimplência
  real foi 6,1%; na de maior, 52,1%.

Código, dados e documentação completa no meu GitHub. Projeto 2 de 5 do
meu portfólio de dados (BI, bancos, indústria, hospital e laboratórios).

## Roteiro de entrevista (2 minutos)

1. **Problema**: decidir concessão de crédito minimizando custo total, não
   maximizando acurácia.
2. **Dados**: base pública real da UCI, 1.000 clientes, 30% de maus pagadores,
   20 variáveis de concessão.
3. **Método**: pipeline sem vazamento (imputação + one-hot + escala dentro do
   pipeline), regressão logística balanceada vs. árvore rasa, validação
   cruzada estratificada e teste separado.
4. **Resultado**: AUC-ROC 0,80 no teste (0,78 em CV); saldo em conta corrente
   é o sinal mais forte — conta negativa, 49,3% de mau; sem conta, 11,7%.
5. **Decisão**: cutoff 0,40 pela matriz de custo 5:1 da própria UCI, reduzindo
   o custo de 166 para 146 unidades vs. corte 0,5; faixas A–D com
   inadimplência real de 6,1% a 52,1%.
6. **Limitações**: base antiga e alemã, sem variáveis de bureau atual;
   variáveis sensíveis devem sair em produção; próximo passo seria WoE/
   scorecard e monitoramento por safra, que já deixei em SQL.

## Perguntas prováveis e respostas curtas

- *Por que não acurácia?* Classe desbalanceada e custo assimétrico.
- *Por que logística e não XGBoost?* Interpretabilidade exigida em crédito
  (explicar recusa ao cliente e ao regulador); a árvore rasa foi pior (AUC 0,70).
- *Como escolheu o cutoff?* Minimizando custo FN×5 + FP×1 na curva de custo.
- *O modelo está calibrado?* Por faixas, sim na ordenação e razoavelmente nos
  níveis; calibração fina pediria Platt/isotônica com mais dados.
