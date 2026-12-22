# Projeto 5 — Laboratórios/metrologia: incerteza de medição e calibração

**Pergunta central:** qual é a incerteza do resultado de uma calibração —
e, com ela, o instrumento está apto para uso? Este é o projeto do
diferencial do Glaube: físico, pós em Metrologia e Qualidade, consultoria
técnica em metrologia na SIVS (2025). É o tema em que ele pode falar com
autoridade numa entrevista de laboratório, indústria ou qualidade.

## Dados — simulados, declarados (leia antes dos números)

Não há base pública adequada de calibrações com orçamento de incerteza
completo (certificados reais são documentos de clientes). Os dados são
**simulados com verdade conhecida** por `dados/gerar_dados_simulados.py`
(semente 42): termômetro digital fictício **T-042**, resolução 0,01 °C,
erro máximo admissível (MPE) de **±0,50 °C**, calibrado a **50 °C** contra
termômetro de referência (PRT) em banho termostático. Erro plantado:
+0,18 °C, dispersão s ≈ 0,04 °C. Nenhum número simulado é apresentado
como medição real — o **método** é o real: GUM (JCGM 100), Monte Carlo
(JCGM 101), R&R (AIAG MSA), carta de controle e En de comparações
interlaboratoriais (ISO/IEC 17043 / ISO 13528, no espírito).

## Resultado principal

> **Erro do T-042 a 50 °C = +0,17 °C ± 0,11 °C (k = 1,96, ~95% de abrangência)**
> incerteza combinada uc = 0,0585 °C · gl efetivos ≈ 2.149 · TUR = MPE/U = 4,36

Leitura: o termômetro lê, em média, 0,17 °C acima da referência, e o
intervalo de ~95% para o erro verdadeiro vai de +0,05 a +0,28 °C. Como
|erro| + U = 0,28 °C ≤ MPE de 0,50 °C, ele é **aprovado com banda de
guarda** — e o TUR de 4,36 diz que a incerteza da calibração consome
menos de um quarto da tolerância (regra prática clássica: TUR ≥ 4).

## 1) Orçamento de incerteza (GUM) — fonte a fonte

Modelo aditivo: `E = indicação − referência + correções`, logo todos os
coeficientes de sensibilidade **cᵢ = 1** e, supondo fontes não
correlacionadas, `uc = √(Σ (cᵢ·uᵢ)²)`. `imagens/01_orcamento_contribuicoes.png`

| Fonte | Tipo | Entrada | Divisor | u (°C) | gl | Contribuição p/ uc² |
|---|---|---|---|---|---|---|
| Uniformidade do banho (±0,06 °C) | B retangular | 0,06 | √3 | 0,0346 | ∞ | **35,1%** |
| Imersão/condução na haste (±0,05) | B retangular | 0,05 | √3 | 0,0289 | ∞ | **24,4%** |
| Estabilidade do banho (±0,04) | B retangular | 0,04 | √3 | 0,0231 | ∞ | 15,6% |
| Padrão de referência (certificado U=0,04, k=2) | B normal | 0,04 | 2 | 0,0200 | 50 | 11,7% |
| Deriva do padrão desde a calibração (±0,03) | B retangular | 0,03 | √3 | 0,0173 | ∞ | 8,8% |
| Repetibilidade (10 leituras, s=0,0377) | **A** | s | √10 | 0,0119 | 9 | 4,1% |
| Resolução 0,01 °C (±0,005) | B retangular | 0,005 | √3 | 0,0029 | ∞ | 0,2% |

Lições que o orçamento ensina (e que valem na entrevista):

- **Quem manda é o banho, não o padrão.** Uniformidade + estabilidade +
  imersão somam 75% da variância. Comprar um PRT melhor quase não muda U;
  melhorar o banho e a imersão, sim. Orçamento serve para decidir onde
  investir — não é burocracia.
- **Tipo A pequeno não é erro:** repetir 10 vezes divide s por √10. A
  repetibilidade pesa só 4,1%; repetir 40 vezes ganharia quase nada.
- **Resolução raramente importa** quando é 50× menor que o MPE (0,2%).
- **Graus de liberdade efetivos (Welch–Satterthwaite):** gl_ef ≈ 2.149,
  porque quase toda a variância vem de fontes Tipo B com gl = ∞. Por isso
  k = t₉₇,₅%(gl_ef) = 1,96 ≈ 2 — o famoso "k=2 ≈ 95%" só vale quando
  gl_ef é grande. Com Tipo A dominante e n pequeno, k pode passar de 2,3.
- Hipóteses declaradas: fontes não correlacionadas; limites Tipo B como
  semi-amplitudes retangulares; certificado do padrão com k=2 e gl=50.

## 2) Aceitação e erro normalizado En

Regra de decisão com **banda de guarda = U** (espírito da ILAC-G8):
aprova se |erro| + U ≤ MPE; reprova se |erro| − U > MPE; no meio,
**condicional** (risco compartilhado — decisão documentada com o cliente).
`imagens/02_aceitacao_mpe.png`

| Instrumento | Erro (°C) | U (°C) | En | Decisão |
|---|---|---|---|---|
| T-042 | +0,18 | 0,12 | 0,23 | APROVADO |
| T-101 | −0,07 | 0,10 | 0,18 | APROVADO |
| T-102 | +0,31 | 0,14 | 0,13 | APROVADO |
| T-103 | −0,44 | 0,16 | 0,23 | **CONDICIONAL** |
| T-104 | +0,12 | 0,11 | **1,32** | APROVADO, mas En insatisfatório |
| T-105 | +0,58 | 0,15 | 0,19 | **CONDICIONAL** |

