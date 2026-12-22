# Glossário bancário e erros comuns — Projeto 2

## Glossário

- **Inadimplência**: cliente que não paga no prazo contratado. Em bancos,
  costuma-se marcar inadimplência relevante a partir de 90 dias de atraso.
- **PD (Probability of Default)**: probabilidade de o cliente inadimplir num
  horizonte (ex.: 12 meses). É a saída do nosso modelo: `prob_mau`.
- **LGD (Loss Given Default)**: fração do valor que se perde se inadimplir,
  já descontado o que se recupera em cobrança/garantia. Usamos 50% ilustrativo.
- **EAD (Exposure at Default)**: quanto estará exposto no momento do calote
  (saldo devedor). Aqui, o valor do crédito.
- **Perda esperada (EL)**: `EL = PD × LGD × EAD`. É a base da provisão (PDD)
  que o banco constitui antes do calote acontecer.
- **Score**: número que resume o risco (aqui 0–1000, maior = melhor cliente).
  Score é só uma transformação monótona da PD: `1000 × (1 − PD)`.
- **Cutoff (corte)**: limiar de decisão. Prob. de mau abaixo do corte aprova;
  acima, recusa ou manda para análise manual. Cutoff é decisão de negócio
  (custo do erro), não do modelo.
- **Falso negativo (FN)**: aprovar quem não paga. Erro caro: perda do principal.
- **Falso positivo (FP)**: recusar quem pagaria. Erro barato: margem perdida.
- **Precisão**: dos recusados como mau, quantos eram maus de verdade.
- **Recall**: dos maus de verdade, quantos o modelo pegou.
- **AUC-ROC**: probabilidade de um mau sorteado ter prob. maior que um bom
  sorteado. 0,5 = chute; 1,0 = perfeito. Mede ordenação, não calibração.
- **AUC-PR**: área sob precisão×recall; mais sensível que a ROC quando a
  classe positiva (mau) é minoria.
- **Calibração**: prob. prevista de 30% deve virar ~30% de inadimplência real
  naquele grupo. Testamos por faixas de risco.
- **Safra (vintage)**: grupo de créditos concedidos no mesmo mês; acompanha-se
  a inadimplência de cada safra ao longo do tempo para detectar piora recente.
- **KS (Kolmogorov–Smirnov)**: maior distância entre as distribuições
  acumuladas de bons e maus; métrica clássica de score bancário.
- **WoE/IV**: Weight of Evidence e Information Value, transformação clássica
  de variáveis categóricas em scorecards bancários tradicionais.

## Erros comuns (e como este projeto evita cada um)

1. **Olhar só acurácia com classe desbalanceada.** Com 30% de maus, aprovar
   todo mundo dá 70% de acurácia e prejuízo máximo. Usamos precisão, recall,
   AUC-ROC, AUC-PR e custo.
2. **Usar cutoff 0,5 por padrão.** O corte certo vem do custo assimétrico:
   aqui, 0,40 minimiza o custo 5:1 no teste.
3. **Vazamento (leakage)**: usar variável que só existe depois da decisão
   (ex.: dias de atraso do próprio contrato) para "prever" o atraso.
   Só usamos dados conhecidos na concessão.
4. **Pré-processar antes de separar treino/teste** (escala/imputação vendo o
   teste). Tudo está dentro do `Pipeline`, ajustado só no treino.
5. **Achar que AUC boa = prob. calibrada.** Ordenar bem não garante que
   30% previsto seja 30% real; por isso a tabela de faixas.
6. **Usar atributo sensível como variável.** A base traz sexo/estado civil e
   trabalhador estrangeiro, que aparecem entre coeficientes fortes. Em banco
   real isso é proibido/discutível (LGPD, discriminação): o correto é excluir
   e documentar. Mantivemos só para reproduzir a base clássica e sinalizar.
7. **Tratar score como verdade absoluta.** Score resume o passado da carteira;
   mudança de cenário (juros, desemprego) exige revalidação e monitoramento
   por safra — daí as consultas SQL de monitoramento.
8. **Ignorar o custo de recusar bom cliente.** Modelo que recusa todo mundo
   tem inadimplência zero e receita zero. A matriz de custo equilibra os dois.

## Roteiro de estudo (ordem sugerida)

1. Rode `dados/baixar_dados.py` e `src/analise_credito.py`; confira os
   números do README em `docs/resultados.json`.
2. Refaça a EDA mudando uma variável por vez (poupança, finalidade, idade).
3. Troque `class_weight` e veja precisão/recall se moverem em sentidos opostos.
4. Varie a razão de custo (2:1, 5:1, 10:1) e observe o cutoff ótimo andar.
5. Rode as consultas de `sql/01_monitoramento_carteira.sql` num PostgreSQL
   local carregando `dados/carteira_scored.csv`.
6. Exercício: exclua as variáveis sensíveis e meça quanto a AUC cai.
7. Exercício: implemente WoE + regressão logística (scorecard clássico) e
   compare com o one-hot atual.
