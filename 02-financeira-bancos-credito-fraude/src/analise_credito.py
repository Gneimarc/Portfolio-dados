#!/usr/bin/env python3
"""
Projeto 2 — Financeira/Bancos: risco de crédito (German Credit, UCI).

Pergunta de negócio: dado um pedido de crédito, qual a probabilidade de o
cliente ser mau pagador (inadimplente) e onde cortar (cutoff) para minimizar
o custo total dos erros?

Dados REAIS e públicos: Statlog German Credit (UCI Machine Learning
Repository), 1.000 clientes, 20 variáveis, alvo binário bom/mau pagador.
Download em dados/baixar_dados.py. Nenhum número aqui é sintético.

A própria UCI documenta a matriz de custo assimétrica clássica desta base:
classificar um mau pagador como bom (falso negativo, aprovar quem não paga)
custa 5x mais que classificar um bom como mau (falso positivo, recusar quem
pagaria). Usamos essa razão 5:1 traduzida para R$ ilustrativos.

Saídas: imagens/*.png, docs/resultados.json, dados/carteira_scored.csv
"""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (ConfusionMatrixDisplay, RocCurveDisplay,
                             accuracy_score, average_precision_score,
                             classification_report, confusion_matrix,
                             precision_recall_curve, roc_auc_score)
from sklearn.model_selection import StratifiedKFold, cross_val_predict, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.tree import DecisionTreeClassifier, export_text

RAIZ = Path(__file__).resolve().parent.parent
RNG = 42

# ---------------------------------------------------------------- dados
# Ordem e nomes das 21 colunas conforme a documentação oficial da UCI
# (german.doc). Os códigos A11, A34 etc. são categorias; traduzimos as
# principais para leitura, mantendo o código original no CSV processado.
COLUNAS = [
    "conta_corrente", "duracao_meses", "historico_credito", "finalidade",
    "valor_credito", "poupanca", "emprego_desde", "comprometimento_renda_pct",
    "estado_civil_sexo", "outros_garantidores", "residencia_desde_anos",
    "propriedades", "idade", "outros_parcelamentos", "moradia",
    "creditos_existentes", "emprego_tipo", "dependentes", "telefone",
    "trabalhador_estrangeiro", "alvo",
]
NUMERICAS = ["duracao_meses", "valor_credito", "comprometimento_renda_pct",
             "residencia_desde_anos", "idade", "creditos_existentes", "dependentes"]
CATEGORICAS = [c for c in COLUNAS if c not in NUMERICAS + ["alvo"]]

TRADUCAO_CONTA = {"A11": "< 0 DM", "A12": "0–200 DM", "A13": ">= 200 DM", "A14": "sem conta"}
TRADUCAO_HISTORICO = {
    "A30": "sem crédito/sem atraso", "A31": "todos pagos", "A32": "pagos até aqui",
    "A33": "atrasos no passado", "A34": "conta crítica/outros créditos",
}


def carregar() -> pd.DataFrame:
    bruto = RAIZ / "dados" / "german.data"
    df = pd.read_csv(bruto, sep=r"\s+", header=None, names=COLUNAS)
    # alvo UCI: 1 = bom pagador, 2 = mau pagador. Invertemos para o padrão
    # de risco: 1 = mau (evento que queremos detectar), 0 = bom.
    df["mau_pagador"] = (df["alvo"] == 2).astype(int)
    # variáveis derivadas com sentido bancário
    df["valor_por_mes"] = df["valor_credito"] / df["duracao_meses"]
    df["conta_corrente_txt"] = df["conta_corrente"].map(TRADUCAO_CONTA)
    df["historico_txt"] = df["historico_credito"].map(TRADUCAO_HISTORICO)
    return df


