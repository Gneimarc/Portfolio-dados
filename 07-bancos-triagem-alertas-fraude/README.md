# Projeto 7 — Bancos/Financeira: triagem e priorização de alertas de fraude

**Autor:** Glaube Neimar Carneiro — físico e analista de dados, Curitiba/PR
(ex-PUCPR; metrologia na SIVS em 2025). Portfólio de ciência de dados aplicada
a problemas operacionais reais.

**Problema:** o sistema antifraude gera alertas demais, a maioria falso
positivo. O analista de prevenção revisa a fila em ordem cronológica, gasta o
turno confirmando que transação legítima é legítima — e a fraude de alto valor
espera na fila junto com o ruído.

**Solução entregue:** uma camada de **triagem** entre o antifraude e o analista
que (1) pontua cada alerta com P(fraude), (2) ordena a fila pela **perda
esperada** `P(fraude) × valor`, (3) sugere **bloquear / revisar / liberar**
pelo menor custo esperado, com justificativa auditável por alerta, e (4) mede
o ganho contra a fila cronológica, a aleatória e ordenações alternativas.
Ferramenta funcional em Python: pipeline reproduzível, CLI, app Streamlit e
as mesmas regras em SQL.

**Resultado principal (base pública real, período de teste fora da amostra):**
numa fila de **2.662 alertas, 96,5% falsos positivos**, revisar os **27
primeiros** alertas da fila priorizada captura **80% do valor fraudado** —
contra **1.552** alertas na ordem cronológica e **2.130** ao acaso. Revisando
100 alertas, a fila priorizada captura **95,9% do valor** da fraude (FIFO:
12,1%) e obriga o analista a revisar **66 falsos positivos** em vez de 97.

---

## 1. A dor, com fontes

Sistemas de monitoramento são calibrados para não deixar fraude passar
(recall primeiro). O preço é volume de alerta que a operação humana não
absorve bem:

- **90–95% dos alertas de sistemas tradicionais baseados em regras são falsos
  positivos** (benchmark PwC citado desde 2018 em compilações setoriais), com
  custo de revisão manual estimado em **US$ 25–50 por alerta** em instituições
  de médio porte e conversão alerta→comunicação de suspeita abaixo de 5%.
  Fonte: compilação setorial da FluxForce com as referências primárias
  indicadas — <https://www.fluxforce.ai/statistics/false-positive-rates-transaction-monitoring>
- **Fadiga de alerta:** compilações do setor relatam equipes de fraude gastando
  a maior parte das horas investigando transações legítimas, com queda de
  acurácia de detecção quando o volume por analista sobe — o sistema criado
  para pegar fraude passa a escondê-la. Fonte:
  <https://www.fluxforce.ai/blog/fraud-alert-fatigue?hs_amp=true>
  (compilação de fornecedor que cita Gartner e Aite-Novarica; tratar os
  percentuais como ordem de grandeza setorial, não medição primária).
- **O custo total da fraude é múltiplo da perda direta:** no estudo *True Cost
  of Fraud 2025* da LexisNexis Risk Solutions (507 executivos de risco/fraude
  dos EUA e Canadá), cada US$ 1 perdido com fraude custa **mais de US$ 5** no
  total (US$ 5,75 em serviços financeiros nos EUA), somando investigação,
  compliance, remediação e reputação; **44%** das instituições ainda dependem
  principalmente de processos manuais. Fonte:
  <https://www.nasdaq.com/press-release/every-dollar-lost-fraud-costs-north-americas-financial-institutions-5-according>
- **No Brasil**, as perdas do sistema bancário com golpes e fraudes chegaram a
  **R$ 10,1 bilhões em 2024** (+17% sobre 2023), segundo a Febraban. Fonte:
  <https://www.biocatch.com/pt/blog/o-golpe-nao-invade-convence-e-os-tribunais-estao-provando-isso>
