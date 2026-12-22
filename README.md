# Portfólio de Dados — Glaube Neimar Carneiro

Físico e analista de dados em Curitiba/PR. Experiência como Analista de Dados
Júnior na PUCPR (2023–2025), consultoria técnica em metrologia na SIVS (2025)
e docência em Estatística, Matemática Aplicada, Física Aplicada e Gestão da
Qualidade desde 2021. Ferramentas: SQL/PostgreSQL, Python, Excel, Metabase,
Streamlit — e Power BI em desenvolvimento, que é o foco do Projeto 1.

Cada projeto aqui é **reproduzível**: dados com fonte declarada, código que
roda, decisões documentadas e números conferíveis. A ideia é que qualquer
recrutador consiga refazer cada passo.

## Projetos de análise (5 áreas)

| # | Projeto | Área | Pergunta central | Ferramentas | Status |
|---|---------|------|------------------|-------------|--------|
| 1 | Dashboard de e-commerce Olist | BI / varejo digital | Como vender mais e entregar melhor? | SQL, modelo estrela, Power BI, DAX | ✅ Base pronta (esta pasta) |
| 2 | Risco de crédito (German Credit/UCI) | Financeira / bancos | Quem tende a inadimplir, e quanto custa errar? | Python, logística, custo 5:1, SQL | ✅ Pronto (`02-financeira-bancos-credito-fraude/`) |
| 3 | Controle estatístico de processo (CEP) | Indústria / qualidade | O processo está sob controle? Qual a capacidade (Cp/Cpk)? | Python, cartas de controle, estatística | ✅ Pronto (`03-industria-qualidade-cep/`) |
| 4 | Indicadores hospitalares (UCI Diabetes + censo sintético) | Hospital / saúde | Onde estão os gargalos assistenciais e operacionais? | Python, logística, SQL, BI | ✅ Pronto (`04-hospital-indicadores/`) |
| 5 | Incerteza de medição e calibração | Laboratórios / metrologia | Qual a incerteza do resultado e o instrumento está apto? | Python, GUM, Monte Carlo, R&R, SQL | ✅ Pronto (`05-laboratorios-metrologia-incerteza/`) |

## Soluções para dores reais (5 áreas)

Além das análises, cada área ganhou uma **ferramenta funcional** que ataca uma
dor concreta de quem trabalha nela — com a dor documentada a partir de fontes
reais, ação recomendada e resultado medido:

| # | Solução | Dor que resolve | Resultado principal |
|---|---------|-----------------|---------------------|
| 6 | [Ruptura e estoque morto](06-ecommerce-ruptura-estoque-morto/) | Lojista descobre a ruptura quando o produto acabou e o estoque morto quando o dinheiro ficou preso | 37 SKUs em risco de ruptura e R$ 5.195,97 de capital morto identificados, com ações priorizadas em R$ |
| 7 | [Triagem de alertas de fraude](07-bancos-triagem-alertas-fraude/) | 90–95% dos alertas antifraude são falsos positivos e consomem o analista | Capturar 80% do valor fraudado revisando 27 alertas, contra 1.552 na fila cronológica |
| 8 | [Alerta precoce de não conformidade](08-industria-alerta-nao-conformidade/) | O defeito só aparece na inspeção final, virando retrabalho e refugo | Recall de 100% dos lotes não conformes com antecedência mediana de 3 lotes; custo evitado estimado de 51,2% |
| 9 | [Previsão de alta e leitos](09-hospital-previsao-alta-leitos/) | Paciente esperando leito no PS enquanto a alta da enfermaria sai tarde | Painel da manhã com altas prováveis por especialidade; 19,9 horas-leito antecipadas/dia em simulação |
| 10 | [Calculadora de incerteza e conformidade](10-laboratorio-calculadora-incerteza-conformidade/) | Incerteza calculada em planilha manual e decisão de conformidade sem regra documentada | Orçamento GUM + Monte Carlo + decisão ILAC-G8 com risco do consumidor, relatório pronto para o certificado |

Cada solução é demonstrável (CLI + app Streamlit + SQL), tem testes
automatizados e declara o que é dado real e o que é simulado.

## Organização das pastas

```
portfolio/
├── README.md                  <- este arquivo (plano geral)
├── 01-dashboard-olist-powerbi/
├── 02-financeira-bancos-credito-fraude/
├── 03-industria-qualidade-cep/
├── 04-hospital-indicadores/
├── 05-laboratorios-metrologia-incerteza/
├── 06-ecommerce-ruptura-estoque-morto/          <- soluções: ferramenta + testes
├── 07-bancos-triagem-alertas-fraude/
├── 08-industria-alerta-nao-conformidade/
├── 09-hospital-previsao-alta-leitos/
└── 10-laboratorio-calculadora-incerteza-conformidade/
    ├── README.md              <- documentação minuciosa do projeto
    ├── dados/                 <- scripts de download/modelagem + CSVs
    ├── sql/                   <- DDL do modelo estrela + consultas
    ├── dax/medidas.md         <- medidas DAX explicadas uma a uma
    ├── imagens/               <- gráficos do mockup
    ├── mockup_dashboard.html  <- prévia visual do painel
    └── docs/                  <- roteiro Power BI, perguntas, glossário etc.
```


## Como apresentar o portfólio completo

Os 10 projetos estão prontos. A apresentação muda conforme a vaga: abra
pela **solução** da área (dor → ferramenta → resultado) e use a análise
correspondente como prova de profundidade técnica:

| Vaga | Projeto de abertura | Frase de abertura |
|---|---|---|
| BI / e-commerce | 6 — Ruptura/estoque morto (+1) | "Construí uma ferramenta que aponta ruptura e estoque morto com ação e impacto em reais." |
| Banco / financeira | 7 — Triagem de alertas (+2) | "Priorizei a fila antifraude por perda esperada: 80% do valor fraudado em 27 alertas." |
| Indústria / qualidade | 8 — Alerta precoce (+3) | "Alerta de não conformidade 3 lotes antes da inspeção final, com custo evitado estimado." |
| Hospital / saúde | 9 — Previsão de alta (+4) | "Painel da manhã que prevê altas e libera leito antes da demanda do PS." |
| Laboratório / metrologia | 10 — Calculadora de incerteza (+5) | "Orçamento GUM, Monte Carlo e decisão ILAC-G8 num clique, com risco do consumidor." |

**Apresentação de 3 minutos (qualquer vaga):** (1) quem você é — físico,
analista de dados, metrologia e docência; (2) o projeto da área, com
pergunta, método e número principal; (3) o que você faria diferente com
dado real da empresa; (4) os outros projetos em uma frase cada, como
evidência de que você aprende domínio rápido; (5) feche com a
organização: tudo reproduzível, documentado e testado no GitHub.

**Regras de honestidade que valem para os dez:** declarar o que é
dado real e o que é simulado, nunca apresentar número simulado como
real, e dizer a limitação principal antes que perguntem. É isso que
separa portfólio de vitrine.
