# Textos prontos — GitHub, LinkedIn e entrevista

## Descrição curta (GitHub)
Controle estatístico de processo na prática: Pareto de defeitos com dados
reais (Steel Plates Faults/UCI, 1.941 chapas), cartas X-barra/R com regras
de Nelson, Cp/Cpk e estudo Gage R&R (MSA) com dados simulados declarados.
Python + SQL de monitoramento por turno/linha.

## Post de LinkedIn (rascunho)
Qualidade não é inspeção no fim da linha, é estatística durante o processo.

No meu novo projeto de portfólio juntei dados reais de defeitos em chapas
de aço (UCI, 1.941 chapas) com um processo simulado de usinagem para
mostrar o ciclo completo: Pareto para priorizar (3 defeitos = 75,5%),
cartas X-barra/R detectando um deslocamento de média pelas regras de
Nelson, Cp/Cpk caindo de 2,08 para 1,47 sem a dispersão mudar — e um
Gage R&R mostrando que, com %GRR de 42%, o primeiro problema a resolver
é o sistema de medição, não o processo.

Código, dados e documentação completa no GitHub. #qualidade #CEP #dados

## Roteiro de entrevista (2 minutos)
1. **Problema:** processo sob controle? Capaz? Medição confiável?
2. **Dados:** Pareto com base real UCI; cartas/GRR com simulação declarada
   e causa especial plantada — sei a verdade e testo a detecção.
3. **Achados:** 75,5% dos defeitos em 3 categorias; regra 5 de Nelson
   detecta no subgrupo 27; Cpk 2,08→1,47 por descentralização; %GRR 42%
   reprova o sistema de medição (ndc=3).
4. **Decisão que eu tomaria:** abrir a categoria "outros" do Pareto,
   investigar desgaste de ferramenta no degrau de média e melhorar a
   medição antes de apertar tolerância.
5. **Limitações:** simulação não é fábrica; Cp/Cpk supõe normalidade e
   controle; Ishikawa é hipótese até estratificar por turno/linha.
