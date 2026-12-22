# Ishikawa (hipóteses) e roteiro de estudo com exercícios

## Diagrama de Ishikawa — defeitos em chapas de aço (Pareto real UCI)
Efeito: protuberâncias e arranhões (40,8% somados) e "outros" (34,7%).

- **Máquina:** rolos guia gastos/desalinhados; pressão de laminação; vibração.
- **Método:** velocidade da esteira; sequência de passes; manuseio entre etapas.
- **Material:** dureza/composição do lote (A300 x A400 na base); espessura.
- **Mão de obra:** troca de turno sem registro; treinamento em inspeção visual.
- **Medição:** classificação visual subjetiva — "outros" grande sugere critério
  de classificação fraco; falta de padrão fotográfico de defeitos.
- **Meio ambiente:** poeira/partículas (sujeira, manchas); umidade e oxidação.

Próximo passo real numa fábrica: estratificar o Pareto por turno, linha,
espessura e tipo de aço antes de qualquer ação — a base UCI permite testar
espessura e tipo de aço (exercício 4).

## Roteiro de estudo (ordem sugerida)
1. Leia o README e refaça os três scripts; confira `docs/resultados.json`.
2. Estude cartas X-barra/R e constantes A2/D3/D4/d2 (Montgomery, cap. 5).
3. Regras de Nelson: por que a regra 5 disparou antes da regra 2?
4. Cp x Cpk x Ppk e a relação com ppm e nível sigma.
5. MSA/Gage R&R (manual AIAG): %GRR, %tolerância, ndc.
6. Rode o SQL adaptando para uma tabela sua no PostgreSQL.

## Exercícios
1. Mude a semente do gerador e veja se as regras ainda detectam o degrau.
2. Plante uma **deriva** (média sobe 0,001/subgrupo) em vez de degrau: qual
   regra dispara primeiro? (Esperado: tendência/sequência.)
3. Recalcule os limites usando os 40 subgrupos: quantos pontos da regra 1
   sobram? Explique o mascaramento.
4. No Pareto real, estratifique defeitos por `TypeOfSteel_A300/A400` e por
   faixa de `Steel_Plate_Thickness`: o ranking muda?
5. No Gage R&R, reduza σ de repetição plantado para 0,004 e recalcule
   %GRR/ndc: o sistema fica aceitável? E se treinar operadores (σ operador
   menor) em vez de trocar o instrumento?
6. Com Cpk=1,47, qual o nível sigma e o ppm? Confira com a tabela do README.
