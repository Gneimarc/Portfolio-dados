# Projeto 9 — Hospital: previsão de alta e liberação de leitos (painel da manhã)

**Autor:** Glaube Neimar Carneiro — físico e analista de dados, Curitiba/PR (ex-PUCPR).

**Pergunta de negócio:** às 7h da manhã, quem provavelmente tem alta hoje,
quais leitos liberam, onde a demanda de admissões vai apertar — e o que a
equipe deve fazer **antes das 10h** para o leito liberar cedo, em vez de o
paciente do pronto-socorro esperar até o fim da tarde?

## A dor (com fontes)

O paciente já tem indicação de internação, mas continua no pronto-socorro
(*boarding*) porque o leito da enfermaria só libera no fim do dia: a alta
sai tarde, muitas vezes travada por um exame ou parecer que ninguém
priorizou de manhã porque ninguém sabia que aquele paciente era "alta de
hoje". Não é impressão — é medido no Brasil:

- **Boarding de dias, não de horas.** Em coorte de 28.743 admissões via
  emergência de um hospital terciário brasileiro (2022–2023), o tempo
  mediano entre a decisão de internar e sair da emergência foi de
  **1,8 dia**; o quartil mais longo (mediana 4,92 dias) teve chance
  ajustada de óbito 15% maior (OR 1,15; IC95% 1,05–1,25), com OR 1,06 por
  dia adicional de espera. <https://www.reachrx.ai/hub/papers/10.1097%2Fmej.0000000000001290>
- **É o sistema, não um hospital.** Estudo multicêntrico com dados
  operacionais de **160 hospitais** brasileiros (2019–2025) achou ocupação
  mediana da emergência de 1,03 e **45% do censo** composto por pacientes
  já admitidos aguardando leito; cada +0,10 nessa proporção associou-se a
  mortalidade precoce 14% maior (IRR 1,14). A conclusão dos autores:
  atacar o *exit block* (saída) importa mais que só olhar a porta.
  <https://pubmed.ncbi.nlm.nih.gov/42167132>
- **Alta tardia é falha recorrente de gestão.** Revisão integrativa sobre
  Lean no processo de internação/alta no SUS registra como recorrentes
  "altas tardias, demora na desocupação do leito e taxa de permanência
  elevada", mesmo após a Política Nacional de Atenção Hospitalar (2013)
  recomendar gerenciamento de leitos via Núcleo Interno de Regulação (NIR).
  <https://www.scielo.br/j/reben/a/kVjQsYzfK8tXQPsXHTDmpxt/?lang=pt>
- **Fluxo bem gerido libera capacidade sem construir leito.** No Projeto
  Lean nas Emergências (Ministério da Saúde/PROADI-SUS, Sírio-Libanês), 20
  hospitais do SUS reduziram a superlotação em 55% e o tempo no
  pronto-socorro de 11h para 6h20 em média.
  <https://www.gov.br/saude/pt-br/assuntos/noticias/2019/setembro/hospitais-do-sus-reduzem-em-55-a-superlotacao-nas-emergencias>
  No 5º ciclo (17 hospitais), superlotação −42% e tempo de acesso ao leito
  de internação −34%.
  <https://hospitais.proadi-sus.org.br/noticias/projeto-lean-nas-emergencias-reduz-superlotacao-em-42-em-17-hospitais-publicos-em-seis>
- **Prever permanência é viável, com teto conhecido.** Modelos de
  permanência/alta na literatura ficam tipicamente em AUC 0,66–0,84
  conforme variáveis disponíveis; sem variáveis clínicas do dia, o teto é
  bem mais baixo — exatamente o que este projeto mede (abaixo).
  <https://pmc.ncbi.nlm.nih.gov:443/articles/PMC7125114/>

## A solução

Ferramenta em Python (CLI + app Streamlit + SQL) que, toda manhã:

1. **Estima por paciente internado** `P(alta hoje)`, `P(alta até amanhã)` e
   os **dias restantes esperados** de permanência.
2. **Monta o painel da manhã por especialidade:** ocupados às 7h, ocupação,
   altas esperadas hoje (soma das probabilidades), leitos liberando até
   amanhã, demanda esperada de admissões (média das últimas 8 semanas no
   mesmo dia da semana) e o **saldo esperado** (altas − demanda).
3. **Recomenda ações com regra transparente:** `p ≥ 0,35` + exame/parecer
   pendente → *priorizar até 10h*; `p ≥ 0,35` sem pendência → *preparar
   alta, transporte e avisar higienização*; `0,25 ≤ p < 0,35` → revisar
   pendência/reavaliar na visita. Probabilidade não é ordem de alta: a
   decisão continua clínica; o painel só ordena a fila do trabalho de fluxo.

