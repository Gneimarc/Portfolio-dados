"""Roda a análise completa: linha simulada (CEP) + SECOM real (logística).

Objetivo
--------
Executar as duas frentes do projeto e materializar números e gráficos de
forma reproduzível com um único comando: a linha com especificação mede
antecedência e custo evitado; a base real de sensores prova o sinal em
dados de produção.

Entradas
--------
'dados/linha_simulada.csv' (gerado por 'dados/gerar_linha_simulada.py') e
'dados/secom.csv.gz' (gerado por 'dados/baixar_secom.py').

Saídas
--------
'imagens/*.png' (quatro gráficos), 'docs/resultados.json' com todos os
números citados e 'dados/alertas_lotes.csv' com os lotes pontuados.

Uso:  'python3 src/analise.py'
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

# Import do núcleo por caminho relativo ao arquivo: roda da raiz do
# projeto sem instalação do pacote nem ajuste de PYTHONPATH.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from alerta import (ESP, LIMIAR_AMARELO, LIMIAR_VERMELHO, avaliar_alertas,
                    custo_evitado, pontuar_lotes, treinar_secom)

RAIZ = Path(__file__).resolve().parents[1]
plt.rcParams.update({"figure.dpi": 130, "font.size": 10,
                     "axes.spines.top": False, "axes.spines.right": False})
CORES = {"verde": "#2e9e6b", "amarelo": "#e6a817", "vermelho": "#d64541"}


def grafico_linha(p: pd.DataFrame) -> None:
    """Gráfico da deriva da média e do escore de risco por lote.

    Painel superior: média em processo contra os limites de especificação,
    com os lotes reprovados circulados. Inferior: escore e semáforo. A
    leitura conjunta mostra o alerta subindo antes da reprovação.
    """
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(11, 6.4), sharex=True,
                                   gridspec_kw={"height_ratios": [1.15, 1]})
    ax1.axhline(ESP.lse, color="#d64541", ls="--", lw=1.2, label="LSE 25,06")
    ax1.axhline(ESP.lie, color="#d64541", ls="--", lw=1.2, label="LIE 24,94")
    ax1.axhline(ESP.alvo, color="gray", lw=0.8, label="Alvo 25,00")
    ax1.plot(p["lote"], p["media_amostra_mm"], color="#2456a6", lw=1.1,
             marker="o", ms=2.5, label="Média da amostra em processo (n=25)")
    nc = p[p["lote_nao_conforme"] == 1]
    ax1.scatter(nc["lote"], nc["media_amostra_mm"], s=90, facecolors="none",
                edgecolors="#d64541", linewidths=1.6,
                label="Lote reprovado na inspeção final (>2% fora)")
    ax1.set_ylabel("Diâmetro médio (mm)")
    ax1.set_title("Deriva por desgaste da ferramenta: a inspeção final só reprova no fim do ciclo")
    ax1.legend(fontsize=8, ncol=3, loc="lower left")
    ax1.set_ylim(24.93, 25.075)

    for sem, cor in CORES.items():
        sub = p[p["semaforo"] == sem]
        ax2.scatter(sub["lote"], sub["escore_risco"], s=22, color=cor, label=sem)
    ax2.axhline(LIMIAR_AMARELO, color="#e6a817", ls="--", lw=1)
    ax2.axhline(LIMIAR_VERMELHO, color="#d64541", ls="--", lw=1)
    ax2.scatter(nc["lote"], nc["escore_risco"], s=90, facecolors="none",
                edgecolors="black", linewidths=1.1, label="NC na inspeção final")
    ax2.set_xlabel("Lote (sequencial; cada lote = 400 peças)")
    ax2.set_ylabel("Escore de risco (0–100)")
    ax2.set_title("Escore de alerta precoce por lote (regras de CEP, antes da inspeção final)")
    ax2.legend(fontsize=8, ncol=4, loc="lower left")
    fig.tight_layout()
    fig.savefig(RAIZ / "imagens/01_deriva_e_alerta.png")
    plt.close(fig)


def grafico_custo(custo: dict) -> None:
    """Gráfico do custo da não conformidade com e sem alerta precoce.

    Comparação contrafactual sob as premissas declaradas de custo; o
    título carrega o custo evitado e a redução percentual.
    """
    fig, ax = plt.subplots(figsize=(7.5, 4.2))
    rotulos = ["Só inspeção final\n(como hoje)", "Com alerta precoce\n(intervenção por episódio)"]
    valores = [custo["custo_sem_alerta_rs"], custo["custo_com_alerta_rs"]]
    barras = ax.bar(rotulos, valores, color=["#d64541", "#2e9e6b"], width=0.55)
    for b, v in zip(barras, valores):
        ax.text(b.get_x() + b.get_width() / 2, v + 600, f"R$ {v:,.0f}".replace(",", "."),
                ha="center", fontweight="bold")
    ax.set_ylabel("Custo de não conformidade no período (R$)")
    ax.set_title(f"Custo evitado estimado: R$ {custo['custo_evitado_rs']:,.0f} "
                 f"({custo['reducao_pct']:.1f}%) — premissas no README".replace(",", "."))
    ax.set_ylim(0, max(valores) * 1.18)
    fig.tight_layout()
    fig.savefig(RAIZ / "imagens/02_custo_evitado.png")
    plt.close(fig)


def grafico_secom(met: dict) -> None:
    """Gráfico de captura e de coeficientes do modelo de sensores (SECOM).

    Esquerda: fração das falhas capturada ao segregar as unidades mais
    arriscadas, contra a diagonal aleatória. Direita: coeficiente de cada
    sensor selecionado, a leitura interpretável do modelo.
    """
    p, y = met["_p_teste"], met["_y_teste"]
    ordem = np.argsort(-p)
    y_ord = y[ordem]
    frac_unidades = np.arange(1, len(y) + 1) / len(y)
    frac_falhas = np.cumsum(y_ord) / y.sum()

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4.4))
    ax1.plot(frac_unidades * 100, frac_falhas * 100, color="#2456a6", lw=2,
             label="Modelo (5 sensores)")
    ax1.plot([0, 100], [0, 100], color="gray", ls="--", lw=1, label="Aleatório")
    ax1.axvline(15, color="#e6a817", ls=":", lw=1.4)
    cap15 = met["captura_no_teste"]["top_15pct_risco"]["recall"] * 100
    ax1.scatter([15], [cap15], color="#d64541", zorder=5)
    ax1.annotate(f"inspecionar 15% mais arriscadas\ncaptura {cap15:.0f}% das falhas",
                 xy=(15, cap15), xytext=(24, 18),
                 arrowprops={"arrowstyle": "->", "color": "#d64541"}, fontsize=9)
    ax1.set_xlabel("% de unidades segregadas/inspecionadas (ordenadas por risco)")
    ax1.set_ylabel("% das falhas do teste final capturadas")
    ax1.set_title("SECOM real — curva de captura (teste cronológico)")
    ax1.legend(fontsize=9)

    sensores = [t["sensor"] for t in met["top_sensores"]]
    coefs = [t["coeficiente"] for t in met["top_sensores"]]
    cores = ["#d64541" if c > 0 else "#2456a6" for c in coefs]
    ax2.barh(sensores[::-1], coefs[::-1], color=cores[::-1])
    ax2.axvline(0, color="black", lw=0.8)
    ax2.set_xlabel("Coeficiente da logística (por +1σ do sensor)")
    ax2.set_title("Sensores que mais pesam no alerta (interpretável)")
    fig.tight_layout()
    fig.savefig(RAIZ / "imagens/03_secom_captura_e_sensores.png")
    plt.close(fig)


def grafico_sensibilidade_limiar(df: pd.DataFrame) -> list[dict]:
    """Como precisão/recall/antecedência mudam com o limiar amarelo.

    Varre limiares candidatos repontuando a linha a cada um e devolve a
    tabela da varredura, além de gravar o gráfico. Serve para defender o
    ponto de operação adotado com o custo de alertar mais cedo ou mais tarde.
    """
    import alerta as A
    linhas = []
    # A varredura altera o limiar global do módulo; o valor original é
    # guardado e restaurado ao fim para não contaminar as etapas seguintes.
    original = A.LIMIAR_AMARELO
    for limiar in (40, 45, 50, 55, 60, 65):
        A.LIMIAR_AMARELO = float(limiar)
        p = pontuar_lotes(df)
        a = avaliar_alertas(p)
        linhas.append({"limiar_amarelo": limiar, "alertas": a["alertas"],
                       "precisao_mesmo_lote": a["precisao_mesmo_lote"],
                       "precisao_horizonte_3": a["precisao_horizonte_3_lotes"],
                       "recall": a["recall"],
                       "antecedencia_mediana": a["antecedencia_mediana_lotes"]})
    A.LIMIAR_AMARELO = original
    s = pd.DataFrame(linhas)
    fig, ax = plt.subplots(figsize=(7.5, 4.2))
    ax.plot(s["limiar_amarelo"], s["precisao_horizonte_3"] * 100, marker="o",
            label="Precisão (horizonte 3 lotes)")
    ax.plot(s["limiar_amarelo"], s["recall"] * 100, marker="s", label="Recall")
    ax.plot(s["limiar_amarelo"], s["precisao_mesmo_lote"] * 100, marker="^",
            label="Precisão (mesmo lote)")
    ax.axvline(50, color="gray", ls="--", lw=1)
    ax.annotate("limiar adotado: 50", xy=(50, 88), fontsize=9)
    ax.set_xlabel("Limiar amarelo do escore")
    ax.set_ylabel("%")
    ax.set_title("Sensibilidade ao limiar: alertar mais cedo custa precisão")
    ax.legend(fontsize=9)
    fig.tight_layout()
    fig.savefig(RAIZ / "imagens/04_sensibilidade_limiar.png")
    plt.close(fig)
    return linhas


def main() -> None:
    """Executa as duas frentes e grava gráficos, alertas e resultados.

    Sem argumentos: parâmetros são os padrões declarados do núcleo, para a
    execução ser idêntica a cada rodada sobre os mesmos dados.
    """
    (RAIZ / "imagens").mkdir(exist_ok=True)
    (RAIZ / "docs").mkdir(exist_ok=True)

    linha = pd.read_csv(RAIZ / "dados/linha_simulada.csv")
    pontuado = pontuar_lotes(linha)
    avaliacao = avaliar_alertas(pontuado)
    custo = custo_evitado(pontuado)
    # Colunas com '_' são a verdade plantada da simulação: ficam fora do
    # arquivo de alertas para o produto não carregar informação que a
    # ferramenta não teria em produção.
    pontuado.drop(columns=[c for c in pontuado.columns if c.startswith("_")]) \
        .to_csv(RAIZ / "dados/alertas_lotes.csv", index=False)
    grafico_linha(pontuado)
    grafico_custo(custo)
    sensibilidade = grafico_sensibilidade_limiar(linha)

    secom = pd.read_csv(RAIZ / "dados/secom.csv.gz", parse_dates=["timestamp"])
    _, met_secom = treinar_secom(secom)
    grafico_secom(met_secom)

    # Fonte única dos números citados: linha simulada e SECOM no mesmo
    # JSON, sem as chaves internas de avaliação (prefixo '_').
    resultados = {
        "linha_simulada_declarada": {
            "lotes": len(linha), "pecas_por_lote": 400,
            "avaliacao_alerta": avaliacao, "custo": custo,
            "sensibilidade_limiar": sensibilidade,
        },
        "secom_real_uci": {k: v for k, v in met_secom.items()
                           if not k.startswith("_")},
    }
    (RAIZ / "docs/resultados.json").write_text(
        json.dumps(resultados, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(resultados, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