- **En = |E_lab − E_ref| / √(U_lab² + U_ref²)** compara o laboratório com
  o valor de referência de uma comparação interlaboratorial: |En| ≤ 1 é
  satisfatório. O **T-104** é o caso didático: instrumento aprovado, mas
  En = 1,32 — o problema pode ser do **laboratório** (viés, procedimento),
  não do instrumento. En avalia o laboratório; MPE avalia o instrumento.
- O **T-105** mostra por que a regra importa: erro de +0,58 °C acima do
  MPE reprovaria na aceitação simples, mas com banda de guarda ele cai na
  zona condicional (|erro| − U = 0,43 < 0,50): não dá para afirmar, a 95%,
  que o erro verdadeiro passa do MPE. Ajustar/recalibrar é a conduta sã.

## 3) Repetibilidade e reprodutibilidade (R&R)

Estudo cruzado: 3 operadores × 5 termômetros × 3 réplicas, erro a 50 °C,
componentes de variância por ANOVA. `imagens/03_rr_componentes.png`

- σ repetibilidade = 0,025 °C · σ operador = 0,018 °C · interação ≈ 0
- **σ GRR = 0,031 °C → %GRR = 18,7% da tolerância** (6σ sobre a faixa de
  1,00 °C): faixa "aceitável conforme custo/criticidade" do AIAG (10–30%).
- %GRR sobre a variação total = 46,4% e **ndc = 2** parecem ruins, mas aqui
  enganam: as 5 "peças" são termômetros parecidos entre si (σ peça =
  0,059 °C), então quase não há variação entre peças para discriminar.
  Em calibração, o critério certo é **% da tolerância**, não % do processo
  — escolher o denominador errado é o erro clássico de R&R (ver glossário).

## 4) Carta de controle e deriva do padrão

Padrão de verificação medido mensalmente por 24 meses; limites da linha
de base (12 primeiros meses): centro 50,020 °C, LIC 49,942, LSC 50,098 °C.
`imagens/04_carta_controle_deriva.png`

- **Deriva estimada: +0,0039 °C/mês (+0,046 °C/ano)**, p ≈ 7×10⁻⁷ —
  estatisticamente inegável e perto do plantado (0,004 °C/mês).
- Mês 19 fora do LSC: a carta avisa antes de o padrão "quebrar" qualquer
  calibração — é para isso que serve padrão de verificação.
- **Regra de intervalo declarada:** a deriva projetada no intervalo não
  deve passar de 1/3 do MPE (0,167 °C). A 0,0039 °C/mês, isso leva
  ≈ 43 meses — o intervalo de **12 meses se mantém**, com a carta como
  vigilância. Se a deriva dobrasse, a regra encurtaria para 6 meses sem
  discussão subjetiva. Intervalo de calibração se decide com dado, não
  com costume.

## 5) Monte Carlo (GUM Supplement 1) x analítico

200 mil propagações das distribuições de entrada (normais e retangulares
do orçamento). `imagens/05_monte_carlo.png`

- Desvio-padrão MC = **0,0584 °C** x uc analítico = 0,0585 °C.
- Intervalo de 95% MC: [+0,054; +0,281] °C, semi-largura **0,113 °C** x
  U analítico = 0,115 °C. Concordância de ~1%: o modelo é linear e as
  retangulares se somam até quase-normal (teorema central do limite) —
  o método analítico está validado para este caso. Monte Carlo vira
  indispensável quando o modelo é não linear ou a saída é assimétrica.

## 6) SQL de gestão de calibrações

`sql/01_gestao_calibracoes.sql` (PostgreSQL): schema de instrumentos,
calibrações e padrão de verificação; vencimentos em 60 dias; decisão de
aceitação com banda de guarda e TUR; En ordenado para ação; histórico com
variação do erro entre calibrações (`LAG`); deriva do padrão com
`regr_slope`. A lógica das consultas de decisão e En é testada em
`tests/test_metrologia.py` (SQLite, mesma aritmética).

## Como reproduzir

```bash
pip install numpy pandas matplotlib scipy
python3 dados/gerar_dados_simulados.py   # gera os CSVs (semente 42)
python3 src/analise_metrologia.py        # orçamento, En, R&R, carta, MC, gráficos
python3 tests/test_metrologia.py         # 6 testes
```

Saídas: `imagens/01–05_*.png`, `docs/resultados.json` (todos os números).

## Limitações (diga antes que perguntem)

- Dados simulados: valores de estudo, não de um laboratório real; as
  semi-amplitudes Tipo B são premissas plausíveis, não medições de banho.
- Um único ponto de calibração (50 °C): laboratório real calibra vários
  pontos e o orçamento muda por ponto (uniformidade piora nos extremos).
- Fontes supostas não correlacionadas; na prática, uniformidade e
  imersão podem covariar.
- R&R com 5 peças parecidas: bom para % da tolerância, fraco para ndc.
- Sem análise de CMC (capacidade de medição e calibração) declarada em
  escopo acreditado — o próximo passo natural (ver roteiro de estudo).

## Estrutura

```
05-laboratorios-metrologia-incerteza/
├── README.md                  <- este arquivo
├── dados/                     <- gerador (semente 42) + 4 CSVs simulados
├── src/analise_metrologia.py  <- GUM, En, R&R, carta, Monte Carlo, gráficos
├── sql/01_gestao_calibracoes.sql
├── imagens/                   <- 5 gráficos gerados por código
├── docs/                      <- resultados.json, glossário, roteiro, textos
└── tests/test_metrologia.py   <- 6 testes
```