# ---------------------------------------------------------------- EDA
def eda(df: pd.DataFrame) -> dict:
    img = RAIZ / "imagens"
    taxa = df["mau_pagador"].mean()
    fig, axes = plt.subplots(1, 3, figsize=(13, 4))
    df["mau_pagador"].value_counts().sort_index().plot.bar(
        ax=axes[0], color=["#2e7d6b", "#c0392b"])
    axes[0].set_title(f"Bom (0) x mau (1) pagador\ntaxa de mau = {taxa:.1%}")
    axes[0].set_xlabel(""); axes[0].tick_params(rotation=0)
    for rotulo, grupo in df.groupby("mau_pagador"):
        axes[1].hist(grupo["valor_credito"], bins=25, alpha=0.6,
                     label=f"{'mau' if rotulo else 'bom'}")
    axes[1].set_title("Valor do crédito (DM)"); axes[1].legend(); axes[1].set_xlabel("DM")
    tab = (df.groupby("conta_corrente_txt")["mau_pagador"].mean()
             .reindex(["sem conta", ">= 200 DM", "0–200 DM", "< 0 DM"]))
    tab.plot.bar(ax=axes[2], color="#38618c")
    axes[2].set_title("Taxa de mau pagador\npor saldo em conta corrente")
    axes[2].set_ylabel("taxa"); axes[2].tick_params(rotation=20)
    fig.tight_layout(); fig.savefig(img / "01_eda.png", dpi=130); plt.close(fig)

    fig, axes = plt.subplots(1, 2, figsize=(11, 4))
    hist = df.groupby("historico_txt")["mau_pagador"].agg(["mean", "count"])
    hist["mean"].sort_values().plot.barh(ax=axes[0], color="#38618c")
    axes[0].set_title("Taxa de mau por histórico de crédito")
    df.boxplot(column="duracao_meses", by="mau_pagador", ax=axes[1])
    axes[1].set_title("Duração do crédito (meses) por classe"); axes[1].set_xlabel("mau pagador")
    fig.suptitle(""); fig.tight_layout()
    fig.savefig(img / "02_eda_historico_duracao.png", dpi=130); plt.close(fig)
    return {"n": len(df), "taxa_mau": round(float(taxa), 4),
            "valor_mediano_bom": float(df.query("mau_pagador==0")["valor_credito"].median()),
            "valor_mediano_mau": float(df.query("mau_pagador==1")["valor_credito"].median()),
            "taxa_mau_por_conta": {k: round(float(v), 4) for k, v in tab.items()},
            "taxa_mau_por_historico": {k: round(float(v), 4) for k, v in hist["mean"].items()}}


# ---------------------------------------------------------------- modelos
def pipeline(modelo) -> Pipeline:
    pre = ColumnTransformer([
        ("num", Pipeline([("imp", SimpleImputer(strategy="median")),
                          ("esc", StandardScaler())]), NUMERICAS + ["valor_por_mes"]),
        ("cat", Pipeline([("imp", SimpleImputer(strategy="most_frequent")),
                          ("oh", OneHotEncoder(handle_unknown="ignore"))]), CATEGORICAS),
    ])
    return Pipeline([("pre", pre), ("modelo", modelo)])


def avaliar(nome, modelo, Xtr, Xte, ytr, yte) -> dict:
    modelo.fit(Xtr, ytr)
    proba = modelo.predict_proba(Xte)[:, 1]
    pred = (proba >= 0.5).astype(int)
    return {"modelo": nome, "proba": proba,
            "acuracia": round(float(accuracy_score(yte, pred)), 4),
            "auc_roc": round(float(roc_auc_score(yte, proba)), 4),
            "auc_pr": round(float(average_precision_score(yte, proba)), 4),
            "relatorio": classification_report(yte, pred, digits=3,
                                               target_names=["bom", "mau"])}


def custo_total(y, pred, custo_fn=5.0, custo_fp=1.0) -> float:
    """Matriz de custo UCI: aprovar mau (FN) custa 5; recusar bom (FP) custa 1."""
    tn, fp, fn, tp = confusion_matrix(y, pred).ravel()
    return float(fn * custo_fn + fp * custo_fp)


