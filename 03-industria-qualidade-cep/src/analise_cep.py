"""Análise CEP completa: Pareto (dados reais UCI), cartas X-barra/R,
regras de Nelson, Cp/Cpk e Gage R&R (dados sintéticos declarados).

Rode: python3 src/analise_cep.py   (a partir da pasta do projeto)
Gera imagens em imagens/ e docs/resultados.json.
"""
import json
from pathlib import Path
import numpy as np, pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from scipy import stats

RAIZ = Path(__file__).resolve().parent.parent
IMG, DOCS, DADOS = RAIZ/"imagens", RAIZ/"docs", RAIZ/"dados"
for p in (IMG, DOCS): p.mkdir(exist_ok=True)
R = {}

# ---------- 1) Pareto de defeitos — base REAL Steel Plates Faults (UCI) ----------
steel = pd.read_csv(DADOS/"steel_plates_faults.csv")
defeitos = ["Pastry","Z_Scratch","K_Scatch","Stains","Dirtiness","Bumps","Other_Faults"]
rotulos = {"Pastry":"Pastry (massa)","Z_Scratch":"Arranhão Z","K_Scatch":"Arranhão K",
           "Stains":"Manchas","Dirtiness":"Sujeira","Bumps":"Protuberâncias",
           "Other_Faults":"Outros defeitos"}
cont = steel[defeitos].sum().sort_values(ascending=False)
pct = cont/cont.sum()*100; acum = pct.cumsum()
R["pareto_real"] = {rotulos[k]: {"n": int(cont[k]), "pct": round(float(pct[k]),1),
                   "acum_pct": round(float(acum[k]),1)} for k in cont.index}
R["pareto_real"]["_total_chapas"] = int(len(steel))
fig, ax = plt.subplots(figsize=(9,4.5))
ax.bar([rotulos[k] for k in cont.index], cont.values, color="#2a7f9e")
ax.set_ylabel("Chapas com o defeito"); ax.tick_params(axis="x", rotation=25)
ax2 = ax.twinx(); ax2.plot([rotulos[k] for k in cont.index], acum.values,
                           color="#c0392b", marker="o"); ax2.set_ylim(0,105)
ax2.set_ylabel("% acumulado"); ax2.axhline(80, ls="--", color="gray")
ax.set_title("Pareto de defeitos — Steel Plates Faults (UCI, dados reais, n=1.941)")
fig.tight_layout(); fig.savefig(IMG/"01_pareto_defeitos.png", dpi=130); plt.close(fig)

# ---------- 2) Cartas X-barra e R — processo SINTÉTICO ----------
proc = pd.read_csv(DADOS/"processo_sintetico.csv")
g = proc.groupby("subgrupo")["diametro_mm"]
medias, amplitudes, n = g.mean(), g.max()-g.min(), 5
# Constantes de carta de controle para n=5 (Montgomery): A2, D3, D4, d2
A2, D3, D4, d2 = 0.577, 0.0, 2.115, 2.326
xbb, rbar = medias.mean(), amplitudes.mean()
# Limites da Fase I usando só os 25 primeiros subgrupos (antes do deslocamento)
xb1, rb1 = medias.iloc[:25].mean(), amplitudes.iloc[:25].mean()
lim = dict(lsc_x=xb1+A2*rb1, lic_x=xb1-A2*rb1, lc_x=xb1,
           lsc_r=D4*rb1, lic_r=D3*rb1, lc_r=rb1)
sigma_dentro = rb1/d2                     # sigma estimado dentro do subgrupo
R["cartas"] = {k: round(float(v),4) for k,v in lim.items()}
R["cartas"]["sigma_dentro_mm"] = round(float(sigma_dentro),4)

fig, (a1,a2) = plt.subplots(2,1,figsize=(10,6), sharex=True)
a1.plot(medias.index, medias.values, "o-", color="#2a7f9e")
for y,ls,c in [(lim["lsc_x"],"--","#c0392b"),(lim["lic_x"],"--","#c0392b"),(lim["lc_x"],"-","gray")]:
    a1.axhline(y, ls=ls, color=c)
a1.axvline(25.5, ls=":", color="orange")
a1.set_ylabel("Média do subgrupo (mm)"); a1.set_title("Carta X-barra (n=5) — limites da Fase I; deslocamento plantado após o subgrupo 25")
a2.plot(amplitudes.index, amplitudes.values, "o-", color="#27ae60")
for y,ls,c in [(lim["lsc_r"],"--","#c0392b"),(lim["lc_r"],"-","gray")]:
    a2.axhline(y, ls=ls, color=c)
a2.axvline(25.5, ls=":", color="orange")
a2.set_ylabel("Amplitude R (mm)"); a2.set_xlabel("Subgrupo (hora)"); a2.set_title("Carta R")
fig.tight_layout(); fig.savefig(IMG/"02_cartas_xbarra_r.png", dpi=130); plt.close(fig)

# ---------- 3) Regras de Nelson sobre a carta X-barra ----------
s = sigma_dentro/np.sqrt(n)               # sigma da média
z = (medias - xb1)/s
regras = {}
regras["1_ponto_fora_3sigma"] = [int(i) for i in medias.index[np.abs(z) > 3]]
seq = np.sign(z.values); corrida, atual = [], 1
for i in range(1, len(seq)):
    atual = atual+1 if seq[i] == seq[i-1] and seq[i] != 0 else 1
    if atual >= 9: corrida.append(int(medias.index[i]))
