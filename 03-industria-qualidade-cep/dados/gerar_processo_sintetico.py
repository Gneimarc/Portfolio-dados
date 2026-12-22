"""Gera dados SINTÉTICOS de processo para cartas de controle, Cp/Cpk e Gage R&R.

ATENÇÃO: estes dados são SIMULADOS por este script (semente fixa), criados só
para estudar CEP. Nenhum número daqui é medição real de fábrica alguma.
O Pareto de defeitos do projeto usa a base real Steel Plates Faults (UCI).

Cenário simulado: usinagem de um eixo, diâmetro nominal 25,00 mm,
especificação 24,90–25,10 mm. 40 subgrupos de n=5 peças (um por hora),
3 turnos, 2 linhas. A partir do subgrupo 26 a média desloca +0,03 mm
(desgaste de ferramenta) — causa especial plantada para as regras de
Nelson detectarem. Também gera o estudo Gage R&R: 10 peças x 3 operadores
x 3 repetições, com variâncias conhecidas.
"""
import numpy as np, pandas as pd
from pathlib import Path

rng = np.random.default_rng(42)
DESTINO = Path(__file__).parent

def processo():
    linhas = []
    for sub in range(1, 41):
        media = 25.00 if sub <= 25 else 25.03   # deslocamento plantado
        turno = ["A", "B", "C"][(sub - 1) % 3]
        linha = "L1" if sub % 2 else "L2"
        for peca in range(1, 6):
            linhas.append(dict(subgrupo=sub, peca=peca, turno=turno, linha=linha,
                               diametro_mm=round(rng.normal(media, 0.02), 4)))
    df = pd.DataFrame(linhas)
    df.to_csv(DESTINO / "processo_sintetico.csv", index=False)
    print("processo_sintetico.csv:", len(df), "medições (SIMULADAS)")
    return df

def gage_rr():
    # variâncias plantadas: peça sigma=0.030, operador sigma=0.008, repetição sigma=0.010
    linhas = []
    pecas = rng.normal(25.00, 0.030, 10)
    vies_operador = rng.normal(0, 0.008, 3)
    for i, peca in enumerate(pecas, 1):
        for op in range(1, 4):
            for rep in range(1, 4):
                linhas.append(dict(peca=i, operador=op, repeticao=rep,
                    medida_mm=round(peca + vies_operador[op-1] + rng.normal(0, 0.010), 4)))
    df = pd.DataFrame(linhas)
    df.to_csv(DESTINO / "gage_rr_sintetico.csv", index=False)
    print("gage_rr_sintetico.csv:", len(df), "medições (SIMULADAS)")
    return df

if __name__ == "__main__":
    processo(); gage_rr()
