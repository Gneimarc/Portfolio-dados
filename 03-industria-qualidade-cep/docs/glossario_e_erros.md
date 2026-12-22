# Glossário e erros comuns — CEP e qualidade

## Glossário
- **CEP (controle estatístico de processo):** usar cartas de controle para
  separar variação de causa comum (do processo) de causa especial (algo mudou).
- **Subgrupo racional:** amostra pequena coletada em condições homogêneas
  (mesma hora, máquina, operador), para a variação dentro dele estimar o
  ruído de curto prazo.
- **Limites de controle:** média ± 3σ da estatística plotada. Vêm do
  processo. **Não são** limites de especificação, que vêm do cliente/projeto.
- **Fase I / Fase II:** Fase I estima limites com dados históricos estáveis;
  Fase II monitora produção nova contra esses limites fixos.
- **Cp:** (LSE−LIE)/6σ — potencial se o processo estivesse centrado.
- **Cpk:** min[(LSE−μ)/3σ, (μ−LIE)/3σ] — capacidade real, com a centragem atual.
  Critérios usuais: ≥1,33 aceitável, ≥1,67 bom, ≥2,0 excelente (classe mundial).
- **ppm:** peças defeituosas esperadas por milhão, pela cauda da normal.
- **Nível sigma:** quantos σ cabem entre a média e a especificação mais
  próxima (= 3×Cpk). "6 sigma" ≈ 3,4 ppm com deslocamento de 1,5σ.
- **MSA / Gage R&R:** análise do sistema de medição; decompõe a variação em
  repetibilidade (mesmo operador, mesma peça), reprodutibilidade (operadores
  diferentes) e peça a peça. %GRR <10% bom, 10–30% condicional, >30% ruim.
- **ndc:** número de categorias distintas que a medição distingue; ≥5 é o alvo.
- **Pareto:** ordenar causas/defeitos por frequência e atacar os poucos vitais.
- **Ishikawa (espinha de peixe):** diagrama de causas em 6M — Método, Mão de
  obra, Material, Máquina, Medição, Meio ambiente.
- **Regras de Nelson/Western Electric:** padrões na carta que sinalizam causa
  especial mesmo sem ponto fora do limite (sequência, tendência, zona A...).

## Erros comuns (e como este projeto evita)
1. **Confundir limite de controle com especificação.** Carta usa limite de
   controle; Cp/Cpk usa especificação. Misturar os dois invalida a conclusão.
2. **Calcular limites com o processo já fora de controle.** Os limites
   "absorvem" o problema e nada dispara. Aqui a Fase I usa só os 25
   primeiros subgrupos estáveis.
3. **Recalcular limite a cada ponto.** Limite de Fase II é fixo; recalcular
   apaga o sinal.
4. **Reportar Cp sem Cpk.** Cp 2,10 com Cpk 1,47 conta histórias diferentes.
5. **Ignorar o sistema de medição.** Com %GRR de 42%, parte do "processo"
   que você vê é o instrumento. MSA vem antes de CEP fino.
6. **Pareto com "outros" gigante.** 34,7% em "Outros defeitos" pede abrir a
   categoria antes de priorizar.
7. **Subgrupo misturando turnos/linhas.** Infla a variação dentro e mascara
   deslocamento entre turnos. Subgrupo racional é homogêneo; turno/linha
   entram como estratificação (ver SQL).
8. **Usar desvio geral no Cpk sem dizer.** O formal usa σ dentro do
   subgrupo (R-barra/d2); desvio geral mistura deslocamentos e vira Ppk.