## Dados — o que é real e o que é simulado (leia antes dos números)

| Parte | Fonte | Natureza |
|---|---|---|
| Validação do método | **Diabetes 130-US Hospitals** (UCI), reaproveitada do Projeto 4: 99.343 internações elegíveis (excluídos óbitos/hospice), 130.106 manhãs-paciente no teste | **Real**, pública, sem dado pessoal |
| Painel, ações e intervenção | Hospital simulado declarado (`dados/gerar_internacoes_simuladas.py`, semente 42): mesmos 220 leitos/6 especialidades do censo do Projeto 4, permanência calibrada por especialidade, 26.706 internações em 2 anos, hora média de alta 16h11 | **Simulado**, reproduzível |

Por que simular o hospital operacional? Nenhum hospital publica censo por
paciente com pendências e hora de alta; sem isso não há painel demonstrável.
A simulação tem verdade conhecida e premissas escritas no código — ela
valida a ferramenta e dimensiona o cenário, **não** prova ganho clínico.
Nenhum número simulado é apresentado como real.

## Como funciona

**Modelo de risco discreto (hazard).** Cada internação vira uma linha por
manhã internado; o alvo é "alta hoje". Uma regressão logística implementada
à mão (IRLS com ridge leve, sem caixa-preta) estima
`P(alta hoje | ainda internado de manhã)`. Repetindo o hazard para os dias
seguintes: `P(alta até amanhã) = 1 − (1−h₀)(1−h₁)` e
`E[dias restantes] = Σ P(ainda internado após h dias)`.

Variáveis (só o que se sabe de manhã — **sem vazamento**): faixa de dias já
internado, idade, comorbidades, gravidade, exame pendente, parecer
pendente, origem emergência, fim de semana, especialidade. Totais da
internação (nº de exames/medicações/diagnósticos da alta) foram
deliberadamente excluídos: só existem depois da alta e inflariam o acerto.

Na base real, as variáveis são apenas as da admissão (idade, urgência/
eletiva, internações e emergências prévias, especialidade) — a base não
tem pendência nem gravidade do dia. Essa diferença é um resultado, não um
defeito escondido (ver abaixo).

## Resultados medidos

### Acerto da previsão

| Métrica (teste) | Base real UCI | Hospital simulado |
|---|---|---|
| Manhãs-paciente avaliadas | 130.106 | 64.784 |
| AUC | **0,609** | **0,718** |
| Brier (menor = melhor) | 0,172 vs. 0,177 da taxa base | 0,149 vs. 0,165 da taxa base |
| No limiar 0,35: precisão / sensibilidade | 40,3% / 7,0% | **44,1% / 31,6%** |
| Erro médio dos dias restantes | 1,98 dia (mediana histórica: 1,97) | 1,98 dia |

Leitura honesta:

- **Só com dados da admissão, prever alta é fraco** (AUC 0,609; o tempo
  restante não bate nem a mediana histórica). Quem vende AUC 0,9 nesse
  problema provavelmente vazou variável do futuro.
- **Com o estado da manhã** (pendências, gravidade, fim de semana), o
  modelo simulado chega a AUC 0,718, dentro da faixa da literatura. Os
  coeficientes contam a história operacional: parecer pendente −0,65,
  exame pendente −0,57, fim de semana −0,42, gravidade −0,38 por nível —
  ou seja, **pendência administrativa segura alta tanto quanto clínica**.
- **No agregado, o painel acerta o dia:** altas esperadas vs. reais por
  dia no ano de teste simulado têm correlação 0,899 e erro médio de 3,6
  altas/dia sobre média de 35,2. Para dimensionar leitos, a soma das
  probabilidades é útil mesmo quando o paciente individual é incerto.
- Calibração por decil acompanha a diagonal nas duas bases
  (`imagens/01_calibracao.png`): "40% de chance" significa ~40% de altas.

### Painel de exemplo (segunda-feira mais ocupada do último trimestre simulado)

27/10/2025, 195 dos 220 leitos ocupados às 7h (88,6%). Altas esperadas:
47,5 (reais no dia: 44); demanda esperada: 41,2.

| Especialidade | Ocupados | Ocupação | Altas esperadas | Demanda | Saldo |
|---|---|---|---|---|---|
| Clínica Médica | 64/70 | 91,4% | 13,9 | 12,4 | +1,6 |
| Cardiologia | 26/30 | 86,7% | 4,7 | 5,1 | −0,5 |
| Cirurgia Geral | 40/45 | 88,9% | 10,8 | 9,1 | +1,6 |
| Ortopedia | 26/30 | 86,7% | 8,2 | 5,5 | +2,7 |
| Pediatria | 16/20 | 80,0% | 5,1 | 4,2 | +0,9 |
| UTI Adulto | 23/25 | 92,0% | 4,8 | 4,9 | −0,1 |

