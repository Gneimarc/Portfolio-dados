# Glossário hospitalar e erros comuns

| Termo | Definição operacional |
|---|---|
| Paciente-dia | Soma dos leitos ocupados em cada dia do período |
| Taxa de ocupação | Paciente-dia ÷ (leitos × dias) × 100 |
| Tempo médio de permanência | Paciente-dia ÷ saídas (ou média dos dias por alta) |
| Giro de leito | Saídas ÷ leitos no período (quantos pacientes cada leito atendeu) |
| Reinternação em 30 dias | Nova internação até 30 dias após a alta ÷ altas elegíveis |
| Mortalidade hospitalar | Óbitos ÷ saídas × 100 |
| Case-mix | Perfil/gravidade dos pacientes; sem ajustar, comparar especialidades é injusto |
| Alta elegível | Alta de paciente vivo e fora de hospice (pode reinternar) |

## Erros que derrubam analista em entrevista
1. **Confundir ocupação com giro.** Ocupação alta com permanência longa =
   giro baixo: leito cheio não é leito produtivo. Relação: ocupação ≈
   giro × permanência ÷ dias do período.
2. **Denominador errado na reinternação.** Incluir óbitos e hospice
   subestima a taxa. Aqui: 11,39% nos elegíveis (99.343), não nos 101.766.
3. **Comparar especialidade sem case-mix.** Nefrologia reinterna 16,1% e
   Cardiologia 8,0% — isso reflete gravidade/cronicidade, não "pior cuidado".
4. **Média de permanência sem mediana.** Distribuição assimétrica: média
   4,4 dias, mediana 4. Poucos casos longos puxam a média.
5. **Achar que ocupação de 100% é meta.** Acima de ~85% espera e
   cancelamentos crescem de forma não linear (teoria das filas): hospital
   precisa de folga para emergência.
6. **Modelo de risco sem calibração.** AUC mede ordenação; decisão clínica
   precisa saber se "20% de risco" significa 20% de verdade (decil).
7. **Vazamento (leakage).** Usar variável só conhecida após a alta para
   "prever" reinternação infla o AUC e não serve na prática.