regras["2_nove_mesmo_lado"] = corrida
tend = []
for i in range(5, len(medias)):
    trecho = medias.values[i-5:i+1]
    if np.all(np.diff(trecho) > 0) or np.all(np.diff(trecho) < 0):
        tend.append(int(medias.index[i]))
regras["3_seis_tendencia"] = tend
dois_de_tres = []
for i in range(2, len(z)):
    if sum(np.abs(z.values[i-2:i+1]) > 2) >= 2 and len(set(np.sign(z.values[i-2:i+1]))) == 1:
        dois_de_tres.append(int(medias.index[i]))
regras["5_dois_de_tres_zona_A"] = dois_de_tres
R["nelson"] = regras

# ---------- 4) Cp/Cpk (antes x depois do deslocamento) ----------
LIE, LSE = 24.90, 25.10
def capacidade(valores, media, sigma):
    cp = (LSE-LIE)/(6*sigma)
    cpk = min((LSE-media)/(3*sigma), (media-LIE)/(3*sigma))
    ppm = (stats.norm.cdf((LIE-media)/sigma) + 1-stats.norm.cdf((LSE-media)/sigma))*1e6
    return dict(media=round(float(media),4), sigma=round(float(sigma),4),
                Cp=round(float(cp),2), Cpk=round(float(cpk),2), ppm_esperado=round(float(ppm),1))
antes = proc[proc.subgrupo <= 25]["diametro_mm"]
depois = proc[proc.subgrupo > 25]["diametro_mm"]
R["capacidade"] = {
  "fase_estavel_sub1_25": capacidade(antes, xb1, sigma_dentro),
  "apos_deslocamento_sub26_40": capacidade(depois, medias.iloc[25:].mean(), sigma_dentro),
  "especificacao_mm": [LIE, LSE]}

x = np.linspace(24.86, 25.14, 400)
fig, ax = plt.subplots(figsize=(9,4.5))
for media, cor, rot in [(xb1,"#2a7f9e","Fase estável (centrado)"),
                        (medias.iloc[25:].mean(),"#c0392b","Após deslocamento +0,03")]:
    ax.plot(x, stats.norm.pdf(x, media, sigma_dentro), color=cor, label=rot)
ax.axvline(LIE, ls="--", color="gray"); ax.axvline(LSE, ls="--", color="gray")
ax.text(LIE, ax.get_ylim()[1]*0.9, " LIE 24,90"); ax.text(LSE, ax.get_ylim()[1]*0.9, " LSE 25,10")
ax.set_xlabel("Diâmetro (mm)"); ax.set_ylabel("Densidade")
ax.set_title("Capacidade do processo: distribuição x especificação"); ax.legend()
fig.tight_layout(); fig.savefig(IMG/"03_capacidade_cp_cpk.png", dpi=130); plt.close(fig)

# ---------- 5) Gage R&R (ANOVA, dados sintéticos) ----------
gr = pd.read_csv(DADOS/"gage_rr_sintetico.csv")
p, o, r = gr.peca.nunique(), gr.operador.nunique(), gr.repeticao.nunique()
gm = gr.medida_mm.mean()
ss_total = ((gr.medida_mm-gm)**2).sum()
ss_peca = o*r*((gr.groupby("peca").medida_mm.mean()-gm)**2).sum()
ss_oper = p*r*((gr.groupby("operador").medida_mm.mean()-gm)**2).sum()
cel = gr.groupby(["peca","operador"]).medida_mm.mean()
ss_cel = r*((cel-gm)**2).sum()
ss_inter = ss_cel - ss_peca - ss_oper
ss_erro = ss_total - ss_cel
ms = dict(peca=ss_peca/(p-1), oper=ss_oper/(o-1),
          inter=ss_inter/((p-1)*(o-1)), erro=ss_erro/(p*o*(r-1)))
var_rep = ms["erro"]
var_inter = max((ms["inter"]-ms["erro"])/r, 0)
var_oper = max((ms["oper"]-ms["inter"])/(p*r), 0)
var_peca = max((ms["peca"]-ms["inter"])/(o*r), 0)
var_grr = var_rep + var_oper + var_inter
var_total = var_grr + var_peca
pct_grr = 100*np.sqrt(var_grr/var_total)
ndc = 1.41*np.sqrt(var_peca/var_grr)
R["gage_rr"] = dict(sigma_repetibilidade=round(float(np.sqrt(var_rep)),4),
    sigma_reprodutibilidade=round(float(np.sqrt(var_oper+var_inter)),4),
    sigma_grr=round(float(np.sqrt(var_grr)),4),
    sigma_peca=round(float(np.sqrt(var_peca)),4),
    pct_grr=round(float(pct_grr),1), ndc=round(float(ndc),1),
    pct_tolerancia=round(float(100*6*np.sqrt(var_grr)/(LSE-LIE)),1))
fig, ax = plt.subplots(figsize=(8,4))
comp = {"Repetibilidade":np.sqrt(var_rep),"Reprodutibilidade":np.sqrt(var_oper+var_inter),
        "GRR total":np.sqrt(var_grr),"Peça a peça":np.sqrt(var_peca)}
ax.bar(comp.keys(), [v*1000 for v in comp.values()], color="#2a7f9e")
ax.set_ylabel("Desvio-padrão (µm)")
ax.set_title(f"Gage R&R: %GRR = {pct_grr:.1f}%  |  ndc = {ndc:.1f}")
fig.tight_layout(); fig.savefig(IMG/"04_gage_rr.png", dpi=130); plt.close(fig)

(DOCS/"resultados.json").write_text(json.dumps(R, indent=2, ensure_ascii=False))
print(json.dumps(R, indent=2, ensure_ascii=False))
