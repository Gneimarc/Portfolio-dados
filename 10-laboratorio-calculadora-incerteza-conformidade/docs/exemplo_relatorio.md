# Declaração de conformidade — incerteza e regra de decisão

- **Instrumento/ponto:** Paquímetro digital 0–150 mm, ponto de 100 mm
- **Data:** 2026-12-22 · **Responsável:** Glaube Neimar Carneiro
- **Erro medido:** 0,0390 mm ± 0,0178 mm (k=1,96, ~95% de abrangência; uc=0,0091 mm, gl efetivos=1332)
- **Especificação (MPE):** ±0,050 mm · **TUR = MPE/U = 2,80**
- **Regra de decisão aplicada:** Não-binária com banda de guarda w=U (ILAC-G8 §4.2.3)
- **Veredito:** **APROVADO CONDICIONAL** (limite de aceitação com guarda: ±0,0322 mm)
- **Risco específico do consumidor** (P[erro verdadeiro fora do MPE], modelo normal): **11,3%**

## Orçamento de incerteza (GUM, JCGM 100)

| Fonte | Tipo | Distribuição | u | c | gl | Contribuição | Origem |
|---|---|---|---|---|---|---|---|
| Paralelismo das faces / alinhamento | B | retangular | 0,00462 | 1 | ∞ | 25,8% | limites ±0.008 |
| Força de medição do operador | B | retangular | 0,00404 | 1 | ∞ | 19,8% | limites ±0.007 |
| Bloco-padrão (certificado) | B | normal | 0,00400 | 1 | 50 | 19,4% | certificado U=0.008 (k=2) |
| Temperatura (dilatação diferencial) | B | retangular | 0,00346 | 1 | ∞ | 14,5% | ±0,006 mm estimados p/ ΔT do laboratório |
| Resolução do mostrador | B | retangular | 0,00289 | 1 | ∞ | 10,1% | resolução 0.01; a=d/2 |
| Deriva do bloco desde a calibração | B | retangular | 0,00289 | 1 | ∞ | 10,1% | limites ±0.005 |
| Repetibilidade (Tipo A) | A | normal | 0,00058 | 1 | 9 | 0,4% | n=10 leituras; s=0.00182574 |

Validação Monte Carlo (JCGM 101, 200000 simulações, semente 42): desvio-padrão 0,00909 mm vs. uc analítico 0,00909 mm; intervalo de 95% [0,0213; 0,0567] mm.

## Comparação das regras (ILAC-G8:09/2019 §4.2)

- Aceitação simples (w=0): **APROVADO** — risco compartilhado, até 50% no limite.
- Binária com banda de guarda (w=U): **REPROVADO** — risco do consumidor ≤ ~2,5% no limite de aceitação.
- Não-binária (w=U): **APROVADO CONDICIONAL** — zona condicional explícita entre MPE−U e MPE+U.

Hipóteses: modelo aditivo, fontes não correlacionadas, risco específico sob normalidade do erro verdadeiro. A regra deve ser acordada com o cliente antes da medição (ISO/IEC 17025 §7.1.3).

## Alertas

- TUR = 2,80 < 4: a incerteza consome mais de 1/4 da tolerância; aceitação simples sem banda de guarda é arriscada (prática clássica TUR ≥ 4:1).
- As regras divergem neste ponto: a escolha da regra muda o veredito — ela precisa estar documentada e acordada com o cliente antes da medição (ISO/IEC 17025 §7.1.3/§7.8.6).
