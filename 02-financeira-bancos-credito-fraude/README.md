# Projeto 2 — Financeira/Bancos: risco de crédito

**Pergunta de negócio:** dado um pedido de crédito, qual a probabilidade de o
cliente ser mau pagador — e onde cortar a decisão (cutoff) para minimizar o
custo total dos erros, sabendo que aprovar quem não paga custa muito mais que
recusar quem pagaria?

**Resposta curta:** com regressão logística interpretável sobre dados públicos
reais, o modelo ordena bem o risco (AUC-ROC **0,803** no teste; **0,785** em
validação cruzada) e o corte ótimo pela matriz de custo 5:1 é **0,40** de
probabilidade de mau pagador — não 0,50. Nas faixas de risco, a
inadimplência real vai de **6,1%** (faixa A) a **52,1%** (faixa D).

## Dados (reais, públicos)

- **Fonte:** Statlog German Credit, UCI Machine Learning Repository —
  <https://archive.ics.uci.edu/dataset/144/statlog+german+credit+data>
- **Conteúdo:** 1.000 clientes de crédito na Alemanha, 20 variáveis conhecidas
  na concessão (conta corrente, histórico, valor, duração, poupança, emprego,
  idade etc.) e alvo binário bom/mau pagador.
- **Classe:** 700 bons (70%) e 300 maus (30%) — desbalanceada, como em banco real.
- **Valores em DM** (marco alemão, moeda da época da base). Tratamos como
  unidade monetária; a tradução para R$ no custo é ilustrativa e declarada.
- Download reproduzível: `python dados/baixar_dados.py` → `dados/german.data`.
  Nenhum dado sintético foi usado neste projeto.

## Método

1. **EDA** (`imagens/01_eda.png`, `02_eda_historico_duracao.png`): taxa de mau
   por saldo em conta e histórico; distribuição de valor e duração.
2. **Pré-processamento sem vazamento**: imputação (mediana/moda), escala e
   one-hot dentro de um `Pipeline` do scikit-learn, ajustado só no treino.
3. **Modelos interpretáveis**: regressão logística com `class_weight=balanced`
   e árvore de decisão rasa (profundidade 4), comparados em teste estratificado
   de 30% e validação cruzada de 5 dobras.
4. **Métricas certas para desbalanceamento**: precisão, recall, AUC-ROC e
   AUC-PR da classe mau — nunca só acurácia.
5. **Decisão por custo**: matriz de custo oficial da UCI para esta base
   (falso negativo = 5, falso positivo = 1); varredura de cutoff minimizando
   o custo total.
6. **Score e faixas**: `score = 1000 × (1 − PD)`, faixas A–D por probabilidade
   prevista fora da amostra (validação cruzada), conferidas contra a
   inadimplência real.
7. **Monitoramento em SQL**: inadimplência e perda esperada por faixa,
   simulação de política de cutoff, concentração de exposição e safra.

## Resultados (números conferíveis em `docs/resultados.json`)

### EDA — onde o risco mora

| Sinal | Taxa de mau pagador |
|---|---|
| Conta corrente negativa (< 0 DM) | **49,3%** |
| Conta corrente 0–200 DM | 39,0% |
| Conta corrente ≥ 200 DM | 22,2% |
| Sem conta corrente | **11,7%** |
| Histórico "sem crédito/sem atraso" | 62,5% (grupo pequeno, sem histórico = incerteza) |
| Histórico "conta crítica/outros créditos" | 17,1% (paradoxo conhecido da base: quem já tem crédito e segue no banco foi pré-selecionado) |

Valor mediano do crédito: 2.244 DM (bons) × 2.574,5 DM (maus) — mau pagador
pede um pouco mais, mas o saldo em conta separa muito mais que o valor.

### Modelos no teste (300 clientes: 210 bons, 90 maus)

| Modelo | Acurácia | AUC-ROC | AUC-PR | Precisão (mau) | Recall (mau) |
|---|---|---|---|---|---|
| **Regressão logística** | 0,727 | **0,803** | **0,641** | 0,531 | 0,767 |
| Árvore (prof. 4) | 0,617 | 0,698 | 0,451 | 0,419 | 0,722 |

