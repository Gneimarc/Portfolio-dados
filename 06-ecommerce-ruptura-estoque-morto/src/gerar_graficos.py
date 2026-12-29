#!/usr/bin/env python3
"""Gráficos do projeto de ruptura e estoque morto.

Objetivo
--------
Produzir as quatro figuras de apresentação do projeto a partir do
resultado já calculado pelo motor de regras, sem recalcular nenhuma
regra: o gráfico mostra o mesmo número que a tabela de ações publica.
Estilo claro azul/verde, gerado integralmente por código para a figura
ser reproduzível a cada nova fotografia de estoque.

Entradas
--------
'dados/acoes_priorizadas.csv', gerado previamente por
'src/ferramenta.py'. Rodar este script antes do motor produz figuras de
uma fotografia antiga; a ordem de execução é parte do processo.

Saídas
------
Quatro arquivos PNG em 'imagens/': '01_cobertura_x_demanda.png' (mapa
de SKUs por demanda e cobertura, cor por ação),
'02_capital_por_classe.png' (capital imobilizado por classe de
estoque), '03_top_acoes_impacto.png' (top 15 ações por impacto
estimado) e '04_curva_abc.png' (concentração de SKUs e receita por
curva). Cada arquivo gravado é confirmado no terminal.

Uso: 'python src/gerar_graficos.py' (depois de rodar 'src/ferramenta.py')
"""
from pathlib import Path

import matplotlib
# Backend 'Agg': renderização sem interface gráfica, para gerar os PNGs
# em servidor/CI sem depender de display.
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

RAIZ = Path(__file__).resolve().parent.parent
# Cor fixa por ação em todas as figuras: o leitor aprende o código uma
# vez (vermelho repõe, roxo liquida, laranja promove, azul pausa) e lê
# qualquer gráfico do projeto sem consultar a legenda de novo.
CORES = {"REPOR_JA": "#d64545", "LIQUIDAR": "#7a4fa3", "PROMOVER": "#e08a1e",
         "PAUSAR_COMPRA": "#2a7fbf", "MONITORAR": "#9db8b8"}
plt.rcParams.update({"figure.facecolor": "white", "axes.facecolor": "white",
                     "axes.edgecolor": "#b9d2d2", "axes.labelcolor": "#123",
                     "text.color": "#123", "xtick.color": "#345", "ytick.color": "#345",
                     "axes.titlesize": 12, "axes.titleweight": "bold"})


def salvar(fig, nome):
    """Grava a figura em 'imagens/' a 150 dpi e a fecha.

    Centralizar o salvamento garante o mesmo padrão (ajuste de layout,
    resolução, fechamento) nas quatro figuras e evita acúmulo de figuras
    abertas em memória. Imprime o caminho gravado como confirmação.
    """
    fig.tight_layout()
    fig.savefig(RAIZ / "imagens" / nome, dpi=150)
    plt.close(fig)
    print("imagens/" + nome)


def main():
    """Gera as quatro figuras a partir de 'dados/acoes_priorizadas.csv'.

    Cada figura responde a uma pergunta: onde cada SKU está (cobertura x
    demanda), onde o dinheiro está preso (capital por classe), o que
    fazer primeiro (top ações por impacto) e por que a curva A recebe
    mais proteção (concentração ABC).
    """
    d = pd.read_csv(RAIZ / "dados" / "acoes_priorizadas.csv")

    # 1) Cobertura x demanda, cor = ação (o mapa da loja numa olhada)
    # Só SKUs com venda em 180 dias: sem demanda, cobertura não é definida
    # e o ponto não teria posição honesta no mapa. Cobertura truncada em
    # 400 dias para poucos SKUs extremos não esmagarem a escala dos
    # demais; eixo de demanda em log porque a cauda longa concentra a
    # maioria dos SKUs em demanda baixa.
    fig, ax = plt.subplots(figsize=(9, 5.5))
    ativos = d[d["vendas_180d"] > 0].copy()
    ativos["cob_plot"] = ativos["cobertura_dias"].clip(upper=400)
    for acao, g in ativos.groupby("acao"):
        ax.scatter(g["demanda_dia"], g["cob_plot"], s=45, alpha=0.8,
                   color=CORES[acao], label=f"{acao} ({len(g)})", edgecolors="white")
    # Linhas de referência das regras: abaixo do lead time típico há risco
    # de ruptura antes da reposição; acima de 90 dias, a regra manda
    # promover. O gráfico expõe os limiares em vez de escondê-los.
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
    # Ordem fixa do saudável ao morto, com valor rotulado em cada barra:
    # a leitura é quanto do capital total está em cada estágio de
    # deterioração. 'reindex' com preenchimento zero mantém a classe
    # visível mesmo se uma fotografia futura não tiver SKU nela.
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
    # Barras horizontais com a maior no topo (inversão da ordem após o
    # 'nlargest'): a lista de decisão se lê de cima para baixo, na ordem
    # de execução da revisão semanal. SKU truncado em 8 caracteres, como
    # no relatório HTML, por legibilidade.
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
    # Barras pareadas de % de SKUs contra % de receita por curva: a
    # distância entre as barras da curva A é a justificativa visual de
    # proteger poucos SKUs com nível de serviço maior.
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
