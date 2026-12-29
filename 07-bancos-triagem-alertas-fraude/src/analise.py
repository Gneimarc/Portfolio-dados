"""Pipeline completo: base real -> alertas -> fila priorizada -> resultados.

Objetivo
--------
Executar o experimento de ponta a ponta e materializar todos os números e
gráficos do projeto a partir da base pública, de forma reproduzível com um
único comando.

Desenho do experimento (pensado para imitar a operação, não um concurso de ML):

1. **Divisão temporal**: os primeiros 70% do tempo treinam o modelo; os 30%
   finais são o "período de operação" avaliado. Nada do futuro vaza para o
   treino (padronização e limiar são calculados só no treino).
2. **Geração de alertas**: o antifraude existente é simulado por um limiar
   sensível sobre o score, escolhido no treino para capturar 90% das fraudes.
   É assim que sistemas reais são calibrados (recall primeiro) — e é isso que
   inunda a fila de falsos positivos.
3. **Triagem**: dentro da fila de alertas do período de teste, ordenamos por
   perda esperada = P(fraude) x valor, sugerimos ação pelo menor custo
   esperado e medimos o ganho contra fila cronológica (FIFO), só-probabilidade,
   só-valor e aleatória (valor esperado exato).

Entradas:
    'dados/brutos/creditcard.csv' ou 'dados/brutos/creditcard.arff',
    baixados antes por 'dados/baixar_dados.py' (base pública ULB/Worldline).

Saídas:
    'dados/alertas_priorizados.csv'  fila do período de teste, já priorizada
    'docs/resultados.json'           todos os números citados no 'README.md'
    'imagens/*.png'                  gráficos do 'README.md'

Uso:
    'python dados/baixar_dados.py'   # uma vez (~143 MB, fora do git)
    'python src/analise.py'
"""

from __future__ import annotations

import json
import pathlib
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

# Import do núcleo por caminho relativo ao arquivo: o pipeline roda da raiz
# do projeto sem exigir instalação do pacote nem ajuste de PYTHONPATH.
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from triagem import (  # noqa: E402
    RegressaoLogistica,
    auc_pr,
    auc_roc,
    comparar_estrategias,
    curva_captura,
    limiar_para_recall,
    ordenar_por_estrategia,
    priorizar,
)

# Raiz do projeto derivada da posição deste arquivo, para os caminhos de
# entrada e saída não dependerem do diretório de onde o comando é chamado.
RAIZ = pathlib.Path(__file__).resolve().parent.parent
RECALL_ALVO_ALERTAS = 0.90
FRACAO_TREINO = 0.70

# Paleta clara azul/verde (identidade visual do portfólio).
AZUL, VERDE, CINZA, VERMELHO = "#1f6f9f", "#1a9e7a", "#8a94a6", "#c0392b"


def carregar_base() -> pd.DataFrame:
    """Lê a base bruta e devolve as transações ordenadas no tempo.

    Aceita 'creditcard.csv' (Kaggle/Hugging Face) ou 'creditcard.arff'
    (OpenML), o que estiver presente em 'dados/brutos/'. A ordenação por
    'Time' é pré-condição da divisão temporal feita em 'main'.
    """
    arff = RAIZ / "dados" / "brutos" / "creditcard.arff"
    csv = RAIZ / "dados" / "brutos" / "creditcard.csv"
    if csv.exists():
        base = pd.read_csv(csv)
    elif arff.exists():
        # ARFF: cabeçalho @attribute ... depois @data com linhas CSV.
        with open(arff, encoding="utf-8", errors="ignore") as arq:
            linhas = arq.readlines()
        inicio = next(i for i, l in enumerate(linhas) if l.strip().lower() == "@data")
        colunas = [
            l.split()[1] for l in linhas[:inicio] if l.lower().startswith("@attribute")
        ]
        from io import StringIO

        base = pd.read_csv(StringIO("".join(linhas[inicio + 1:])), header=None,
                           names=colunas)
    else:
        raise FileNotFoundError(
            "Base não encontrada. Rode antes: python dados/baixar_dados.py"
        )
    # Normaliza o rótulo: OpenML traz 'Class' como texto com aspas; Kaggle,
    # como inteiro. Sem isso, soma e comparação do rótulo quebram em silêncio.
    base["Class"] = base["Class"].astype(str).str.strip("'").astype(int)
    return base.sort_values("Time").reset_index(drop=True)


