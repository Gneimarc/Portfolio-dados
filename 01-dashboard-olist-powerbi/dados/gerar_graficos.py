"""Graficos do mockup, gerados dos dados reais processados.
Estilo claro azul/verde, mesmo padrao visual do Glaube."""
import json, pathlib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

RAIZ = pathlib.Path(__file__).resolve().parent.parent
res = json.loads((RAIZ/"dados/processados/resultados.json").read_text(encoding="utf-8"))
AZUL, VERDE, CINZA = "#1565C0", "#00897B", "#90A4AE"
plt.rcParams.update({"figure.facecolor": "white", "axes.facecolor": "white",
                     "font.family": "DejaVu Sans", "axes.edgecolor": CINZA})

def salvar(fig, nome):
    fig.tight_layout(); fig.savefig(RAIZ/"imagens"/nome, dpi=150); plt.close(fig); print(nome)

# 1 receita mensal (corta cauda incompleta 2018-09+ e inicio esparso 2016)
m = {k: v for k, v in res["receita_mensal"].items() if "2017-01" <= k <= "2018-08"}
fig, ax = plt.subplots(figsize=(10, 4.2))
ax.plot(list(m), [v/1000 for v in m.values()], color=AZUL, marker="o", ms=4, lw=2)
ax.fill_between(list(m), [v/1000 for v in m.values()], color=AZUL, alpha=0.12)
ax.set_title("Receita mensal sem frete (R$ mil) — jan/2017 a ago/2018")
ax.set_ylabel("R$ mil"); plt.setp(ax.get_xticklabels(), rotation=45, ha="right"); ax.grid(axis="y", alpha=.3)
salvar(fig, "01_receita_mensal.png")

# 2 top categorias
cat = res["top_categorias"]
fig, ax = plt.subplots(figsize=(9, 4.6))
ax.barh(list(cat)[::-1], [v/1000 for v in list(cat.values())[::-1]], color=VERDE)
ax.set_title("Top 10 categorias por receita (R$ mil)"); ax.set_xlabel("R$ mil"); ax.grid(axis="x", alpha=.3)
salvar(fig, "02_top_categorias.png")

# 3 receita por UF
uf = res["receita_por_uf_top10"]
fig, ax = plt.subplots(figsize=(9, 4.4))
ax.bar(list(uf), [v/1e6 for v in uf.values()], color=AZUL)
ax.set_title("Receita por UF do cliente — top 10 (R$ milhoes)"); ax.set_ylabel("R$ milhoes"); ax.grid(axis="y", alpha=.3)
salvar(fig, "03_receita_uf.png")

# 4 atraso x nota
fig, ax = plt.subplots(figsize=(6.5, 4.2))
grupos = ["No prazo", "Atrasado"]; notas = [res["nota_media_no_prazo"], res["nota_media_atrasados"]]
ax.bar(grupos, notas, color=[VERDE, "#C62828"], width=.55)
from decimal import Decimal, ROUND_HALF_UP
for i, n in enumerate(notas):
    rotulo = str(Decimal(str(n)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)).replace(".", ",")
    ax.text(i, n + .08, rotulo, ha="center", fontsize=13, fontweight="bold")
ax.set_ylim(0, 5); ax.set_title("Nota media da avaliacao (1 a 5)"); ax.grid(axis="y", alpha=.3)
salvar(fig, "04_atraso_x_nota.png")

# 5 mix pagamento
pag = res["pagamento_mix_pct"]
rotulos = {"credit_card": "Cartao de credito", "boleto": "Boleto", "voucher": "Voucher", "debit_card": "Cartao de debito"}
fig, ax = plt.subplots(figsize=(7, 4.2))
ax.barh([rotulos.get(k, k) for k in pag][::-1], list(pag.values())[::-1], color=AZUL)
ax.set_title("Pedidos por tipo de pagamento principal (%)"); ax.set_xlabel("% dos pedidos validos"); ax.grid(axis="x", alpha=.3)
salvar(fig, "05_mix_pagamento.png")
