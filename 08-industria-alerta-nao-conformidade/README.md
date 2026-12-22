# Projeto 8 — Indústria/Qualidade: alerta precoce de não conformidade

**Problema:** numa fábrica, o defeito costuma aparecer só na inspeção final —
quando o lote já consumiu material, horas-máquina e prazo, e a única saída é
retrabalho, refugo, segregação e atraso de entrega. Os sinais de que isso ia
acontecer (deriva da média, proximidade do limite de especificação, sensores
saindo do padrão) já existiam durante a produção; ninguém os transformou em
decisão a tempo.

**Solução entregue:** ferramenta em Python (CLI + painel Streamlit + SQL de
monitoramento) que pontua cada lote/turno **antes** da inspeção final, com
semáforo verde/amarelo/vermelho, ação recomendada (ajustar o processo,
inspecionar 100%, segregar o lote) e estimativa de custo em R$. Duas frentes
complementares:

1. **Linha com especificação de engenharia** — regras de CEP (margem até o
   limite, EWMA de deriva, tendência, sensores) sobre medições em processo.
   Demonstrada numa linha de usinagem simulada declarada, com verdade
   plantada conhecida, para medir antecedência e custo evitado.
2. **Processo com centenas de sensores** — regressão logística interpretável
   sobre a base **real** SECOM (UCI), validada cronologicamente: treinada no
   passado, avaliada no futuro, como seria em produção.

**Autor:** Glaube Neimar Carneiro — físico e analista de dados, Curitiba/PR.
Experiência em metrologia/qualidade (consultoria técnica, 2025) e estatística
aplicada; este projeto conecta as duas pontas: CEP clássico e modelo
preditivo, com a mesma pergunta de negócio — *dá para saber antes?*

---

## 1. A dor, com números de mercado

