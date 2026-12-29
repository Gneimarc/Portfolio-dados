"""Geração do censo operacional hospitalar sintético (declarado).

Objetivo
    Produzir a série diária de ocupação, fluxo, espera e cancelamentos
    cirúrgicos usada nos indicadores operacionais do projeto. A base real
    do UCI não traz leitos, datas, espera nem cancelamentos, e não há censo
    diário hospitalar público aberto; por isso o cenário é simulado com
    parâmetros declarados e verdade conhecida: um hospital fictício de
    220 leitos em 6 especialidades, ao longo de 12 meses, com gargalo
    plantado de pressão sobre UTI e Clínica Médica no inverno. Nenhum número
    gerado aqui descreve um hospital real e não há dados pessoais envolvidos.

Entradas
    - Nenhum arquivo de entrada e nenhum parâmetro externo. Os parâmetros
      por especialidade (leitos, ocupação-base, permanência média e espera
      base) estão declarados na tabela ESP, e as relações estruturais
      (sazonalidade, memória do censo, espera não linear acima de 85% de
      ocupação e cancelamento crescente com a ocupação) estão explícitas
      no laço de geração.
    - Semente fixa (42) do gerador aleatório, para que qualquer execução
      reproduza exatamente o mesmo arquivo.

Saídas
    - Arquivo 'censo_operacional_sintetico.csv' nesta pasta ('dados/'):
      2.190 linhas (365 dias x 6 especialidades) com leitos, leitos
      ocupados, entradas, saídas, paciente-dia, espera média em minutos e
      cirurgias agendadas/canceladas por dia e especialidade.
    - Mensagem de confirmação no terminal com as dimensões geradas.

Uso
    Executar 'python3 dados/gerar_operacional_sintetico.py' a partir da
    raiz do projeto.
"""
import pathlib
import numpy as np, pandas as pd
# Gerador com semente fixa: reprodutibilidade total da série gerada.
rng = np.random.default_rng(42)
# Saída ancorada na pasta deste script ('dados/'), independentemente do
# diretório de trabalho de quem executa o comando.
AQUI = pathlib.Path(__file__).parent
# especialidade: (leitos, ocupação-base, permanência média dias, espera base min)
# Os parâmetros reproduzem ordens de grandeza típicas de um hospital geral:
# UTI e Cardiologia com ocupação-base alta, Pediatria e Ortopedia mais
# folgadas. O total de leitos soma 220.
ESP = {"Clínica Médica": (70, .82, 5.2, 95), "Cirurgia Geral": (45, .76, 4.1, 70),
       "Cardiologia": (30, .85, 4.8, 80), "Ortopedia": (30, .72, 3.6, 65),
       "UTI Adulto": (25, .88, 6.5, 40), "Pediatria": (20, .68, 3.2, 55)}
# Ano completo de 2025, em granularidade diária, para que sazonalidade e
# picos mensais apareçam nos indicadores agregados por mês.
datas = pd.date_range("2025-01-01", "2025-12-31", freq="D")
linhas = []
# Cada especialidade evolui como série própria, com nível de ocupação
# persistente dia a dia; o hospital é a soma das especialidades.
for esp,(leitos,occ,los,espera) in ESP.items():
    nivel = occ
    for dt in datas:
        # sazonalidade: inverno (jun-ago) pressiona Clínica e UTI
        # Pico gaussiano centrado no dia 200 do ano para as especialidades
        # sensíveis a doenças respiratórias; nas demais, oscilação senoidal
        # suave ao longo do ano.
        saz = 0.07*np.exp(-((dt.dayofyear-200)/45)**2) if esp in ("UTI Adulto","Clínica Médica") else 0.02*np.sin(2*np.pi*dt.dayofyear/365)
        # passeio aleatório suave = memória do censo (quem internou ontem segue hoje)
        # O nível de hoje retém 92% do de ontem e converge lentamente para a
        # ocupação-base ajustada pela sazonalidade, com ruído pequeno. O
        # truncamento entre 45% e 99,5% impede valores impossíveis.
        nivel = np.clip(0.92*nivel + 0.08*(occ+saz) + rng.normal(0,.012), .45, .995)
        ocupados = int(round(leitos*nivel))
        # Fluxo coerente com a permanência média: saídas diárias em torno de
        # ocupados/permanência, e entradas acompanhando as saídas com ruído,
        # de modo que giro e permanência implícita sejam recuperáveis.
        saidas = max(0, int(round(ocupados/los + rng.normal(0,1.2))))
        entradas = max(0, saidas + int(round(rng.normal(0,1.5))))
        # espera cresce de forma não linear quando ocupação passa de 85%
        # Abaixo do limiar, a espera oscila em torno da base da especialidade;
        # acima dele, cresce de forma acelerada, reproduzindo o efeito de
        # fila quando o sistema perde folga. Piso de 15 minutos.
        espera_dia = max(15, espera*(1+3.2*max(0,nivel-.85)**1.5*10) + rng.normal(0,12))
        # Volume cirúrgico concentrado nas especialidades cirúrgicas; nas
        # demais, apenas procedimentos eventuais.
        cirurgias = int(rng.poisson(9)) if esp in ("Cirurgia Geral","Ortopedia","Cardiologia") else int(rng.poisson(2))
        p_cancel = .04 + .35*max(0,nivel-.88)  # sem leito de UTI, cancela cirurgia
        # Cancelamentos como binomial sobre as agendadas, com probabilidade
        # base de 4% que sobe com a ocupação acima de 88% (teto de 60%).
        cancel = int(rng.binomial(cirurgias, min(p_cancel,.6))) if cirurgias else 0
        # paciente_dia igual aos leitos ocupados do dia: é o numerador
        # clássico da taxa de ocupação (paciente-dia / leito-dia).
        linhas.append(dict(data=dt.date(), especialidade=esp, leitos=leitos,
            leitos_ocupados=ocupados, entradas=entradas, saidas=saidas,
            paciente_dia=ocupados, espera_media_min=round(espera_dia,1),
            cirurgias_agendadas=cirurgias, cirurgias_canceladas=cancel))
df = pd.DataFrame(linhas)
df.to_csv(AQUI/"censo_operacional_sintetico.csv", index=False)
print(f"{len(df)} linhas (365 dias x {df.especialidade.nunique()} especialidades)")
