#!/usr/bin/env python3
"""Gráficos do projeto (gerados por código, estilo claro azul/verde).
Uso: python src/gerar_graficos.py  (depois de rodar src/ferramenta.py)"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

RAIZ = Path(__file__).resolve().parent.parent
CORES = {"REPOR_JA": "#d64545", "LIQUIDAR": "#7a4fa3", "PROMOVER": "#e08a1e",
         "PAUSAR_COMPRA": "#2a7fbf", "MONITORAR": "#9db8b8"}
plt.rcParams.update({"figure.facecolor": "white", "axes.facecolor": "white",
                     "axes.edgecolor": "#b9d2d2", "axes.labelcolor": "#123",
                     "text.color": "#123", "xtick.color": "#345", "ytick.color": "#345",
                     "axes.titlesize": 12, "axes.titleweight": "bold"})


def salvar(fig, nome):
    fig.tight_layout()
    fig.savefig(RAIZ / "imagens" / nome, dpi=150)
    plt.close(fig)
    print("imagens/" + nome)


def main():
    d = pd.read_csv(RAIZ / "dados" / "acoes_priorizadas.csv")

    # 1) Cobertura x demanda, cor = ação (o mapa da loja numa olhada)
    fig, ax = plt.subplots(figsize=(9, 5.5))
    ativos = d[d["vendas_180d"] > 0].copy()
    ativos["cob_plot"] = ativos["cobertura_dias"].clip(upper=400)
    for acao, g in ativos.groupby("acao"):
        ax.scatter(g["demanda_dia"], g["cob_plot"], s=45, alpha=0.8,
                   color=CORES[acao], label=f"{acao} ({len(g)})", edgecolors="white")
    ax.axhline(21, color="#d64545", ls="--", lw=1)
    ax.text(ativos["demanda_dia"].max(), 24, "lead time típico (~21 dias)", ha="right", color="#d64545")
    ax.axhline(90, color="#e08a1e", ls="--", lw=1)
    ax.text(ativos["demanda_dia"].max(), 96, "promover acima de 90 dias", ha="right", color="#e08a1e")
    ax.set_xscale("log"); ax.set_xlabel("Demanda (unidades/dia, média 180d) — escala log")
    ax.set_ylabel("Cobertura do estoque (dias, teto 400)")
    ax.set_title("Cada ponto é um SKU: quem vai romper, quem está encalhado")
    ax.legend(frameon=False, fontsize=9); ax.grid(alpha=0.2)
    salvar(fig, "01_cobertura_x_demanda.png")

    # 2) Capital imobilizado por classe de estoque
    ordem = ["saudavel", "excesso", "parado", "morto"]
    cap = d.groupby("classe_estoque")["capital_imobilizado"].sum().reindex(ordem).fillna(0)
    fig, ax = plt.subplots(figsize=(8, 4.8))
    barras = ax.bar(["Saudável", "Excesso\n(cobertura >180d)", "Parado\n(90–179d sem venda)",
                     "Morto\n(180+d sem venda)"], cap.values,
                    color=["#2a9d8f", "#e0b41e", "#e08a1e", "#7a4fa3"])
    for b, v in zip(barras, cap.values):
        ax.text(b.get_x() + b.get_width() / 2, v + 150, f"R$ {v:,.0f}", ha="center", fontweight="bold")
    ax.set_ylabel("Capital imobilizado a custo (R$)")
    ax.set_title("Onde o dinheiro está preso, por classe de estoque")
    ax.grid(axis="y", alpha=0.2)
    salvar(fig, "02_capital_por_classe.png")

    # 3) Top 15 ações por impacto estimado
    top = d[d["acao"] != "MONITORAR"].nlargest(15, "impacto_estimado_rs").iloc[::-1]
    fig, ax = plt.subplots(figsize=(9, 6))
    ax.barh([f"{s[:8]}… · {a}" for s, a in zip(top["sku"], top["acao"])],
            top["impacto_estimado_rs"], color=[CORES[a] for a in top["acao"]])
    for i, v in enumerate(top["impacto_estimado_rs"]):
        ax.text(v + 15, i, f"R$ {v:,.0f}", va="center", fontsize=9)
    ax.set_xlabel("Impacto estimado (R$) — ver definição por ação no README")
    ax.set_title("Top 15 ações priorizadas: a lista da segunda-feira")
    ax.grid(axis="x", alpha=0.2)
    salvar(fig, "03_top_acoes_impacto.png")

    # 4) Curva ABC: concentração de receita e de SKUs
    abc = d.groupby("curva_abc").agg(skus=("sku", "count"),
                                     receita=("vendas_180d", lambda s: (s * d.loc[s.index, "preco_medio"]).sum()))
    abc = abc.reindex(["A", "B", "C"])
    fig, ax = plt.subplots(figsize=(8, 4.8))
    x = np.arange(3)
    ax.bar(x - 0.2, 100 * abc["skus"] / abc["skus"].sum(), 0.4, label="% dos SKUs", color="#9db8b8")
    ax.bar(x + 0.2, 100 * abc["receita"] / abc["receita"].sum(), 0.4, label="% da receita 180d", color="#0b6e6e")
    ax.set_xticks(x, ["A", "B", "C"]); ax.set_ylabel("%")
    ax.set_title("Curva ABC: poucos SKUs pagam a loja — são eles que não podem romper")
    ax.legend(frameon=False); ax.grid(axis="y", alpha=0.2)
    salvar(fig, "04_curva_abc.png")


if __name__ == "__main__":
    main()