def preparar_variaveis(base: pd.DataFrame) -> pd.DataFrame:
    """Monta a matriz de variáveis: V1..V28 (PCA da fonte) + log do valor.

    'Time' fica fora do modelo: é o relógio da fila, não um sinal de fraude
    generalizável. O log comprime a cauda longa de 'Amount' para o valor
    não dominar a regressão só pela escala.
    """
    X = base[[f"V{i}" for i in range(1, 29)]].copy()
    X["log_valor"] = np.log1p(base["Amount"])
    return X


def grafico_curva_captura(alertas: pd.DataFrame, caminho: pathlib.Path) -> None:
    """Gráfico da curva de captura em valor e em casos, por estratégia.

    A diagonal pontilhada é a referência aleatória (esperado exato): curva
    acima dela captura fraude mais cedo que revisar ao acaso.
    """
    fig, eixos = plt.subplots(1, 2, figsize=(11, 4.2), sharex=True)
    cores = {
        "priorizada (perda esperada)": (AZUL, "-"),
        "só probabilidade": (VERDE, "--"),
        "cronológica (FIFO)": (VERMELHO, "-"),
    }
    for nome, (cor, estilo) in cores.items():
        curva = curva_captura(ordenar_por_estrategia(alertas, nome))
        eixos[0].plot(curva["alertas_revisados"], 100 * curva["pct_valor_fraude"],
                      color=cor, ls=estilo, lw=2, label=nome)
        eixos[1].plot(curva["alertas_revisados"], 100 * curva["pct_fraudes"],
                      color=cor, ls=estilo, lw=2, label=nome)
    for eixo, titulo in zip(eixos, ["% do valor fraudado capturado",
                                    "% das fraudes (casos) capturadas"]):
        eixo.plot([0, len(alertas)], [0, 100], color=CINZA, lw=1, ls=":",
                  label="aleatória (esperado)")
        eixo.axhline(80, color=CINZA, lw=0.8, alpha=0.6)
        eixo.axhline(90, color=CINZA, lw=0.8, alpha=0.6)
        eixo.set_xlabel("Alertas revisados (na ordem da fila)")
        eixo.set_title(titulo, fontsize=10)
        eixo.grid(alpha=0.25)
    eixos[0].set_ylabel("% capturado")
    eixos[0].legend(fontsize=8, loc="lower right")
    fig.suptitle("Curva de captura: revisar na ordem certa captura a fraude cedo",
                 fontsize=11, fontweight="bold")
    fig.tight_layout()
    fig.savefig(caminho, dpi=150)
    plt.close(fig)


def grafico_falsos_positivos(comparacao: dict, caminho: pathlib.Path) -> None:
    """Gráfico de falsos positivos revisados por capacidade de revisão.

    Traduz a comparação de filas para a unidade que a operação sente:
    tempo de analista gasto com alerta legítimo.
    """
    capacidades = [50, 100, 200, 500]
    estrategias = ["priorizada (perda esperada)", "cronológica (FIFO)",
                   "aleatória (esperado)"]
    cores = [AZUL, VERMELHO, CINZA]
    fig, eixo = plt.subplots(figsize=(8.5, 4.2))
    largura = 0.25
    for i, (nome, cor) in enumerate(zip(estrategias, cores)):
        fps = [comparacao["estrategias"][nome]["por_capacidade"][str(c)]
               ["falsos_positivos_revisados"] for c in capacidades]
        posicoes = np.arange(len(capacidades)) + (i - 1) * largura
        barras = eixo.bar(posicoes, fps, largura, color=cor, label=nome)
        for barra, fp in zip(barras, fps):
            eixo.text(barra.get_x() + barra.get_width() / 2, fp + 6,
                      f"{fp:.0f}", ha="center", fontsize=8)
    eixo.set_xticks(range(len(capacidades)))
    eixo.set_xticklabels([f"revisar {c}" for c in capacidades])
    eixo.set_ylabel("Falsos positivos revisados (tempo gasto à toa)")
    eixo.set_title("Falsos positivos que o analista é obrigado a revisar",
                   fontsize=11, fontweight="bold")
    eixo.legend(fontsize=8)
    eixo.grid(axis="y", alpha=0.25)
    fig.tight_layout()
    fig.savefig(caminho, dpi=150)
    plt.close(fig)