def main() -> None:
    df = carregar()
    df.to_csv(RAIZ / "dados" / "german_credit_processado.csv", index=False)
    resumo = {"eda": eda(df)}

    X = df[NUMERICAS + CATEGORICAS + ["valor_por_mes"]]
    y = df["mau_pagador"]
    Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=0.30,
                                          stratify=y, random_state=RNG)
    logistica = pipeline(LogisticRegression(max_iter=1000, class_weight="balanced"))
    arvore = pipeline(DecisionTreeClassifier(max_depth=4, min_samples_leaf=30,
                                             class_weight="balanced", random_state=RNG))
    res_log = avaliar("Regressão logística", logistica, Xtr, Xte, ytr, yte)
    res_arv = avaliar("Árvore de decisão (prof. 4)", arvore, Xtr, Xte, ytr, yte)
    resumo["teste"] = {r["modelo"]: {k: v for k, v in r.items() if k != "proba"}
                       for r in (res_log, res_arv)}

    # validação cruzada estratificada (5 dobras) da logística: AUC fora da amostra
    cv = StratifiedKFold(5, shuffle=True, random_state=RNG)
    proba_cv = cross_val_predict(
        pipeline(LogisticRegression(max_iter=1000, class_weight="balanced")),
        X, y, cv=cv, method="predict_proba")[:, 1]
    resumo["cv_logistica_auc"] = round(float(roc_auc_score(y, proba_cv)), 4)

    # coeficientes interpretáveis da logística
    nomes = logistica.named_steps["pre"].get_feature_names_out()
    coefs = pd.Series(logistica.named_steps["modelo"].coef_[0], index=nomes)
    resumo["maiores_coeficientes_risco"] = {
        k: round(float(v), 3) for k, v in coefs.sort_values(ascending=False).head(8).items()}
    resumo["menores_coeficientes_risco"] = {
        k: round(float(v), 3) for k, v in coefs.sort_values().head(8).items()}
    (RAIZ / "docs" / "arvore_regras.txt").write_text(
        export_text(arvore.named_steps["modelo"],
                    feature_names=list(arvore.named_steps["pre"].get_feature_names_out()),
                    max_depth=3), encoding="utf-8")

    # ---- cutoff ótimo pelo custo 5:1 (no teste) e tradução para R$
    proba = res_log["proba"]
    cortes = np.arange(0.05, 0.96, 0.01)
    custos = [custo_total(yte, (proba >= c).astype(int)) for c in cortes]
    i = int(np.argmin(custos)); corte_otimo = float(cortes[i])
    pred_otimo = (proba >= corte_otimo).astype(int)
    tn, fp, fn, tp = confusion_matrix(yte, pred_otimo).ravel()
    # tradução ilustrativa: ticket médio da carteira ~ valor mediano; perda
    # esperada ao aprovar mau = 50% do valor; margem perdida ao recusar bom
    # = 10% do valor. Razão 5:1 preservada.
    ticket = float(df["valor_credito"].median())
    resumo["cutoff"] = {
        "corte_otimo_prob_mau": round(corte_otimo, 2),
        "custo_unidades_teste": custos[i],
        "custo_corte_050": custo_total(yte, (proba >= 0.5).astype(int)),
        "matriz_no_corte_otimo": {"TN_bom_aprovado": int(tn), "FP_bom_recusado": int(fp),
                                  "FN_mau_aprovado": int(fn), "TP_mau_recusado": int(tp)},
        "ticket_mediano_DM": ticket,
        "perda_ilustrativa_por_FN_R$": round(0.50 * ticket, 2),
        "margem_perdida_por_FP_R$": round(0.10 * ticket, 2),
        "custo_total_ilustrativo_R$_teste": round(fn * 0.50 * ticket + fp * 0.10 * ticket, 2),
    }

    fig, axes = plt.subplots(1, 3, figsize=(14, 4.2))
    RocCurveDisplay.from_predictions(yte, proba, ax=axes[0], name="Logística")
    RocCurveDisplay.from_predictions(yte, res_arv["proba"], ax=axes[0], name="Árvore")
    axes[0].set_title("Curva ROC (teste)")
    prec, rec, _ = precision_recall_curve(yte, proba)
    axes[1].plot(rec, prec, color="#38618c"); axes[1].set_xlabel("Recall (mau)")
    axes[1].set_ylabel("Precisão (mau)"); axes[1].set_title("Precisão x Recall — logística")
    axes[1].grid(alpha=0.3)
    axes[2].plot(cortes, custos, color="#c0392b")
    axes[2].axvline(corte_otimo, ls="--", color="gray")
    axes[2].set_xlabel("Cutoff de probabilidade de mau"); axes[2].set_ylabel("Custo (unidades 5:1)")
    axes[2].set_title(f"Custo total x cutoff\nótimo = {corte_otimo:.2f}"); axes[2].grid(alpha=0.3)
    fig.tight_layout(); fig.savefig(RAIZ / "imagens" / "03_roc_pr_custo.png", dpi=130)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(5, 4))
    ConfusionMatrixDisplay(confusion_matrix(yte, pred_otimo),
                           display_labels=["bom", "mau"]).plot(ax=ax, cmap="Blues")
    ax.set_title(f"Matriz de confusão — logística, cutoff {corte_otimo:.2f}")
    fig.tight_layout(); fig.savefig(RAIZ / "imagens" / "04_matriz_confusao.png", dpi=130)
    plt.close(fig)

    # ---- score e faixas de risco em toda a carteira (prob. via CV, honesta)
    df["prob_mau_cv"] = proba_cv
    df["score_0_1000"] = (1000 * (1 - df["prob_mau_cv"])).round().astype(int)
    df["faixa_risco"] = pd.cut(df["prob_mau_cv"], [0, 0.15, 0.30, 0.50, 1.0],
                               labels=["A baixo", "B médio", "C alto", "D muito alto"],
                               include_lowest=True)
    faixas = df.groupby("faixa_risco", observed=True).agg(
        clientes=("mau_pagador", "size"), taxa_mau_real=("mau_pagador", "mean"),
        valor_total=("valor_credito", "sum")).round(4)
    resumo["faixas_risco"] = faixas.reset_index().to_dict("records")
    df.to_csv(RAIZ / "dados" / "carteira_scored.csv", index=False)

    fig, ax = plt.subplots(figsize=(7, 4))
    faixas["taxa_mau_real"].plot.bar(ax=ax, color="#38618c")
    ax.set_ylabel("taxa real de mau pagador"); ax.set_xlabel("faixa de risco (prob. prevista)")
    ax.set_title("Calibração por faixa: risco previsto x inadimplência real")
    fig.tight_layout(); fig.savefig(RAIZ / "imagens" / "05_faixas_risco.png", dpi=130)
    plt.close(fig)

    (RAIZ / "docs" / "resultados.json").write_text(
        json.dumps(resumo, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(resumo, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
