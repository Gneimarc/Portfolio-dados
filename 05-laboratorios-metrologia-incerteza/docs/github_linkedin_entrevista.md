# Textos prontos — Projeto 5 (GitHub / LinkedIn / entrevista)

## GitHub (descrição do repositório)

Incerteza de medição e calibração (GUM): orçamento completo Tipo A/B com
Welch–Satterthwaite, erro normalizado En, decisão de aceitação com banda
de guarda, estudo R&R, carta de controle de padrão de verificação com
regra de intervalo por deriva e validação por Monte Carlo (GUM
Supplement 1). Dados simulados declarados, código testado, SQL de gestão
de calibrações.

## LinkedIn (post)

Fechei o Projeto 5 do meu portfólio — e é o tema da minha casa:
metrologia. 📏

Calibrei (em dados simulados declarados) um termômetro digital a 50 °C e
montei o orçamento de incerteza completo no espírito do GUM: erro de
+0,17 °C ± 0,11 °C (k≈2, 95%). O achado que eu mais gosto: 75% da
incerteza vinha do banho e da imersão — não do padrão de referência.
Orçamento de incerteza não é burocracia; é o mapa de onde investir.

Também validei o cálculo analítico com Monte Carlo (200 mil propagações,
concordância de ~1%), fiz estudo R&R, carta de controle do padrão com
regra de intervalo por deriva e SQL de gestão de vencimentos.

Físico, pós em Metrologia e Qualidade, e agora com os 5 projetos do
portfólio prontos: BI, bancos, indústria, hospital e laboratórios.
Código e documentação completa no GitHub. #metrologia #qualidade
#dados #calibração

## Entrevista (roteiro de 2 minutos)

1. **Contexto:** "Sou físico, pós em Metrologia e Qualidade, trabalhei
   com consultoria técnica em metrologia. Este projeto é o meu
   diferencial: calibração de termômetro a 50 °C com orçamento GUM
   completo, em dados simulados declarados."
2. **Método:** "Sete fontes, Tipo A de 10 repetições e Tipo B de
   certificado, banho, resolução, deriva e imersão; uc por soma
   quadrática, gl efetivos por Welch–Satterthwaite, k=1,96, U=0,11 °C.
   Validei com Monte Carlo do Supplement 1: semi-largura de 95% de
   0,113 contra 0,115 analítico."
3. **Achado:** "75% da variância era banho e imersão. Se o laboratório
   quer reduzir U, o investimento é no meio, não num padrão melhor.
   TUR de 4,36 contra o MPE de 0,50."
4. **Decisão:** "Aceitação com banda de guarda igual a U, no espírito
   da ILAC-G8, e En para separar problema do instrumento de problema
   do laboratório — um dos casos aprova no MPE mas tem En=1,32."
5. **Gestão:** "Carta do padrão de verificação detectou deriva de
   0,046 °C/ano; com a regra de deriva ≤ 1/3 do MPE, o intervalo de
   12 meses se mantém com evidência, não por costume. E o controle de
   vencimentos está em SQL."
6. **Limite honesto:** "Dados simulados e um ponto só de calibração;
   o próximo passo é multiponto e CMC de escopo."
