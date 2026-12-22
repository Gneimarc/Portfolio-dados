# Roteiro de estudo e exercícios — Projeto 5

## Ordem de estudo (1 semana, ~1 h/dia)

1. **Dia 1 — Orçamento:** leia a tabela do README e refaça uc na mão
   (planilha) a partir das 7 fontes. Confira 0,0585 °C.
2. **Dia 2 — Tipo A/B e k:** mude n de 10 para 4 leituras no código e veja
   gl efetivos e k. Depois zere a uniformidade do banho: quanto U cai?
3. **Dia 3 — Decisão:** recalcule En e as decisões dos 6 instrumentos;
   explique em voz alta por que T-104 e T-105 são casos diferentes.
4. **Dia 4 — R&R:** troque as peças por termômetros bem diferentes
   (σ peça = 0,40) no gerador e observe % total e ndc mudarem sem o
   sistema de medição mudar.
5. **Dia 5 — Carta e deriva:** dobre a deriva plantada para 0,008 °C/mês;
   a regra de 1/3 do MPE encurta o intervalo? Para quanto?
6. **Dia 6 — Monte Carlo:** rode com 5 mil e 200 mil simulações; compare
   a estabilidade da semi-largura de 95%.
7. **Dia 7 — SQL:** monte as tabelas no PostgreSQL, insira os 6
   instrumentos e rode as 6 consultas.

## Exercícios (respostas no fim, tente antes)

1. Se a uniformidade do banho caísse de ±0,06 para ±0,02 °C, qual seria
   o novo U aproximado? Vale o investimento?
2. Um certificado informa U = 0,10 °C com k = 2,33. Qual é u?
3. Erro = +0,42 °C, U = 0,10 °C, MPE = 0,50 °C. Decisão com banda de
   guarda = U? E na aceitação simples?
4. Por que gl efetivos aqui são ~2.149 se a repetibilidade tem só 9 gl?
5. En = 0,9 com U_lab muito grande é "bom"? O que En premia indevidamente?

### Respostas comentadas

1. Nova variância: uc² cai de 0,00342 para ≈0,00222 → uc ≈ 0,047,
   U ≈ 0,092 °C (−20%). É a maior alavanca do orçamento — sim, vale
   antes de trocar o padrão.
2. u = 0,10/2,33 ≈ 0,043 °C. Divida sempre pelo k **declarado**.
3. |erro|+U = 0,52 > 0,50 e |erro|−U = 0,32 < 0,50 → **condicional**.
   Na aceitação simples, aprovaria — assumindo ~risco de consumidor
   sem declarar.
4. Welch–Satterthwaite pondera por (c·u)⁴/gl: a fonte Tipo A contribui
   só 4,1% da variância, então seus 9 gl quase não pesam.
5. Não necessariamente: U_lab inflado derruba o En (denominador maior).
   Por isso comparações sérias também olham se U declarado é compatível
   com a CMC — En bom com U gigante é maquiagem.

## Próximos passos naturais do projeto

- Orçamento em vários pontos (0, 50, 100 °C) e curva erro x temperatura.
- CMC declarada x U obtida: montar o escopo fictício do laboratório.
- App Streamlit: calculadora de orçamento de incerteza (entrada das
  fontes, tabela de contribuições, U e decisão) — ótimo para demonstrar.
- Comparar regra de decisão ILAC-G8 (risco específico x global).