O custo de descobrir tarde tem nome na literatura de qualidade: **custo da má
qualidade (COPQ, *cost of poor quality*)** — falhas internas (refugo,
retrabalho, reinspeção, lote retido) mais falhas externas (devolução,
garantia, frete urgente). A ASQ estrutura o custo da qualidade nessas
categorias e registra que, segundo o relatório *2025 ASQE Insights on
Excellence*, apenas 31% dos respondentes dizem entender plenamente o impacto
dos custos da qualidade no resultado financeiro — ou seja, na maioria das
plantas esse custo nem é medido direito
([ASQ — Cost of Quality](https://asq.org/quality-resources/cost-of-quality)).

Ordens de grandeza reportadas:

- Estimativas atribuídas à ASQ situam os custos relacionados à qualidade em
  **15% a 20% das vendas** em muitos fabricantes; só **refugo + retrabalho**
  chegam a **2,2% da receita** no fabricante médio (benchmark APQC), contra
  menos de 0,6% nos melhores desempenhos
  ([compilação de estatísticas de qualidade industrial](https://manufacturingleadgeneration.com/manufacturing-quality-statistics/)).
- Em usinagem pequena sem controle, o custo da não qualidade **passa de 5%
  do faturamento** com frequência; o exemplo trabalhado da fonte soma
  R$ 8.300/mês numa empresa que fatura R$ 120 mil — **quase 7% do
  faturamento**, "boa parte do lucro" — com hora-máquina a R$ 140/h e
  inspeção a R$ 60/h
  ([Downway — Custo da não qualidade: refugo e retrabalho em R$](https://downway.com.br/blog/custo-da-nao-qualidade-como-medir-refugo-e-retrabalho-na-fabrica)).
- Com margens líquidas industriais frequentemente entre 5% e 12%, uma taxa
  de refugo de apenas 3% pode consumir até um terço do lucro líquido; e o
  retrabalho cobra duas vezes — a peça consome recurso de novo para gerar uma
  única unidade vendável, derrubando o OEE
  ([SIG 2000 — Gestão de perdas, refugos e retrabalho](https://www.sig2000.com.br/blog/gestao-de-perdas-refugos-e-retrabalho-como-estancar-vazamentos-na-margem-industrial)).
- A regra prática **1-10-100** resume por que o momento da detecção importa:
  cada dólar gasto em prevenção evita cerca de US$ 10 de falha interna
  detectada na inspeção final e US$ 100 de falha externa no cliente
  ([ASQ — Demystifying Cost of Quality](https://asq.org/quality-progress/articles/standard-issues-demystifying-cost-of-quality?id=70786ec4654247f3839824b2a69ae918&srsltid=AfmBOop0cMP04UhYhz5Rs2tlSnb-F5X5eQdcvwML5JBwHyYnB5bk2vFO)).

É exatamente a alavanca deste projeto: mover a detecção da inspeção final
(o "10") para durante o processo (perto do "1"), usando dados que a fábrica
já coleta — amostra em processo, sensores da máquina, desgaste da ferramenta.

## 2. A solução

### 2.1 Linha com especificação: escore de risco por lote (regras de CEP)

Para cada lote, a partir **somente** de medições em processo (média e desvio
da amostra de n=25, temperatura, vibração, desgaste da ferramenta), quatro
subescores explicáveis de 0–100 são combinados:

| Subescore | Peso | O que mede |
|---|---:|---|
| Margem até o limite | 45% | `min(LSE−média, média−LIE)/σ` — proximidade da especificação (Cpk instantâneo) |
| Deriva (EWMA λ=0,30) | 25% | Deslocamento persistente da média vs. alvo, suavizando o ruído da amostra |
| Tendência | 15% | Inclinação das últimas 6 médias afastando do alvo (desgaste em curso) |
| Sensores | 15% | Temperatura, vibração e desgaste em escala física declarada |

| Semáforo | Escore | Ação recomendada |
|---|---:|---|
| 🟢 Verde | < 50 | Seguir produzindo; manter amostragem em processo |
| 🟡 Amarelo | 50–69 | Ajustar o processo agora (corrigir offset/verificar ferramenta) e dobrar a amostragem |
| 🔴 Vermelho | ≥ 70 | Segregar o lote, inspecionar 100% e parar para troca de ferramenta/ajuste |

Cada lote pontuado sai com fração defeituosa esperada (normal com média/desvio
da amostra), custo estimado se reprovar só na inspeção final e custo da ação.

### 2.2 Processo com sensores: modelo interpretável (SECOM real)

Quando não há uma especificação única — há 590 sinais de processo — o alerta
vem de uma **regressão logística L2** sobre os sensores mais informativos.
O coeficiente de cada sensor é legível ("+1σ neste sensor multiplica a chance
de falha por e^0,70 ≈ 2,0"), o que permite ao time de qualidade investigar a
variável certa em vez de receber uma caixa-preta. O limiar de alerta é definido
por **orçamento de inspeção**: a fábrica decide quantas unidades consegue
segregar (padrão: as 15% mais arriscadas) e o modelo diz quais são.

### 2.3 Fechamento do ciclo (SQL)

Alerta sem acompanhamento vira ruído. O SQL em `sql/` estrutura o ciclo
completo: medições em processo → alertas pontuados → desfecho da inspeção
final → consultas de precisão/recall por turno, antecedência por ciclo de
ferramenta, custo semanal da NC tardia vs. custo das ações e a lista de
falsos negativos para revisão de regra/limiar.

## 3. Dados — o que é real e o que é simulado

| Frente | Fonte | Natureza |
|---|---|---|
| Sensores | **SECOM**, UCI Machine Learning Repository: 1.567 unidades de uma linha real de semicondutores (19/07–17/10/2008), 590 sinais de processo anonimizados, falha conhecida só no teste final: 104 falhas (**6,64%**) | **Real**, pública (CC BY 4.0) |
| Linha de usinagem | Script `dados/gerar_linha_simulada.py` (semente 42): eixo Ø25,00 mm, especificação 24,94–25,06, σ≈0,014 mm (Cpk inicial ≈1,43), 180 lotes de 400 peças, deriva de ~0,0035 mm/lote por desgaste de ferramenta com troca tardia, causas especiais ocasionais | **Simulado**, declarado |

Por que as duas? A base real prova que sinais de processo antecipam a falha
do teste final, mas não traz especificação, lote, turno nem custo — fábrica
não publica isso. A linha simulada, com verdade plantada conhecida, é onde
antecedência, ação recomendada e custo evitado podem ser medidos sem inventar
número de fábrica real. Nenhum número simulado é apresentado como real; o
Projeto 3 deste portfólio (CEP: Pareto, cartas X-barra/R, Cp/Cpk, Gage R&R)
é a base metodológica reaproveitada aqui.

Fonte da base real: McCann & Johnston (2008), *SECOM* [Dataset], UCI Machine
Learning Repository — https://archive.ics.uci.edu/dataset/179/secom

## 4. Resultados medidos

### 4.1 Linha de usinagem (simulada declarada, 180 lotes × 400 peças)

Na série gerada **sem intervenção** (para medir a antecedência contra a
reprovação real de cada ciclo), 24 lotes (13,3%) reprovaram na inspeção final
(critério: >2% de peças fora da especificação), somando 563 peças defeituosas.

| Métrica | Resultado |
|---|---|
| Alertas emitidos | 76 lotes (38 amarelos, 38 vermelhos) de 180 |
| **Recall** | **100%** — nenhum lote não conforme passou sem alerta (24/24) |
| Precisão, mesmo lote | 31,6% (24/76) |
| **Precisão, horizonte de 3 lotes** | **81,6%** — alerta seguido de NC no lote ou nos 3 seguintes |
| **Antecedência** | **mediana de 3 lotes** antes da 1ª reprovação do ciclo; alerta prévio em **15 de 15 ciclos** com NC |
| Episódios de alerta | 21, dos quais 6 sem NC subsequente (alarme falso) |

A precisão "mesmo lote" pune justamente o que o produto promete: um alerta
3 lotes antes da reprovação conta como falso positivo nela, e como acerto na
precisão por horizonte. As duas são reportadas para não esconder o custo
operacional de alertar cedo — 42% dos lotes em amarelo/vermelho é carga real
para o time, e a seção 5 mostra o que acontece ao apertar o limiar.

![Deriva e alerta](imagens/01_deriva_e_alerta.png)

### 4.2 Custo evitado estimado (premissas declaradas)

Premissas (ajustáveis em `src/alerta.py`, classe `Custos`; âncoras de
hora-máquina/inspeção do exemplo de usinagem citado na seção 1):

- lote de 400 peças; refugo R$ 46/peça; retrabalho R$ 35/peça (15 min a
  R$ 140/h); 60% das defeituosas retrabalham, 40% refugam;
- custo de atraso por lote NC: R$ 900 (hora extra/frete urgente/reprogramação);
- ação amarela (ajuste): R$ 350, eficácia de 85% sobre o custo da NC;
- ação vermelha (segregar + inspeção 100% + ajuste): R$ 830, eficácia de 95%.

Contabilidade **por episódio de alerta**: a intervenção é paga uma vez por
sequência consecutiva de lotes alertados, porque é ela que interrompe a
deriva — cobrar a troca de ferramenta em todo lote alertado contaria a mesma
troca várias vezes. Alarme falso paga a ação sem benefício; NC sem alerta
prévio custa o valor cheio.

| Cenário | Custo da NC no período |
|---|---:|
| Só inspeção final (como hoje) | R$ 36.020 |
| Com alerta precoce | R$ 17.564 |
| **Custo evitado estimado** | **R$ 18.457 (51,2%)** |

![Custo evitado](imagens/02_custo_evitado.png)

Leitura honesta: é uma estimativa **contrafactual sobre série simulada**, com
eficácias premissadas — serve para dimensionar a ordem de grandeza e para o
gestor trocar as premissas pelos números da própria planta (o painel Streamlit
expõe limiares e custo de atraso). A variante ultraconservadora — pagar a ação
em *todo* lote alertado, sem que a intervenção interrompa a deriva — não se
paga (R$ 46.892); ela está registrada em `docs/resultados.json` porque expõe
a condição de sucesso do produto: **o alerta só vale se a ação interromper a
causa**, não se virar inspeção extra permanente.

### 4.3 SECOM real (teste cronológico: treino 1.096 unidades, teste 471)

Divisão **temporal** (70% passado / 30% futuro), seleção de sensores e
hiperparâmetros escolhidos só dentro do treino (validação rolling-origin),
limiar tirado de probabilidades fora da amostra. Taxa de falha no teste:
5,52% (26/471).

| Métrica | Resultado |
|---|---|
| Modelo final | 5 sensores de 590 (440 úteis após limpeza), λ=10, balanceado |
| AUC validação rolling-origin | 0,592 (folds: 0,705 / 0,511 / 0,561) |
| **AUC no futuro (teste)** | **0,626** |
| Unidades alertadas | 67 de 471 (**14,2%**, orçamento de 15%) |
| **Falhas capturadas (recall)** | **11 de 26 (42,3%)** |
| Precisão do alerta | 16,4% — **3,0× a taxa base** de 5,52% |
| Curva de captura | top 10% de risco → 34,6% das falhas; top 20% → 50,0% |

![SECOM: captura e sensores](imagens/03_secom_captura_e_sensores.png)

Os sensores que mais pesam são s060 (+0,70), s130 (+0,59) e s022 (+0,40) por
+1σ — anonimizados na base pública; numa planta real, cada coeficiente aponta
a variável de processo a investigar primeiro. O desempenho é modesto e é
reportado como é: o SECOM é conhecido pela deriva temporal (manutenção,
lotes de material, desgaste mudam o processo entre treino e teste), e
validações aleatórias — que misturam passado e futuro — inflam o resultado
([estudo de validação cronológica no SECOM](https://link.springer.com/article/10.1186/s44147-026-01371-2)).
Aqui a pergunta respondida é a operacional: *segregando ~14% das unidades
mais arriscadas, capturo 42% das falhas que hoje só aparecem no teste final,
com precisão 3× a de sortear.*

## 5. Decisões técnicas e por quê

- **Regras de CEP antes de machine learning na linha com especificação.**
  Quando há limite de engenharia, margem em sigmas + EWMA + tendência são
  auditáveis pelo time de qualidade, não exigem histórico rotulado e atacam
  a causa física conhecida (desgaste). ML entra onde a física não cabe numa
  especificação única: centenas de sensores.
- **Escore 0–100 com subescores nomeados**, não probabilidade opaca: o
  inspetor vê *por que* o lote alertou (margem? deriva? sensor?) e a ação
  muda conforme a causa. Pesos e escalas estão comentados no código.
- **Limiar amarelo em 50** pelo compromisso medido na sensibilidade abaixo:
  em 40, a antecedência mediana sobe para 4 lotes, mas 100 de 180 lotes
  alertam (precisão por horizonte de 70,0%); em 60, a precisão sobe a 88,7%,
  mas a antecedência cai para 1 lote — tarde demais para ajustar sem segregar.

![Sensibilidade ao limiar](imagens/04_sensibilidade_limiar.png)

- **Logística implementada em NumPy (IRLS/Newton com L2)**, sem
  scikit-learn: projeto leve, coeficientes auditáveis linha a linha e nenhuma
  dependência pesada para reproduzir. Winsorização em ±5σ porque o SECOM tem
  outliers extremos que destroem a logística; imputação por mediana e
  seleção de sensores **só com dados de treino** para não vazar o futuro.
- **Validação cronológica em tudo.** Divisão aleatória num processo com
  deriva mede o passado, não o desempenho em produção. Hiperparâmetros por
  rolling-origin dentro do treino; o teste futuro é tocado uma vez.
- **Limiar por orçamento de inspeção**, não por F1: a restrição real da
  fábrica é quantas unidades a equipe consegue segregar por turno. O limiar
  sai de probabilidades fora da amostra — limiar tirado do próprio treino
  subalerta no futuro (medido durante o desenvolvimento: alertava 6% em vez
  dos 15% orçados).
- **Custo como premissa explícita e parametrizável**, não como verdade:
  classe `Custos` documentada, sliders no painel e as duas contabilidades
  (episódio e conservadora) registradas.

## 6. Arquitetura e estrutura

```
08-industria-alerta-nao-conformidade/
├── README.md
├── requirements.txt
├── app_streamlit.py            # painel: linha (CEP) + SECOM (sensores)
├── dados/
│   ├── baixar_secom.py         # baixa a base real da UCI -> secom.csv.gz
│   ├── secom.csv.gz            # base real (1.567 × 590 sensores + fail)
│   ├── gerar_linha_simulada.py # linha simulada declarada (semente 42)
│   ├── linha_simulada.csv      # 180 lotes com medições e desfecho final
│   └── alertas_lotes.csv       # saída pontuada da análise
├── src/
│   ├── alerta.py               # núcleo: regras de CEP, escore, custo, logística
│   ├── analise.py              # gera gráficos + docs/resultados.json
│   └── cli.py                  # CLI: lotes | lote | secom
├── sql/
│   └── 01_monitoramento_alertas.sql  # schema + 5 consultas de fechamento
├── imagens/                    # 4 gráficos da análise
├── docs/resultados.json        # todas as métricas em formato legível por máquina
└── tests/test_alerta.py        # 8 testes (unittest)
```

Fluxo: medições em processo → `pontuar_lotes` / modelo de sensores → escore +
semáforo + ação + custo → painel/CLI para o turno e SQL para o acompanhamento
semanal (precisão, antecedência, custo, falsos negativos).

## 7. Como rodar

```bash
cd 08-industria-alerta-nao-conformidade
pip install -r requirements.txt

# dados (a base real já vem no repositório; estes comandos a regeneram)
python3 dados/baixar_secom.py          # UCI SECOM -> dados/secom.csv.gz
python3 dados/gerar_linha_simulada.py  # linha simulada declarada

# análise completa: gráficos + docs/resultados.json
python3 src/analise.py

# CLI — pontuar lotes de um CSV de medições em processo
python3 src/cli.py lotes --csv dados/linha_simulada.csv
# CLI — consulta rápida de um lote no turno
python3 src/cli.py lote --media 25.024 --desvio 0.015 \
    --temperatura 70 --vibracao 3.1 --desgaste 72
# CLI — treinar/avaliar o modelo de sensores na base real
python3 src/cli.py secom --orcamento 0.15

# painel
streamlit run app_streamlit.py

# testes
python3 -m unittest discover -s tests -v
```

Dependências: numpy, pandas, scipy, matplotlib, streamlit. O núcleo
(`src/alerta.py`) usa só numpy/pandas/scipy.

## 8. Limitações

- **A linha de usinagem é simulada.** Antecedência, recall de 100% e custo
  evitado valem para a verdade plantada (deriva suave por desgaste, σ
  conhecido); uma planta real tem causas especiais não modeladas, erro de
  medição (ver Gage R&R no Projeto 3) e amostragem irregular. O número
  transferível é o método e a ordem de grandeza, não os 51,2%.
- **Custo evitado é contrafactual** com eficácias premissadas (85%/95%) e
  série gerada sem intervenção. Validar exige piloto com grupo de comparação
  ou implantação escalonada por linha/turno.
- **SECOM: desempenho modesto e deriva temporal forte** (AUC de validação
  entre 0,51 e 0,70 conforme a janela). Sensores anonimizados impedem ação
  física direta; com sensores nomeados, o passo seguinte é cruzar coeficiente
  com FMEA/Ishikawa. Antecedência em horas não é mensurável na base (o
  carimbo é do teste final, não do início do processo).
- **Carga de alertas**: no ponto de operação escolhido, 42% dos lotes da
  linha simulada ficam em amarelo/vermelho. Em produção, isso pede calibração
  por linha e registro de ação executada (o SQL já prevê) para não gerar
  fadiga de alerta.
- O escore supõe normalidade para a fração defeituosa esperada e σ de curto
  prazo conhecido (Fase I); processo fora de controle torna a estimativa uma
  fotografia, não uma previsão — o alerta, porém, continua válido como sinal.

## 9. Próximos passos do produto

1. **Piloto em uma linha real**: importar medições em processo existentes
   (planilha/MES), calibrar pesos/limiares com o histórico de NC da planta e
   medir antecedência e custo com premissas da própria fábrica.
2. **Registro de ação e aprendizado**: fechar o ciclo alerta → ação executada
   → desfecho (schema já desenhado) para recalibrar limiares por turno/linha
   e aposentar regra que não paga seu custo de alarme falso.
3. **Integração**: pontuação automática a cada lote (job agendado sobre o
   banco do SQL) e notificação ao líder de turno só no vermelho.
4. **Sensores nomeados**: onde houver telemetria de máquina, substituir a
   seleção univariada por seleção com estabilidade temporal e monitorar
   deriva dos coeficientes (retreino programado), dado o que o SECOM mostrou.
5. **Custo real por planta**: ligar refugo/retrabalho ao apontamento de
   produção para trocar premissa por medição no COPQ semanal.

---

*Projeto de portfólio de Glaube Neimar Carneiro. Dados reais: UCI SECOM
(CC BY 4.0). Linha de usinagem e premissas de custo: simuladas/declaradas,
documentadas no código e neste README.*