def grafico_acoes(fila: pd.DataFrame, caminho: pathlib.Path) -> None:
    """Gráfico de alertas e de fraudes reais por ação sugerida.

    O painel da direita usa o desfecho conhecido só para avaliação: mostra
    se a regra de menor custo concentra a fraude em bloquear/revisar e
    deixa liberar quase só com legítimos.
    """
    ordem = ["bloquear", "revisar", "liberar"]
    cores = {"bloquear": VERMELHO, "revisar": AZUL, "liberar": VERDE}
    contagem = fila["acao_sugerida"].value_counts()
    fraude_por_acao = fila.groupby("acao_sugerida")["fraude"].sum()
    fig, eixos = plt.subplots(1, 2, figsize=(10, 4.2))
    eixos[0].bar(ordem, [contagem.get(a, 0) for a in ordem],
                 color=[cores[a] for a in ordem])
    eixos[0].set_title("Alertas por ação sugerida", fontsize=10)
    eixos[0].set_ylabel("Alertas")
    for i, acao in enumerate(ordem):
        eixos[0].text(i, contagem.get(acao, 0), f" {contagem.get(acao, 0)}",
                      ha="center", va="bottom", fontsize=9)
    eixos[1].bar(ordem, [fraude_por_acao.get(a, 0) for a in ordem],
                 color=[cores[a] for a in ordem])
    eixos[1].set_title("Fraudes reais dentro de cada ação (desfecho)", fontsize=10)
    eixos[1].set_ylabel("Fraudes")
    for i, acao in enumerate(ordem):
        eixos[1].text(i, fraude_por_acao.get(acao, 0),
                      f" {int(fraude_por_acao.get(acao, 0))}",
                      ha="center", va="bottom", fontsize=9)
    for eixo in eixos:
        eixo.grid(axis="y", alpha=0.25)
    fig.suptitle("Ação pelo menor custo esperado separa o urgente do ruído",
                 fontsize=11, fontweight="bold")
    fig.tight_layout()
    fig.savefig(caminho, dpi=150)
    plt.close(fig)


def grafico_precisao_topo(alertas: pd.DataFrame, caminho: pathlib.Path) -> None:
    """Gráfico da precisão@k do topo da fila, por estratégia.

    A linha da taxa base é o piso de referência: precisão@k perto dela
    significa topo de fila sem concentração de fraude.
    """
    ks = np.arange(10, min(1001, len(alertas) + 1), 10)
    fig, eixo = plt.subplots(figsize=(8.5, 4.2))
    for nome, cor, estilo in [("priorizada (perda esperada)", AZUL, "-"),
                              ("só probabilidade", VERDE, "--"),
                              ("cronológica (FIFO)", VERMELHO, "-")]:
        ordenados = ordenar_por_estrategia(alertas, nome)
        precisao = [ordenados.head(k)["fraude"].mean() * 100 for k in ks]
        eixo.plot(ks, precisao, color=cor, ls=estilo, lw=2, label=nome)
    taxa_base = alertas["fraude"].mean() * 100
    eixo.axhline(taxa_base, color=CINZA, ls=":", lw=1.2,
                 label=f"taxa base da fila ({taxa_base:.1f}% são fraude)")
    eixo.set_xlabel("Topo da fila revisado (k alertas)")
    eixo.set_ylabel("Precisão no topo (% que é fraude de verdade)")
    eixo.set_title("Precisão@k: quanto do topo da fila é fraude real",
                   fontsize=11, fontweight="bold")
    eixo.legend(fontsize=8)
    eixo.grid(alpha=0.25)
    fig.tight_layout()
    fig.savefig(caminho, dpi=150)
    plt.close(fig)


