# Projeto 4 — Hospital: indicadores assistenciais e operacionais

**Pergunta de negócio:** onde estão os gargalos assistenciais e
operacionais de um hospital? Quem reinterna em 30 dias, quanto tempo o
paciente fica, e o que acontece com espera e cancelamentos quando a
ocupação passa de 85%?

## Dados — o que é real e o que é simulado (leia antes dos números)

| Parte | Fonte | Natureza |
|---|---|---|
| Permanência, reinternação, mortalidade, modelo de risco | **Diabetes 130-US Hospitals**, UCI — 101.766 internações de pacientes com diabetes, 130 hospitais dos EUA, 1999–2008 | **Real**, pública, sem dado pessoal |
| Ocupação, giro, espera, cancelamentos | Script `dados/gerar_operacional_sintetico.py` (semente 42): hospital fictício de 220 leitos, 6 especialidades, 365 dias, gargalo de UTI no inverno plantado | **Simulado**, declarado |

Por que misturar? A base real não traz leitos, datas, espera nem
cancelamentos — e nenhum hospital publica censo diário aberto. Simular o
censo com verdade conhecida é a forma honesta de estudar os indicadores
operacionais. Nenhum número simulado é apresentado como real.

## Indicadores — definição um a um

| Indicador | Fórmula | Resultado |
|---|---|---|
| Tempo médio de permanência | média dos dias por internação | **4,4 dias** (mediana 4) — real |
| Reinternação em 30 dias | reinternações <30d ÷ altas elegíveis* | **11,39%** (99.343 elegíveis) — real |
| Mortalidade hospitalar | óbitos ÷ internações | **1,62%** — real |
| Taxa de ocupação | paciente-dia ÷ (leitos × dias) | UTI **89,4%**, Pediatria 68,0% — sintético |
| Giro de leito | saídas ÷ leitos ÷ mês | Pediatria 6,62, UTI 4,29 — sintético |
| Tempo de espera | média ponderada por entradas | Clínica Médica 96 min — sintético |
| Cancelamentos cirúrgicos | canceladas ÷ agendadas | pico 4,9% em abril — sintético |

\*Elegível = alta de paciente vivo e fora de hospice. Incluir óbitos no
denominador subestima a reinternação — erro clássico, ver glossário.

## Resultados assistenciais (real)

`imagens/01_reinternacao_especialidade_idade.png`

- Por especialidade (n≥1.000): **Nefrologia 16,1%** (n=1.539) no topo;
  Cardiologia 8,0% (n=5.279) e Ortopedia reconstrutiva 7,5% embaixo.
  Leitura correta: isso é **case-mix** (cronicidade/gravidade), não ranking
  de qualidade — comparar sem ajustar é o erro nº 3 do glossário.
- Por idade: sobe de 1,9% (0–10 anos) para ~12% acima dos 70, com pico
  curioso de 14,3% entre 20–30 anos (n=1.649) — hipótese: diabetes tipo 1
  descompensado; mereceria investigação, não conclusão apressada.
- Permanência x reinternação: 9,3% (até 2 dias) → 11,3% (3–4) → 12,5%
  (5–6) → **13,9% (7–9 dias)**. Ficar mais não *causa* reinternação;
  paciente mais grave fica mais e reinterna mais (confusão por gravidade).

## Modelo de risco de reinternação (real, interpretável)

Regressão logística implementada à mão (IRLS, sem caixa-preta), 9 variáveis,
treino 70.000 / teste 29.343. `imagens/02_modelo_roc_calibracao.png`

- **AUC 0,633** — modesto e honesto; literatura dessa base fica nessa faixa.
- No corte de maior F1 (risco ≥11,3%): sensibilidade 50,5%, especificidade
  68,1%, precisão 16,7%. Uso correto: **priorizar busca ativa pós-alta**
  (ligar para os de maior risco), nunca decidir conduta sozinho.
- Maior efeito: **número de internações anteriores** (odds ratio 1,42 por
  desvio-padrão), depois idade (1,11), permanência e nº de diagnósticos
  (1,08). Histórico pesa mais que idade — achado que vale a entrevista.
- Calibração por decil acompanha a diagonal: "20% de risco" significa
  aproximadamente 20% de reinternação observada no decil.

## Resultados operacionais (sintético)

`imagens/03_operacional_ocupacao_giro_espera_cancel.png` e
`imagens/04_ocupacao_x_espera_cancelamento.png`

- **UTI Adulto é o gargalo**: 89,4% de ocupação média, giro mais baixo
  (4,29/mês) e permanência implícita de 6,3 dias. Cardiologia vem atrás
  (84,5%). Pediatria folgada (68,0%, giro 6,62).
- Pico de ocupação do hospital em **julho (81,9%)** — inverno pressiona
  Clínica Médica e UTI, como plantado na simulação; o método detecta.
- Ocupação x espera: correlação 0,34 no geral, mas a relação é **não
  linear** — acima de ~85% a espera e os cancelamentos disparam (teoria
  das filas). Meta de 100% de ocupação é armadilha operacional.

## Método em uma página

1. Elegibilidade explícita antes de qualquer taxa (óbitos fora do denominador).
2. Indicadores por especialidade/mês/idade sempre com n ao lado da %.
3. Logística IRLS com penalização leve, variáveis padronizadas, AUC por
   postos (Mann-Whitney), calibração por decil, matriz de confusão no corte.
4. Censo sintético com sazonalidade e memória (passeio suave), indicadores
   operacionais pelas fórmulas clássicas de gestão hospitalar.
5. SQL de painel em `sql/`; especificação de dashboard em `docs/`
   reaproveitando o modelo estrela do Projeto 1.

## Limitações

- Base real é dos EUA, 1999–2008, só pacientes com diabetes: taxas não
  transferem direto para hospital brasileiro atual; o método transfere.
- Sem ajuste fino de case-mix (comorbidades detalhadas, gravidade).
- Censo sintético valida método e leitura de indicadores; não descreve
  nenhum hospital real.
- Modelo sem variáveis sociais (apoio em casa, acesso a medicamento),
  que a literatura mostra relevantes para reinternação.

## Como reproduzir

```bash
cd 04-hospital-indicadores
python3 dados/baixar_dados.py                 # base real UCI (101.766 linhas)
python3 dados/gerar_operacional_sintetico.py  # censo sintético declarado
python3 src/analise_hospital.py               # gráficos + docs/resultados.json
```

Dependências: pandas, numpy, matplotlib (ver `requirements.txt`).
Estudo guiado em `docs/roteiro_estudo_exercicios.md`; glossário e erros
comuns em `docs/glossario_e_erros.md`; textos prontos em
`docs/github_linkedin_entrevista.md`.
