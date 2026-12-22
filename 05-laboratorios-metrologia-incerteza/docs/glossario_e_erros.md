# Glossário de metrologia e erros comuns — Projeto 5

## Glossário (o que cada termo quer dizer, sem juridiquês)

- **Incerteza de medição:** parâmetro que caracteriza a dispersão dos
  valores que podem ser razoavelmente atribuídos ao mensurando. Não é
  erro, não é tolerância: é a dúvida quantificada do resultado.
- **Tipo A / Tipo B:** forma de *avaliar* a incerteza — A por estatística
  de repetições; B por qualquer outra informação (certificado, manual,
  limites, experiência). Não é "A é melhor que B".
- **Incerteza-padrão u:** incerteza expressa como desvio-padrão.
  Retangular ±a → u = a/√3; certificado U com k → u = U/k.
- **Incerteza combinada uc:** raiz da soma dos quadrados de cᵢ·uᵢ
  (fontes não correlacionadas). **Expandida U = k·uc**, com k do nível
  de abrangência (~95% → k≈2 se gl efetivos forem grandes).
- **Coeficiente de sensibilidade cᵢ:** quanto o resultado muda quando a
  entrada muda 1 unidade (derivada parcial). Modelo aditivo → cᵢ=1;
  modelo multiplicativo/exponencial → cᵢ ≠ 1 e o orçamento muda.
- **Graus de liberdade efetivos:** Welch–Satterthwaite; dizem se k=2 é
  honesto ou se precisa do t de Student maior.
- **Rastreabilidade:** cadeia ininterrupta de calibrações, cada uma com
  incerteza declarada, ligando o resultado ao SI. Sem incerteza em cada
  elo, não há rastreabilidade — há só papel.
- **CMC:** capacidade de medição e calibração — a menor incerteza que o
  laboratório declara no escopo acreditado (ISO/IEC 17025). U de uma
  calibração específica pode ser maior que a CMC; nunca menor.
- **MPE:** erro máximo admissível do instrumento (especificação). Quem
  compara erro com MPE é a regra de decisão, não o certificado sozinho.
- **Banda de guarda (guard band):** margem subtraída da tolerância na
  aceitação (aqui, U) para controlar o risco de aceitar item ruim.
- **En (erro normalizado):** |E_lab − E_ref|/√(U_lab²+U_ref²) em
  comparações interlaboratoriais; |En| ≤ 1 satisfatório. Avalia o
  laboratório, não o instrumento.
- **TUR:** razão tolerância/incerteza (MPE/U aqui); ≥4 é a regra prática
  clássica para a incerteza não dominar a decisão.
- **Repetibilidade x reprodutibilidade:** mesma pessoa/condições x
  pessoas/condições diferentes. GRR = as duas juntas.
- **Deriva:** variação lenta e sistemática do padrão/instrumento no
  tempo; é o que o intervalo de calibração precisa conter.

## Erros comuns (os que este projeto evita de propósito)

1. **Somar incertezas linearmente** em vez de quadraticamente — infla U e
   reprova instrumento bom.
2. **Usar k=2 sempre**, sem olhar graus de liberdade: com Tipo A
   dominante e n=4, o k de 95% passa de 3.
3. **Confundir resolução com incerteza** ("o mostrador marca 0,01, então
   a incerteza é 0,01"): resolução é só uma fonte, aqui 0,2% do total.
4. **Esquecer o banho/meio** e orçamentar só padrão + repetibilidade:
   neste projeto, 75% da variância estava fora do certificado.
5. **Decidir aceitação sem regra declarada**: erro dentro do MPE com U
   grande pode ser risco compartilhado, não aprovação limpa (T-103/T-105).
6. **Ler En como nota do instrumento**: En > 1 com instrumento aprovado
   (T-104) aponta para o laboratório.
7. **Julgar R&R só pelo % da variação total** quando as peças são
   parecidas: em calibração, % da tolerância é o critério (ndc=2 aqui
   não condena o sistema).
8. **Intervalo de calibração por costume** ("sempre foi 12 meses") sem
   carta do padrão de verificação e regra de deriva.
9. **Apresentar número simulado como real** — aqui, tudo é declarado.