É esse saldo — não a ocupação sozinha — que diz ao NIR onde apertar:
Cardiologia e UTI fecham o dia no vermelho mesmo com altas acontecendo.
Lista paciente a paciente em `dados/painel_manha_exemplo.csv`;
gráficos em `imagens/02_painel_manha.png` e `04_saldo_especialidade.png`.

### Intervenção simulada: o que o painel libera (premissas declaradas)

Cenário sobre o ano de teste simulado. Premissas: o painel sinaliza
`p ≥ 0,35` (25,3 pacientes/dia, dos quais 44,1% têm alta de fato);
pendência resolvida de manhã antecipa a alta em **3h** (sem pendência,
preparo antecipado ganha 1h); higienização pré-agendada cai de ~90 para
45 min. Só contam altas reais sinalizadas (11,1/dia = 31,6% das altas).

| Indicador | Sem painel | Com painel + priorização |
|---|---|---|
| Leitos prontos até 12h | 0,03/dia | **0,43/dia** |
| Leitos prontos até 14h | 0,59/dia | **2,36/dia** |
| Horas-leito antecipadas | — | **19,9 h/dia** |
| Espera evitada no PS (premissa: 80% de aproveitamento) | — | **15,9 h/dia ≈ 26 min por admissão** |

Sensibilidade: com metade da antecipação, 14,1 h-leito/dia e 1,62 leitos
prontos até 14h; com 1,5×, 25,7 h/dia e 3,22 leitos. O custo também é
visível: ~14 pacientes/dia são priorizados e não têm alta naquele dia
(precisão 44%) — o exame deles não é desperdiçado, mas a fila do laboratório
precisa absorver essa priorização. `imagens/03_leito_pronto.png` mostra a
distribuição da hora do leito pronto antes/depois.

## Limitações

- O hospital operacional é **simulado**: os ganhos acima dimensionam um
  cenário com premissas explícitas, não são evidência de impacto real.
  Impacto de verdade exige piloto com medição antes/depois (o SQL já traz
  a auditoria semanal de calibração e os indicadores de fluxo).
- A base real é dos EUA, 1999–2008, só diabetes e sem variáveis do dia:
  valida o método e o teto sem dado operacional; não calibra hospital
  brasileiro.
- Sem variáveis sociais (transporte, acompanhante, vaga de retaguarda/
  home care), que na prática seguram muitas altas.
- O modelo prevê saída planejável; óbito, transferência e alta a pedido
  precisam de tratamento próprio num hospital real.
- Risco de *drift*: mudança de perfil/rotina degrada a calibração —
  re-treinar e auditar por decil (consulta 4 do SQL) faz parte da operação.
- LGPD: a ferramenta usa só id interno e variáveis operacionais; nome/CPF
  nunca entram. Num hospital real, acesso restrito ao NIR e registro de uso.

## Como plugar num hospital real

1. Exportar do prontuário/NIR as colunas do esquema em
   `sql/01_painel_manha.sql` (internações + pendências da manhã).
2. Treinar com 12 meses de manhãs-paciente (`expandir_manhas` +
   `LogisticaIRLS`), validar nos 3 meses seguintes com divisão temporal.
3. Rodar o painel às 7h (CLI agendada ou Streamlit na intranet), gravar
   previsões em `previsoes_alta` e auditar calibração semanalmente.
4. Medir o piloto: % de altas antes das 12h, tempo alta→leito pronto,
   boarding no PS — antes de atribuir qualquer ganho ao painel.

## Como rodar

```bash
cd 09-hospital-previsao-alta-leitos
pip install -r requirements.txt
python3 dados/gerar_internacoes_simuladas.py   # regenera o hospital simulado (semente 42)
python3 src/cli.py painel --data 2025-10-27    # painel da manhã no terminal
python3 src/cli.py avaliar                     # métricas + gráficos + docs/resultados.json
streamlit run app_streamlit.py                 # app interativo
python3 tests/test_previsao_alta.py            # testes (5)
```

A avaliação completa lê a base real de
`../04-hospital-indicadores/dados/diabetes_internacoes.csv` (Projeto 4).
Estrutura: `src/previsao_alta.py` (núcleo), `src/avaliar_e_painel.py`
(pipeline), `src/cli.py`, `app_streamlit.py`, `sql/01_painel_manha.sql`
(painel, demanda, auditoria de calibração, indicadores de fluxo),
`dados/`, `imagens/`, `docs/resultados.json`, `tests/`.
