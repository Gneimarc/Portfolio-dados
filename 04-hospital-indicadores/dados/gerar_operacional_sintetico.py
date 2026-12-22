"""Gera censo operacional hospitalar SINTÉTICO (declarado), semente 42.
Por quê: a base real UCI não traz leitos, datas, espera nem cancelamentos,
e nenhum hospital publica censo diário aberto. Simulamos 12 meses de um
hospital fictício de 220 leitos para estudar ocupação, giro, espera e
cancelamentos com verdade conhecida (gargalo plantado: UTI no inverno).
Nenhum número daqui descreve hospital real. Sem dados pessoais.
"""
import pathlib
import numpy as np, pandas as pd
rng = np.random.default_rng(42)
AQUI = pathlib.Path(__file__).parent
# especialidade: (leitos, ocupação-base, permanência média dias, espera base min)
ESP = {"Clínica Médica": (70, .82, 5.2, 95), "Cirurgia Geral": (45, .76, 4.1, 70),
       "Cardiologia": (30, .85, 4.8, 80), "Ortopedia": (30, .72, 3.6, 65),
       "UTI Adulto": (25, .88, 6.5, 40), "Pediatria": (20, .68, 3.2, 55)}
datas = pd.date_range("2025-01-01", "2025-12-31", freq="D")
linhas = []
for esp,(leitos,occ,los,espera) in ESP.items():
    nivel = occ
    for dt in datas:
        # sazonalidade: inverno (jun-ago) pressiona Clínica e UTI
        saz = 0.07*np.exp(-((dt.dayofyear-200)/45)**2) if esp in ("UTI Adulto","Clínica Médica") else 0.02*np.sin(2*np.pi*dt.dayofyear/365)
        # passeio aleatório suave = memória do censo (quem internou ontem segue hoje)
        nivel = np.clip(0.92*nivel + 0.08*(occ+saz) + rng.normal(0,.012), .45, .995)
        ocupados = int(round(leitos*nivel))
        saidas = max(0, int(round(ocupados/los + rng.normal(0,1.2))))
        entradas = max(0, saidas + int(round(rng.normal(0,1.5))))
        # espera cresce de forma não linear quando ocupação passa de 85%
        espera_dia = max(15, espera*(1+3.2*max(0,nivel-.85)**1.5*10) + rng.normal(0,12))
        cirurgias = int(rng.poisson(9)) if esp in ("Cirurgia Geral","Ortopedia","Cardiologia") else int(rng.poisson(2))
        p_cancel = .04 + .35*max(0,nivel-.88)  # sem leito de UTI, cancela cirurgia
        cancel = int(rng.binomial(cirurgias, min(p_cancel,.6))) if cirurgias else 0
        linhas.append(dict(data=dt.date(), especialidade=esp, leitos=leitos,
            leitos_ocupados=ocupados, entradas=entradas, saidas=saidas,
            paciente_dia=ocupados, espera_media_min=round(espera_dia,1),
            cirurgias_agendadas=cirurgias, cirurgias_canceladas=cancel))
df = pd.DataFrame(linhas)
df.to_csv(AQUI/"censo_operacional_sintetico.csv", index=False)
print(f"{len(df)} linhas (365 dias x {df.especialidade.nunique()} especialidades)")