def main() -> None:
    """Executa o pipeline e grava fila, resultados e gráficos.

    Sem argumentos: parâmetros do experimento são as constantes do módulo
    (fração de treino e recall alvo da geração de alertas), para a execução
    ser idêntica a cada rodada sobre a mesma base.
    """
    base = carregar_base()
    n, n_fraude = len(base), int(base["Class"].sum())
    print(f"Base: {n:,} transações, {n_fraude} fraudes ({n_fraude / n:.3%})")

    # Divisão temporal: treina no passado, avalia no futuro. Divisão
    # aleatória vazaria o futuro para o treino e inflaria as métricas.
    corte = int(FRACAO_TREINO * n)
    treino, teste = base.iloc[:corte], base.iloc[corte:]
    X_treino, X_teste = preparar_variaveis(treino), preparar_variaveis(teste)
    modelo = RegressaoLogistica(l2=1.0).fit(X_treino, treino["Class"].to_numpy())
    p_treino = modelo.predict_proba(X_treino)
    p_teste = modelo.predict_proba(X_teste)

    # O antifraude existente: limiar sensível escolhido no treino para o
    # recall alvo de geração de alertas (RECALL_ALVO_ALERTAS) e aplicado,
    # sem reajuste, ao período de teste.
    limiar = limiar_para_recall(treino["Class"].to_numpy(), p_treino, RECALL_ALVO_ALERTAS)
    mascara_alerta = p_teste >= limiar
    alertas = pd.DataFrame(
        {
            "tempo": teste["Time"].to_numpy()[mascara_alerta],
            "valor": teste["Amount"].to_numpy()[mascara_alerta],
            "p_fraude": p_teste[mascara_alerta],
            "fraude": teste["Class"].to_numpy()[mascara_alerta],  # só p/ avaliação
        }
    )
    # Sinais (V1..V28) dos alertas, para a justificativa por contribuição.
    sinais = teste[[f"V{i}" for i in range(1, 29)]].to_numpy()[mascara_alerta]
    for i in range(28):
        alertas[f"V{i + 1}"] = sinais[:, i]
    alertas["log_valor"] = np.log1p(alertas["valor"])

    fila = priorizar(alertas)
    # Top sinais de cada alerta (contribuição ao log-odds), texto auditável.
    top_sinais = []
    for _, alerta in fila.iterrows():
        contrib = modelo.contribuicoes(alerta)
        top_sinais.append(
            "; ".join(f"{nome} {valor:+.2f}" for nome, valor in contrib.head(3).items())
        )
    fila["sinais_principais"] = top_sinais

    # Comparação das estratégias de fila sobre os mesmos alertas: é a
    # evidência do ganho de priorizar, isolada do desempenho do modelo.
    comparacao = comparar_estrategias(fila)
    acoes = fila["acao_sugerida"].value_counts().to_dict()
    fraudes_por_acao = fila.groupby("acao_sugerida")["fraude"].sum().to_dict()
    valor_por_acao = (
        fila.assign(vf=fila["fraude"] * fila["valor"])
        .groupby("acao_sugerida")["vf"].sum().to_dict()
    )

    # Calibração no teste: P prevista média x taxa real de fraude por faixa.
    # (Avaliação honesta do score: ele ordena bem; a probabilidade absoluta
    # é aproximada, sobretudo nas faixas intermediárias.)
    calibracao = []
    faixas = [(0, 0.001), (0.001, 0.01), (0.01, 0.05), (0.05, 0.2),
              (0.2, 0.5), (0.5, 0.8), (0.8, 1.0)]
    y_teste = teste["Class"].to_numpy()
    for minimo, maximo in faixas:
        dentro = (p_teste > minimo) & (p_teste <= maximo)
        if dentro.sum():
            calibracao.append(
                {
                    "faixa_p": f"({minimo}, {maximo}]",
                    "n": int(dentro.sum()),
                    "p_medio": float(p_teste[dentro].mean()),
                    "taxa_real_fraude": float(y_teste[dentro].mean()),
                }
            )

    resultados = {
        "base": {
            "fonte": "ULB/Worldline (Kaggle mlg-ulb/creditcardfraud; espelhos OpenML 1597 e Hugging Face)",
            "transacoes": n,
            "fraudes": n_fraude,
            "taxa_fraude": n_fraude / n,
            "treino_transacoes": len(treino),
            "treino_fraudes": int(treino["Class"].sum()),
            "teste_transacoes": len(teste),
            "teste_fraudes": int(teste["Class"].sum()),
            "divisao": "temporal 70/30",
        },
        "modelo": {
            "tipo": "regressão logística (NumPy/IRLS, L2=1,0), V1-V28 + log(valor)",
            "auc_roc_teste": auc_roc(teste["Class"].to_numpy(), p_teste),
            "auc_pr_teste": auc_pr(teste["Class"].to_numpy(), p_teste),
            "coeficientes": {
                nome: float(c) for nome, c in zip(modelo.nomes_, modelo.coef_)
            },
            "intercepto": modelo.intercepto_,
            "calibracao_teste": calibracao,
        },
        "geracao_alertas": {
            "recall_alvo_treino": RECALL_ALVO_ALERTAS,
            "limiar_score": limiar,
            "alertas_teste": len(fila),
            "taxa_alerta_teste": len(fila) / len(teste),
            "fraudes_na_fila": int(fila["fraude"].sum()),
            "recall_realizado_teste": float(fila["fraude"].sum() / teste["Class"].sum()),
            "falsos_positivos_na_fila": int((fila["fraude"] == 0).sum()),
            "pct_fila_falso_positivo": float((fila["fraude"] == 0).mean()),
            "valor_fraude_na_fila": float((fila["fraude"] * fila["valor"]).sum()),
            "valor_fraude_total_teste": float(
                (teste["Class"] * teste["Amount"]).sum()
            ),
        },
        "acoes_sugeridas": {
            acao: {
                "alertas": int(acoes.get(acao, 0)),
                "fraudes_reais": int(fraudes_por_acao.get(acao, 0)),
                "valor_fraude_real": float(valor_por_acao.get(acao, 0.0)),
            }
            for acao in ["bloquear", "revisar", "liberar"]
        },
        "comparacao_filas": comparacao,
        "premissas_custo": {
            "custo_revisao": 15.0,
            "custo_friccao": 60.0,
            "multiplicador_perda": 1.0,
            "unidade": "unidade monetária original da base (Amount)",
        },
    }

    # Gravação das saídas: fila priorizada (insumo da CLI e do app),
    # resultados em JSON (fonte única dos números citados) e gráficos.
    (RAIZ / "dados").mkdir(exist_ok=True)
    (RAIZ / "docs").mkdir(exist_ok=True)
    (RAIZ / "imagens").mkdir(exist_ok=True)
    colunas_saida = [
        "posicao_fila", "tempo", "valor", "p_fraude", "perda_esperada",
        "acao_sugerida", "justificativa", "sinais_principais", "fraude",
    ] + [f"V{i}" for i in range(1, 29)] + ["log_valor"]
    fila[colunas_saida].to_csv(RAIZ / "dados" / "alertas_priorizados.csv", index=False)
    with open(RAIZ / "docs" / "resultados.json", "w", encoding="utf-8") as arq:
        json.dump(resultados, arq, ensure_ascii=False, indent=2)

    grafico_curva_captura(fila, RAIZ / "imagens" / "01_curva_captura.png")
    grafico_falsos_positivos(comparacao, RAIZ / "imagens" / "02_falsos_positivos.png")
    grafico_acoes(fila, RAIZ / "imagens" / "03_acoes_sugeridas.png")
    grafico_precisao_topo(fila, RAIZ / "imagens" / "04_precisao_topo.png")

    # Resumo no terminal para conferência rápida da rodada, sem abrir o JSON.
    g = resultados["geracao_alertas"]
    print(f"AUC-ROC teste: {resultados['modelo']['auc_roc_teste']:.4f} | "
          f"AUC-PR: {resultados['modelo']['auc_pr_teste']:.4f}")
    print(f"Alertas no teste: {g['alertas_teste']:,} "
          f"({g['pct_fila_falso_positivo']:.1%} falso positivo), "
          f"recall realizado {g['recall_realizado_teste']:.1%}")
    for nome, dados in comparacao["estrategias"].items():
        print(f"  {nome}: alertas p/ 80% do valor = "
              f"{dados['alertas_para_capturar_valor']['80%']}, "
              f"p/ 90% = {dados['alertas_para_capturar_valor']['90%']}")
    print(f"Ações: {acoes}")
    print("Saídas: dados/alertas_priorizados.csv, docs/resultados.json, imagens/")


if __name__ == "__main__":
    main()
