# Roteiro de estudo com exercícios

1. Rode `dados/baixar_dados.py`, `dados/gerar_operacional_sintetico.py` e
   `src/analise_hospital.py`. Confira: 101.766 internações, reinternação
   11,39%, AUC 0,633.
2. **Exercício A:** recalcule a reinternação incluindo óbitos no denominador.
   Quanto muda? Por que a versão com elegíveis é a correta?
3. **Exercício B:** prove com os números do censo que ocupação ≈ giro ×
   permanência ÷ 30,44 para uma especialidade.
4. **Exercício C:** mude o corte do modelo para sensibilidade de 80%.
   Quantos falsos positivos por verdadeiro positivo? Vale para busca ativa?
5. **Exercício D:** adicione `A1Cresult` ao modelo. O AUC muda? E a
   interpretação clínica?
6. **Exercício E:** no SQL, escreva a consulta de ocupação dos últimos
   7 dias por especialidade com alerta >85%.
7. Monte a página 1 do dashboard no Power BI seguindo
   `docs/dashboard_especificacao.md` (reaproveita o roteiro do Projeto 1).