Validação cruzada da logística (5 dobras, base inteira): AUC **0,785** —
perto do teste, sinal de que não houve sorte na divisão.
Como ler: precisão 0,531 = de cada 100 recusados como mau, 53 eram maus;
recall 0,767 = o modelo pegou 77% dos maus de verdade (no corte 0,5).

Maior coeficiente de risco: finalidade "educação" (A46) e poupança mínima
(A61, < 100 DM); maior proteção: sem conta corrente (A14) — coerente com a
EDA — e emprego de 7+ anos (A74). Lista completa em `docs/resultados.json`;
regras da árvore em `docs/arvore_regras.txt`.

### Cutoff e custo do erro

- Corte ótimo (custo 5:1): **prob. de mau ≥ 0,40 recusa**.
- Custo no teste: **146 unidades** no corte ótimo × 166 no corte 0,5
  (economia de 12% só de ajustar a decisão, sem trocar o modelo).
- Matriz no corte ótimo: 134 bons aprovados, 76 bons recusados (FP),
  14 maus aprovados (FN), 76 maus recusados (TP) — recall de mau sobe para
  76/90 = 84,4%, ao preço de recusar mais bons. É a troca que o custo 5:1 pede.
- Tradução ilustrativa em R$ (ticket mediano 2.319,5; perda de 50% do valor
  por FN = R$ 1.159,75; margem perdida de 10% por FP = R$ 231,95):
  custo total ilustrativo no teste = **R$ 33.864,70**.

### Score e faixas de risco (probabilidade fora da amostra, 1.000 clientes)

| Faixa | Prob. de mau | Clientes | Inadimplência real | Exposição (DM) |
|---|---|---|---|---|
| A baixo | < 15% | 214 | **6,1%** | 546.098 |
| B médio | 15–30% | 181 | 13,8% | 489.317 |
| C alto | 30–50% | 198 | 25,3% | 576.368 |
| D muito alto | ≥ 50% | 407 | **52,1%** | 1.659.475 |

A ordenação é monotônica e a calibração por faixa é razoável — é isso que
permite política diferenciada: aprovar A/B, análise manual em C, recusar ou
exigir garantia em D. Perda esperada por faixa (PD×50%×EAD) está nas
consultas SQL; a faixa D concentra a maior parte dela.

## Como reproduzir

```bash
cd 02-financeira-bancos-credito-fraude
python -m venv .venv && source .venv/bin/activate   # opcional
pip install -r requirements.txt
python dados/baixar_dados.py        # baixa a base real da UCI
python src/analise_credito.py       # EDA + modelos + cutoff + faixas
```

Saídas: `imagens/*.png`, `docs/resultados.json`,
`dados/german_credit_processado.csv`, `dados/carteira_scored.csv`.
SQL de monitoramento: `sql/01_monitoramento_carteira.sql` (PostgreSQL,
sobre `carteira_scored`).

## Limitações (dizer em entrevista, não esconder)

- Base antiga, alemã e pequena (1.000 linhas): serve para método, não para
  calibrar política de um banco brasileiro atual.
- Sem variáveis de bureau (Serasa/SPC), renda detalhada nem comportamento
  transacional — hoje os sinais mais fortes em crédito real.
- Variáveis sensíveis da base (sexo/estado civil, trabalhador estrangeiro)
  **não devem** entrar em modelo de produção (LGPD/discriminação); mantidas
  aqui só para reproduzir a base clássica, com o alerta documentado.
- Custo 5:1 e LGD de 50% são premissas declaradas; em produção viriam da
  contabilidade de perdas e da margem do produto.
- Fraude é outro problema (raríssima, adversarial, tempo real); este projeto
  cobre risco de crédito, e o desenho de métricas/custo se transfere.

## Estrutura

```
02-financeira-bancos-credito-fraude/
├── README.md
├── requirements.txt
├── dados/   baixar_dados.py, german.data, CSVs processado e scored
├── src/     analise_credito.py (pipeline completo, comentado)
├── sql/     01_monitoramento_carteira.sql
├── imagens/ EDA, ROC/PR/custo, matriz de confusão, faixas
└── docs/    resultados.json, arvore_regras.txt,
             glossario_e_erros.md, github_linkedin_entrevista.md
```

Estudo: comece por `docs/glossario_e_erros.md` (glossário, erros comuns e
roteiro) e use `docs/github_linkedin_entrevista.md` para publicar e treinar
a apresentação.
