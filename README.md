# Portfólio de Dados — Glaube Neimar Carneiro

Físico e analista de dados em Curitiba/PR. Experiência como Analista de Dados
Júnior na PUCPR (2023–2025), consultoria técnica em metrologia na SIVS (2025)
e docência em Estatística, Matemática Aplicada, Física Aplicada e Gestão da
Qualidade desde 2021. Ferramentas: SQL/PostgreSQL, Python, Excel, Metabase,
Streamlit — e Power BI em desenvolvimento, que é o foco do Projeto 1.

Cada projeto aqui é **reproduzível**: dados com fonte declarada, código que
roda, decisões documentadas e números conferíveis. A ideia é que qualquer
recrutador — e o próprio Glaube, estudando — consiga refazer cada passo.

## Plano dos 5 projetos (áreas diferentes)

| # | Projeto | Área | Pergunta central | Ferramentas | Status |
|---|---------|------|------------------|-------------|--------|
| 1 | Dashboard de e-commerce Olist | BI / varejo digital | Como vender mais e entregar melhor? | SQL, modelo estrela, Power BI, DAX | ✅ Base pronta (esta pasta) |
| 2 | Risco de crédito (German Credit/UCI) | Financeira / bancos | Quem tende a inadimplir, e quanto custa errar? | Python, logística, custo 5:1, SQL | ✅ Pronto (`02-financeira-bancos-credito-fraude/`) |
| 3 | Controle estatístico de processo (CEP) | Indústria / qualidade | O processo está sob controle? Qual a capacidade (Cp/Cpk)? | Python, cartas de controle, estatística | ✅ Pronto (`03-industria-qualidade-cep/`) |
| 4 | Indicadores hospitalares (UCI Diabetes + censo sintético) | Hospital / saúde | Onde estão os gargalos assistenciais e operacionais? | Python, logística, SQL, BI | ✅ Pronto (`04-hospital-indicadores/`) |
| 5 | Incerteza de medição e calibração | Laboratórios / metrologia | Qual a incerteza do resultado e o instrumento está apto? | Python, GUM, Monte Carlo, R&R, SQL | ✅ Pronto (`05-laboratorios-metrologia-incerteza/`) |

A ordem não é aleatória: o Projeto 1 fecha a lacuna mais pedida nas vagas
(Power BI/BI); os Projetos 3 e 5 usam a experiência real de metrologia e
qualidade; os Projetos 2 e 4 abrem as portas de bancos e hospitais, dois
grandes empregadores de analistas de dados.

## Como estudar cada projeto

1. Leia o `README.md` do projeto inteiro antes de abrir qualquer ferramenta.
2. Rode o código na ordem indicada e confira se os números batem.
3. Refaça no Power BI (Projeto 1) seguindo o roteiro clique a clique.
4. Tente responder as perguntas de negócio **antes** de ler as respostas.
5. Anote dúvidas no glossário do projeto — ele cresce com o estudo.

## Organização das pastas

```
portfolio/
├── README.md                  <- este arquivo (plano geral)
├── 01-dashboard-olist-powerbi/
├── 02-financeira-bancos-credito-fraude/
├── 03-industria-qualidade-cep/
├── 04-hospital-indicadores/
└── 05-laboratorios-metrologia-incerteza/  <- mesmo padrão: README, dados/, src/, sql/, imagens/, docs/
    ├── README.md              <- documentação minuciosa do projeto
    ├── dados/                 <- scripts de download/modelagem + CSVs
    ├── sql/                   <- DDL do modelo estrela + consultas
    ├── dax/medidas.md         <- medidas DAX explicadas uma a uma
    ├── imagens/               <- gráficos do mockup
    ├── mockup_dashboard.html  <- prévia visual do painel
    └── docs/                  <- roteiro Power BI, perguntas, glossário etc.
```


## Como apresentar o portfólio completo

Os 5 projetos estão prontos. A apresentação muda conforme a vaga — não
mostre os cinco de uma vez; abra pelo projeto da área e use os outros
como prova de repertório:

| Vaga | Projeto de abertura | Frase de abertura |
|---|---|---|
| BI / analista de dados | 1 — Olist/Power BI | "Modelei um e-commerce em estrela, com DAX documentado e SQL testado." |
| Banco / financeira | 2 — Crédito/fraude | "Modelei inadimplência com custo de erro 5:1, não só AUC." |
| Indústria / qualidade | 3 — CEP | "Cartas de controle e Cp/Cpk com processo fora de controle plantado e detectado." |
| Hospital / saúde | 4 — Indicadores | "Reinternação em 30 dias com denominador correto e gargalo de UTI quantificado." |
| Laboratório / metrologia | 5 — Incerteza/calibração | "Orçamento GUM completo validado por Monte Carlo; 75% da incerteza estava no banho." |

**Roteiro de 3 minutos (qualquer vaga):** (1) quem você é — físico,
analista de dados, metrologia e docência; (2) o projeto da área, com
pergunta, método e número principal; (3) o que você faria diferente com
dado real da empresa; (4) os outros projetos em uma frase cada, como
evidência de que você aprende domínio rápido; (5) feche com a
organização: tudo reproduzível, documentado e testado no GitHub.

**Regras de honestidade que valem para os cinco:** declarar o que é
dado real e o que é simulado, nunca apresentar número simulado como
real, e dizer a limitação principal antes que perguntem. É isso que
separa portfólio de vitrine.
