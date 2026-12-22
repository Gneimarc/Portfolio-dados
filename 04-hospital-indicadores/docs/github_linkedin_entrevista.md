# Textos prontos

## GitHub (descrição do repositório)
Indicadores hospitalares com dados reais (UCI Diabetes 130 Hospitals,
101.766 internações): permanência, reinternação em 30 dias, mortalidade e
modelo interpretável de risco (logística, AUC 0,633, calibração por decil),
mais censo operacional sintético declarado para ocupação, giro de leito,
espera e cancelamentos. SQL de painel + especificação de dashboard.

## LinkedIn (post)
🏥 Projeto 4 do meu portfólio: indicadores hospitalares.
Com 101.766 internações reais (UCI), a reinternação em 30 dias foi de
11,39% — e o maior preditor não foi idade, foi o número de internações
anteriores (odds ratio 1,42 por desvio-padrão). Também modelei ocupação,
giro de leito e o efeito não linear acima de 85% de ocupação sobre espera
e cancelamentos. Documentação completa e reproduzível no GitHub. #dados #saude

## Entrevista (roteiro de 2 minutos)
1. Pergunta: onde estão os gargalos assistenciais e operacionais?
2. Dados: real UCI para desfecho; sintético declarado para censo (hospital
   não publica censo aberto — honestidade sobre a fonte é parte do método).
3. Achado assistencial: reinternação 11,39%; nefrologia 16,1% x cardiologia
   8,0% (case-mix, não qualidade); permanência maior associa-se a mais
   reinternação (9,3% até 2 dias → 13,9% de 7–9 dias) por gravidade.
4. Modelo: logística interpretável, AUC 0,633 — modesto e honesto; uso é
   priorizar busca ativa pós-alta, não decidir sozinho.
5. Operacional: UTI a 89,4% de ocupação média é o gargalo; acima de 85%
   espera e cancelamentos disparam.
6. Limitações: dados dos EUA 1999–2008, só diabetes, sem ajuste fino de
   case-mix; censo sintético valida método, não descreve hospital real.