- **Falso positivo também custa cliente:** em verificação de identidade,
  falsos positivos são relatados como cerca de **3× mais frequentes que a
  fraude real**, e **42%** dos clientes legítimos barrados procuram a
  concorrência (Javelin Strategy & Research, citado em
  <https://legitimuz.com/falso-positivo-em-fraude-o-custo-invisivel-de-reprovar-o-cliente-legitimo/>).
  É por isso que a decisão aqui não é "bloquear tudo que é suspeito": barrar
  legítimo tem custo próprio, explícito no modelo de decisão.
- Em PLD/AML brasileiro, o falso positivo consome as mesmas horas de um caso
  real, pressiona os prazos regulatórios de análise/comunicação e gera fadiga
  de alerta que reduz a profundidade da análise. Fonte:
  <https://pt.cialdnb.com/blog/falsos-positivos-aml>

Leitura operacional: o gargalo não é só detectar — é **decidir a ordem e a
ação** sob capacidade limitada de revisão. É exatamente a camada construída
neste projeto. Como em metrologia, o ponto é medir a incerteza de cada item
(P(fraude)), ponderar pela consequência (valor em risco) e só então decidir.

## 2. Solução

```
transações ──► antifraude existente (sensível, recall alto)
                    │  gera a fila de alertas (maioria falso positivo)
                    ▼
              TRIAGEM (este projeto)
              ├─ P(fraude) por alerta (regressão logística interpretável)
              ├─ perda esperada = P(fraude) × valor × multiplicador
              ├─ fila ordenada por perda esperada (não por ordem de chegada)
              └─ ação pelo menor custo esperado:
                   liberar  → perda esperada
                   revisar  → custo de revisão (tempo do analista)
                   bloquear → (1 − P(fraude)) × custo de fricção
                    │
                    ▼
              analista revisa o topo da fila; o restante é liberado
              sem revisão manual ou bloqueado com justificativa registrada
```

Cada alerta sai com posição na fila, probabilidade, valor em risco, os três
custos comparados, a ação sugerida e os sinais que mais contribuíram para o
score — decisão reproduzível e auditável, não uma caixa-preta.

**Trava operacional:** acima de um teto de valor (padrão: 5.000), nunca há
bloqueio automático, mesmo com P(fraude) altíssima: o custo de barrar um
cliente legítimo de alto valor não é capturado por um custo de fricção fixo.
O alerta vai para decisão humana. No experimento, o alerta nº 1 da fila
(valor 25.691,16; P(fraude) 95,9%) é exatamente esse caso — e, no desfecho
real, era uma transação legítima. A trava evitou o bloqueio automático do
maior valor da fila.

## 3. Dados (reais, públicos)

- **Fonte:** *Credit Card Fraud Detection* — Machine Learning Group da
  Université Libre de Bruxelles (ULB) em colaboração com a Worldline:
  transações de cartão de portadores europeus em setembro de 2013, 2 dias.
  Página canônica: <https://www.kaggle.com/datasets/mlg-ulb/creditcardfraud>
  Download reproduzível sem conta Kaggle via espelhos públicos da mesma base
  (Hugging Face e OpenML, dataset 1597), em `dados/baixar_dados.py`.
- **Conteúdo:** **284.807 transações, 492 fraudes (0,173%)**; variáveis
  `Time`, `Amount`, `Class` e `V1`–`V28` (componentes PCA anonimizados na
  fonte, por confidencialidade). Valores monetários na unidade original da
  base. Nenhum dado sintético foi usado; os únicos números assumidos são as
  premissas de custo, declaradas na seção 5.
- **Divisão temporal 70/30:** treino com as primeiras 199.364 transações
  (384 fraudes); avaliação nas 85.443 seguintes (108 fraudes). Padronização,
  coeficientes e limiar de alerta são calculados só no treino — nada do
  período avaliado vaza para o modelo.

## 4. Método

1. **Modelo de P(fraude):** regressão logística implementada em NumPy
   (IRLS/Newton com regularização L2), sobre `V1`–`V28` + `log(valor)`.
   `Time` fica fora do modelo: é o relógio da fila, não sinal generalizável.
2. **Geração de alertas (o antifraude existente):** limiar sensível sobre o
   score, escolhido no treino para capturar **90% das fraudes**. É assim que
   sistemas reais são calibrados — e é isso que inunda a fila. No período de
   teste, esse limiar gerou **2.662 alertas (3,12% das transações)**, dos
   quais **2.568 (96,5%) são falsos positivos**, capturando 94 das 108
   fraudes (recall realizado de 87,0%) e 12.081,53 dos 14.566,58 de valor
   fraudado do período (82,9%). A fila reproduz, portanto, a patologia
   descrita na literatura: quase tudo é ruído.
3. **Priorização:** ordenação por perda esperada, comparada contra
   só-probabilidade, só-valor, cronológica (FIFO, o status quo) e aleatória
   (valor esperado exato, sem ruído de sorteio).
4. **Ação:** menor custo esperado entre liberar/revisar/bloquear, com a trava
   de bloqueio automático para valores altos.
5. **Métricas de operação, não só de modelo:** alertas necessários para
   capturar 50/80/90% do valor e dos casos; captura e falsos positivos
   revisados sob capacidade fixa (50/100/200/500); precisão no topo da fila;
   calibração do score. AUC-ROC/AUC-PR entram como sanidade do modelo.

## 5. Premissas de custo (explícitas e ajustáveis)

| Parâmetro | Padrão | Significado |
|---|---:|---|
| Custo de revisão | 15 | tempo do analista por alerta |
| Custo de fricção | 60 | barrar um cliente legítimo (contato, retrabalho, churn) |
| Multiplicador de perda | 1,0 | custo total por unidade fraudada (conservador; a LexisNexis mede > 5) |
| Teto de bloqueio automático | 5.000 | acima disso, decisão sempre humana |

São premissas operacionais declaradas, na unidade monetária da base — não
medições de um banco específico. CLI e app expõem todos os parâmetros para a
operação calibrar com os próprios custos; a sensibilidade é parte do produto.

## 6. Resultados medidos

Todos os números abaixo estão em `docs/resultados.json`, gerado pelo pipeline.

**Modelo (período de teste):** AUC-ROC **0,9703**; AUC-PR **0,7049** (a
métrica exigente com 0,17% de fraude). Calibração: nas faixas extremas o
score é bem calibrado (P > 0,8: previsto médio 95,3%, taxa real 95,3%); nas
intermediárias ele subestima (faixa 0,05–0,20: previsto 9,0%, real 20,0%) —
limitação registrada na seção 8.

### Quantos alertas revisar para capturar a fraude

| Estratégia de fila | 50% do valor | 80% do valor | 90% do valor | 80% dos casos |
|---|---:|---:|---:|---:|
| **Priorizada (perda esperada)** | **11** | **27** | **46** | 952 |
| Só probabilidade | 66 | 101 | 110 | **111** |
| Só valor | 85 | 259 | 451 | 2.296 |
| Cronológica (FIFO) | 858 | 1.552 | 2.015 | 1.767 |
| Aleatória (esperado) | 1.331 | 2.130 | 2.396 | 2.130 |

![Curva de captura](imagens/01_curva_captura.png)

### Sob capacidade fixa de revisão (100 alertas)

| Estratégia | Valor fraudado capturado | Casos capturados | Falsos positivos revisados |
|---|---:|---:|---:|
| **Priorizada (perda esperada)** | **95,9%** | 36,2% | 66 |
| Só probabilidade | 79,4% | **73,4%** | **31** |
| Só valor | 56,9% | 7,4% | 93 |
| Cronológica (FIFO) | 12,1% | 3,2% | 97 |
| Aleatória (esperado) | ~3,8% | 3,8% | ~96 |

![Falsos positivos revisados](imagens/02_falsos_positivos.png)

Contra o status quo (FIFO), revisar 100 alertas na ordem priorizada captura
**7,9× mais valor fraudado** e reduz os falsos positivos revisados de 97 para
66 (**−32%**); revisando 50, são 24 falsos positivos contra 48 (**−50%**).

### Ação sugerida reparte a fila

| Ação | Alertas | % da fila | Fraudes reais | Valor fraudado real | % do valor da fila |
|---|---:|---:|---:|---:|---:|
| Bloquear | 26 | 1,0% | 25 | 1.906,71 | 15,8% |
| Revisar | 57 | 2,1% | 25 | 9.649,26 | 79,9% |
| Liberar (sem revisão manual) | 2.579 | 96,9% | 44 | 525,56 | 4,4% |

Bloquear + revisar somam **83 alertas (3,1% da fila)** e concentram **95,6%
do valor fraudado** presente nela. Os 44 casos liberados são fraudes de valor
baixo (mediana da fraude na fila: 4,80) cujo custo esperado de revisão supera
a perda esperada sob as premissas declaradas — decisão econômica explícita,
reversível ao mudar os custos, não um erro escondido.

![Ações sugeridas](imagens/03_acoes_sugeridas.png)
![Precisão no topo da fila](imagens/04_precisao_topo.png)

### O trade-off que o produto precisa declarar

Priorizar por perda esperada otimiza **dinheiro**, não **número de casos**:
para capturar 80% dos casos, ela exige 952 revisões, contra 111 da fila
só-probabilidade — porque muitas fraudes são de valor baixo e vão para o fim
da fila. E no topo de 100, a fila só-probabilidade faz o analista revisar
menos falsos positivos (31 contra 66), pois a perda esperada também promove
transações legítimas de alto valor. A escolha depende do objetivo da
operação: proteger valor (perda esperada), limpar casos/contas comprometidas
(probabilidade) ou uma fila dupla com cotas para os dois objetivos — caminho
registrado nos próximos passos. O que não se sustenta, em nenhum objetivo, é
a fila cronológica.

## 7. Arquitetura e decisões técnicas

```
07-bancos-triagem-alertas-fraude/
├── README.md                  este documento
├── requirements.txt           pandas, numpy, matplotlib, streamlit
├── app_streamlit.py           mesa de triagem interativa (capacidade/custos)
├── dados/
│   ├── baixar_dados.py        download reproduzível da base (espelhos públicos)
│   └── alertas_priorizados.csv  fila do período de teste, pontuada e ordenada
├── src/
│   ├── triagem.py             núcleo: modelo, perda esperada, ação, métricas
│   ├── analise.py             pipeline: base → alertas → resultados/gráficos
│   └── cli.py                 fila do dia no terminal, com premissas ajustáveis
├── sql/
│   └── 01_triagem_alertas.sql mesmas regras em PostgreSQL + saúde da fila/SLA
├── imagens/                   gráficos deste README (gerados pelo pipeline)
├── docs/resultados.json       todos os números citados, auditáveis
└── tests/test_triagem.py      14 testes (unittest, sem dependência extra)
```

Decisões e por quê:

- **Regressão logística própria em NumPy, sem scikit-learn:** coeficientes
  auditáveis, contribuição de cada sinal por alerta
  (`coeficiente × valor padronizado`) e zero dependência pesada para rodar o
  núcleo. Num problema em que a decisão precisa ser justificada para
  compliance e para o cliente barrado, interpretabilidade vale mais que um
  ganho marginal de AUC de um modelo opaco.
- **Divisão temporal, não aleatória:** fraude muda com o tempo e a operação
  sempre decide sobre o futuro. Divisão aleatória inflaria as métricas.
- **Alertas gerados por limiar de recall, não pela verdade:** avaliar a
  triagem sobre a fila que o sistema realmente produziria (96,5% de falso
  positivo), e não sobre as transações rotuladas, é o que torna o ganho
  mensurável em termos operacionais.
- **Decisão por custo esperado, não por limiar fixo de probabilidade:** o
  mesmo P(fraude) pede ações diferentes conforme o valor em risco e os custos
  da operação. Limiar único de score ignora os dois.
- **SQL espelhando o Python:** a regra precisa rodar onde o alerta nasce
  (banco da operação), incluindo curva de captura retrospectiva, taxa de
  falso positivo por dia e SLA de alertas de alta perda esperada esperando.
- **Base bruta fora do repositório** (`.gitignore`, ~144 MB): o repositório
  carrega código, fila pontuada (2 MB) e resultados; a base é baixada por
  script com validação de tamanho.

## 8. Limitações

- **Sinais anonimizados:** `V1`–`V28` são componentes PCA da fonte; a
  justificativa por alerta mostra contribuições desses componentes, não
  sinais nomeados (dispositivo novo, distância geográfica, velocidade,
  beneficiário novo). Numa operação real, o mesmo desenho usa os sinais do
  antifraude e a justificativa ganha semântica de negócio.
- **Um único período e um único emissor (2013, Europa):** padrões de fraude,
  valores e canais mudaram (Pix, por exemplo, não existe nesta base). Os
  ganhos relativos entre estratégias são o achado transferível; os valores
  absolutos, não.
- **Calibração intermediária imperfeita:** o score ordena bem, mas subestima
  P(fraude) nas faixas médias, o que afeta a fronteira revisar/liberar.
  Recalibração (Platt/isotônica) numa janela de validação é o passo natural.
- **Custos assumidos, não medidos:** revisão, fricção e multiplicador são
  premissas declaradas e ajustáveis. Com custos reais da operação, a repartição
  bloquear/revisar/liberar muda — o app existe para essa calibração.
- **Valor fraudado concentrado:** poucos casos de alto valor dominam a curva
  de captura por valor; por isso os resultados reportam valor **e** casos, e
  o trade-off entre os dois objetivos está explicitado.
- **Sem retroalimentação:** o experimento é retrospectivo; não modela o
  efeito de bloquear sobre o comportamento do fraudador nem o aprendizado com
  os desfechos das revisões.

## 9. Como rodar

```bash
pip install -r requirements.txt

# 1) Baixar a base pública real (~144 MB, fora do git)
python dados/baixar_dados.py

# 2) Pipeline completo: modelo, alertas, fila, resultados e gráficos
python src/analise.py

# 3) Fila do dia no terminal (capacidade e custos da sua operação)
python src/cli.py --capacidade 100
python src/cli.py --capacidade 150 --custo-revisao 20 --custo-friccao 80 \
    --multiplicador 3 --exportar fila_do_dia.csv
#    Alertas próprios: CSV com colunas valor,p_fraude[,tempo]
python src/cli.py --alertas meus_alertas.csv --capacidade 100

# 4) Mesa de triagem interativa
streamlit run app_streamlit.py

# 5) Testes
python -m unittest discover -s tests -v
```

O SQL (`sql/01_triagem_alertas.sql`, PostgreSQL) pressupõe uma tabela
`alertas_fraude` mínima, cuja estrutura está no próprio arquivo.

## 10. Próximos passos do produto

1. **Fila dupla com cotas:** parte da capacidade para perda esperada (proteger
   valor) e parte para probabilidade (limpar casos/contas), com a cota
   otimizada pelo objetivo declarado da operação.
2. **Recalibração do score** em janela móvel (Platt/isotônica) e monitoramento
   de deriva de calibração e de taxa de falso positivo por canal.
3. **Sinais nomeados e regras de negócio** (dispositivo, geo, velocidade,
   beneficiário) substituindo os componentes PCA, mantendo a justificativa
   por contribuição.
4. **Aprendizado com desfecho:** cada revisão alimenta o modelo e a estimativa
   de custos reais (tempo de revisão, fricção observada, recuperação).
5. **SLA dinâmico:** prazo de revisão proporcional à perda esperada, com
   escalonamento automático — a consulta de SLA do SQL é o embrião.
6. **Validação em sombra (shadow mode):** rodar a triagem em paralelo à fila
   atual por um ciclo operacional e comparar captura, falsos positivos
   revisados e tempo até a decisão antes de virar a chave.

---

*Projeto de portfólio com dados públicos reais e premissas declaradas. Nenhum
número simulado é apresentado como medição: resultados vêm do pipeline
reproduzível acima e estão consolidados em `docs/resultados.json`.*
