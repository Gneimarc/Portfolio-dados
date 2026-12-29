#!/usr/bin/env python3
"""
Projeto 2 — Financeira/Bancos: risco de crédito (German Credit, UCI).

Objetivo:
    Estimar, para cada pedido de crédito, a probabilidade de o cliente ser
    mau pagador (inadimplente) e definir onde cortar (cutoff) para
    minimizar o custo total dos erros de aprovação e de recusa.

Pergunta de negócio: dado um pedido de crédito, qual a probabilidade de o
cliente ser mau pagador e qual cutoff minimiza o custo total dos erros?

Entradas:
    'dados/german.data', obtido por 'dados/baixar_dados.py'. Dados reais e
    públicos: Statlog German Credit (UCI Machine Learning Repository),
    1.000 clientes, 20 variáveis, alvo binário bom/mau pagador. Nenhum
    número deste projeto é sintético.

Saídas:
    - 'dados/german_credit_processado.csv' (base com colunas nomeadas e
      variáveis derivadas, para auditoria);
    - 'dados/carteira_scored.csv' (carteira com probabilidade prevista,
      score de 0 a 1.000 e faixa de risco; entrada das consultas de
      'sql/01_monitoramento_carteira.sql');
    - 'docs/resultados.json' (EDA, métricas, cutoff e faixas de risco);
    - 'docs/arvore_regras.txt' (regras da árvore de decisão em texto);
    - 'imagens/01_eda.png', 'imagens/02_eda_historico_duracao.png',
      'imagens/03_roc_pr_custo.png', 'imagens/04_matriz_confusao.png' e
      'imagens/05_faixas_risco.png'.

Decisão central de custo: a própria UCI documenta a matriz assimétrica
clássica desta base — classificar um mau pagador como bom (falso negativo,
aprovar quem não paga) custa 5x mais que classificar um bom como mau
(falso positivo, recusar quem pagaria). O cutoff é escolhido por essa
razão 5:1, também traduzida para valores monetários ilustrativos, e não
pelo corte padrão de 0,50 nem pela acurácia.

Execução: 'python3 src/analise_credito.py', após 'dados/baixar_dados.py'.
"""
import json
from pathlib import Path

import matplotlib
# Backend Agg antes de importar o pyplot: os gráficos são gravados em
# arquivo sem exigir interface gráfica.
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

# Raiz ancorada neste arquivo: entradas e saídas não dependem da pasta de
# trabalho de onde o comando é disparado.
RAIZ = Path(__file__).resolve().parent.parent
# Semente única para divisão treino/teste, validação cruzada e árvore:
# mesma entrada gera os mesmos números em qualquer máquina.
RNG = 42

# ---------------------------------------------------------------- dados
# Ordem e nomes das 21 colunas conforme a documentação oficial da UCI
# ('german.doc'), pois o arquivo bruto não tem cabeçalho. Os códigos A11,
# A34 etc. são categorias; as principais ganham tradução para leitura,
# mantendo o código original no CSV processado para rastreabilidade.
COLUNAS = [
    "conta_corrente", "duracao_meses", "historico_credito", "finalidade",
    "valor_credito", "poupanca", "emprego_desde", "comprometimento_renda_pct",
    "estado_civil_sexo", "outros_garantidores", "residencia_desde_anos",
    "propriedades", "idade", "outros_parcelamentos", "moradia",
    "creditos_existentes", "emprego_tipo", "dependentes", "telefone",
    "trabalhador_estrangeiro", "alvo",
]
# Separação explícita de tipos: é ela que decide qual pré-processamento
# cada variável recebe no pipeline (escala para numéricas, one-hot para
# categóricas), sem inferência automática sobre códigos como A11.
NUMERICAS = ["duracao_meses", "valor_credito", "comprometimento_renda_pct",
             "residencia_desde_anos", "idade", "creditos_existentes", "dependentes"]
# Categóricas por exclusão (tudo que não é numérica nem alvo): nenhuma
# variável nova da lista de colunas fica fora do modelo por esquecimento.
CATEGORICAS = [c for c in COLUNAS if c not in NUMERICAS + ["alvo"]]

# Traduções apenas de exibição e de EDA: o modelo consome os códigos
# originais, e a tradução nunca sobrescreve a variável da fonte.
TRADUCAO_CONTA = {"A11": "< 0 DM", "A12": "0–200 DM", "A13": ">= 200 DM", "A14": "sem conta"}
TRADUCAO_HISTORICO = {
    "A30": "sem crédito/sem atraso", "A31": "todos pagos", "A32": "pagos até aqui",
    "A33": "atrasos no passado", "A34": "conta crítica/outros créditos",
}


def carregar() -> pd.DataFrame:
    """Lê 'dados/german.data' e devolve a base nomeada e derivada.

    Atribui os nomes oficiais das colunas, cria o alvo no padrão de
    risco (1 = mau pagador), a variável valor_por_mes e as traduções de
    leitura de conta corrente e histórico. Não grava arquivo: a gravação
    do CSV processado é responsabilidade de main().
    """
    bruto = RAIZ / "dados" / "german.data"
    # Separador por expressão regular de espaços: o arquivo da UCI é
    # delimitado por espaços variáveis e não tem linha de cabeçalho.
    df = pd.read_csv(bruto, sep=r"\s+", header=None, names=COLUNAS)
    # alvo UCI: 1 = bom pagador, 2 = mau pagador. Invertemos para o padrão
    # de risco: 1 = mau (evento que queremos detectar), 0 = bom.
    df["mau_pagador"] = (df["alvo"] == 2).astype(int)
    # Variáveis derivadas com sentido bancário: valor_por_mes mede a
    # intensidade mensal do compromisso (valor alto em prazo curto pesa
    # mais no orçamento que o mesmo valor diluído); os campos _txt são
    # só para leitura nos gráficos, sem entrar no modelo.
    df["valor_por_mes"] = df["valor_credito"] / df["duracao_meses"]
    df["conta_corrente_txt"] = df["conta_corrente"].map(TRADUCAO_CONTA)
    df["historico_txt"] = df["historico_credito"].map(TRADUCAO_HISTORICO)
    return df


# ---------------------------------------------------------------- EDA
def eda(df: pd.DataFrame) -> dict:
    """Explora a base, grava os 2 gráficos de EDA e devolve o resumo.

    O resumo traz tamanho da base, taxa de mau pagador, valores medianos
    por classe e taxas de mau por conta corrente e por histórico — os
    números que sustentam a leitura de risco antes da modelagem.
    """
    img = RAIZ / "imagens"
    # Taxa base de mau pagador: é a referência contra a qual qualquer
    # modelo precisa melhorar; sem ela, acurácia não diz nada.
    taxa = df["mau_pagador"].mean()
    # Painel 1: distribuição das classes (desbalanceamento), valor do
    # crédito sobreposto por classe e taxa de mau por saldo em conta.
    fig, axes = plt.subplots(1, 3, figsize=(13, 4))
    df["mau_pagador"].value_counts().sort_index().plot.bar(
        ax=axes[0], color=["#2e7d6b", "#c0392b"])
    axes[0].set_title(f"Bom (0) x mau (1) pagador\ntaxa de mau = {taxa:.1%}")
    axes[0].set_xlabel(""); axes[0].tick_params(rotation=0)
    for rotulo, grupo in df.groupby("mau_pagador"):
        axes[1].hist(grupo["valor_credito"], bins=25, alpha=0.6,
                     label=f"{'mau' if rotulo else 'bom'}")
    axes[1].set_title("Valor do crédito (DM)"); axes[1].legend(); axes[1].set_xlabel("DM")
    # Ordem do saldo (sem conta, alto, médio, negativo) em vez de ordem
    # alfabética: o gradiente de risco fica legível da esquerda para a
    # direita.
    tab = (df.groupby("conta_corrente_txt")["mau_pagador"].mean()
             .reindex(["sem conta", ">= 200 DM", "0–200 DM", "< 0 DM"]))
    tab.plot.bar(ax=axes[2], color="#38618c")
    axes[2].set_title("Taxa de mau pagador\npor saldo em conta corrente")
    axes[2].set_ylabel("taxa"); axes[2].tick_params(rotation=20)
    fig.tight_layout(); fig.savefig(img / "01_eda.png", dpi=130); plt.close(fig)

    # Painel 2: histórico de crédito ordenado pela taxa de mau e duração
    # por classe em boxplot, que mostra mediana e dispersão sem ser
    # dominado por valores extremos.
    fig, axes = plt.subplots(1, 2, figsize=(11, 4))
    hist = df.groupby("historico_txt")["mau_pagador"].agg(["mean", "count"])
    hist["mean"].sort_values().plot.barh(ax=axes[0], color="#38618c")
    axes[0].set_title("Taxa de mau por histórico de crédito")
    df.boxplot(column="duracao_meses", by="mau_pagador", ax=axes[1])
    axes[1].set_title("Duração do crédito (meses) por classe"); axes[1].set_xlabel("mau pagador")
    fig.suptitle(""); fig.tight_layout()
    fig.savefig(img / "02_eda_historico_duracao.png", dpi=130); plt.close(fig)
    # Medianas, e não médias, para o valor típico de cada classe: a
    # distribuição de valor de crédito é assimétrica e a média seria
    # puxada pelos contratos maiores. Arredondamento só no resumo.
    return {"n": len(df), "taxa_mau": round(float(taxa), 4),
            "valor_mediano_bom": float(df.query("mau_pagador==0")["valor_credito"].median()),
            "valor_mediano_mau": float(df.query("mau_pagador==1")["valor_credito"].median()),
            "taxa_mau_por_conta": {k: round(float(v), 4) for k, v in tab.items()},
            "taxa_mau_por_historico": {k: round(float(v), 4) for k, v in hist["mean"].items()}}


# ---------------------------------------------------------------- modelos
def pipeline(modelo) -> Pipeline:
    """Monta o pré-processamento por tipo de variável acoplado ao modelo.

    Numéricas: imputação pela mediana e padronização. Categóricas:
    imputação pela moda e one-hot. Por estar dentro do Pipeline, cada
    etapa aprende apenas com o treino e é aplicada ao teste, sem
    vazamento de informação do teste para o ajuste.
    """
    pre = ColumnTransformer([
        # Mediana é robusta a valores extremos; a padronização coloca as
        # numéricas na mesma escala, condição para os coeficientes da
        # regressão logística serem comparáveis e convergirem bem.
        ("num", Pipeline([("imp", SimpleImputer(strategy="median")),
                          ("esc", StandardScaler())]), NUMERICAS + ["valor_por_mes"]),
        # One-hot sem impor ordem artificial aos códigos da UCI;
        # handle_unknown='ignore' faz categoria nova em operação virar
        # vetor zerado em vez de quebrar a previsão.
        ("cat", Pipeline([("imp", SimpleImputer(strategy="most_frequent")),
                          ("oh", OneHotEncoder(handle_unknown="ignore"))]), CATEGORICAS),
    ])
    return Pipeline([("pre", pre), ("modelo", modelo)])


def avaliar(nome, modelo, Xtr, Xte, ytr, yte) -> dict:
    """Ajusta o modelo no treino e mede o desempenho no teste.

    Devolve as probabilidades previstas da classe mau pagador e as
    métricas no corte de referência 0,50: acurácia, AUC-ROC (qualidade
    da ordenação por risco, independente de corte), AUC-PR (foco na
    classe minoritária de interesse) e o relatório por classe.
    """
    # Ajuste só no treino; o teste permanece intocado até a medição.
    modelo.fit(Xtr, ytr)
    # Coluna 1 é a probabilidade de mau pagador, o evento de risco; é
    # sobre ela que o cutoff de custo será aplicado depois.
    proba = modelo.predict_proba(Xte)[:, 1]
    # Corte 0,50 apenas como referência neutra de comparação entre
    # modelos; a decisão operacional usa o cutoff de custo 5:1.
    pred = (proba >= 0.5).astype(int)
    return {"modelo": nome, "proba": proba,
            "acuracia": round(float(accuracy_score(yte, pred)), 4),
            "auc_roc": round(float(roc_auc_score(yte, proba)), 4),
            "auc_pr": round(float(average_precision_score(yte, proba)), 4),
            "relatorio": classification_report(yte, pred, digits=3,
                                               target_names=["bom", "mau"])}


def custo_total(y, pred, custo_fn=5.0, custo_fp=1.0) -> float:
    """Custo total dos erros pela matriz assimétrica da UCI.

    Aprovar mau pagador (falso negativo) custa 5 unidades; recusar bom
    pagador (falso positivo) custa 1. Os pesos são parâmetros para a
    análise de sensibilidade poder variar a razão sem reescrever a regra.
    """
    # Ordem fixa da matriz de confusão binária: TN, FP, FN, TP. Só os
    # dois erros entram no custo; acertos não geram custo nesta matriz.
    tn, fp, fn, tp = confusion_matrix(y, pred).ravel()
    return float(fn * custo_fn + fp * custo_fp)


def main() -> None:
    """Executa o fluxo completo: EDA, modelagem, cutoff, score e saídas.

    Grava a base processada, os gráficos, as regras da árvore, a carteira
    com score e faixa de risco e o resumo em 'docs/resultados.json', que
    também é impresso no terminal como registro da execução.
    """
    df = carregar()
    # Base processada gravada antes da modelagem: permite auditar nomes,
    # alvo invertido e variáveis derivadas sem rodar o modelo.
    df.to_csv(RAIZ / "dados" / "german_credit_processado.csv", index=False)
    resumo = {"eda": eda(df)}

    # Matriz do modelo só com as variáveis da fonte e valor_por_mes: os
    # campos _txt são tradução dos códigos e entrariam duplicados.
    X = df[NUMERICAS + CATEGORICAS + ["valor_por_mes"]]
    y = df["mau_pagador"]
    # Divisão 70/30 estratificada: treino e teste preservam a mesma taxa
    # de mau pagador da base, para a métrica de teste representar a
    # carteira; a semente fixa torna a divisão reproduzível.
    Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=0.30,
                                          stratify=y, random_state=RNG)
    # Regressão logística como modelo principal: coeficientes
    # interpretáveis por variável, requisito de governança em crédito.
    # class_weight='balanced' compensa o desbalanceamento das classes;
    # max_iter=1000 garante convergência com as variáveis padronizadas.
    logistica = pipeline(LogisticRegression(max_iter=1000, class_weight="balanced"))
    # Árvore rasa (profundidade 4, folha mínima de 30) como contraste
    # interpretável: regras legíveis e proteção contra sobreajuste a
    # poucos clientes, com o mesmo pré-processamento da logística para a
    # comparação entre modelos ser justa.
    arvore = pipeline(DecisionTreeClassifier(max_depth=4, min_samples_leaf=30,
                                             class_weight="balanced", random_state=RNG))
    res_log = avaliar("Regressão logística", logistica, Xtr, Xte, ytr, yte)
    res_arv = avaliar("Árvore de decisão (prof. 4)", arvore, Xtr, Xte, ytr, yte)
    # Resumo de teste sem o vetor de probabilidades: ele é insumo das
    # etapas seguintes, não KPI, e não é serializável em JSON.
    resumo["teste"] = {r["modelo"]: {k: v for k, v in r.items() if k != "proba"}
                       for r in (res_log, res_arv)}

    # Validação cruzada estratificada em 5 dobras da logística: cada
    # cliente é previsto por um modelo que não o viu no ajuste, e a AUC
    # resultante mede generalização sem depender de uma única divisão.
    # Essas probabilidades fora da dobra são também as do score final.
    cv = StratifiedKFold(5, shuffle=True, random_state=RNG)
    proba_cv = cross_val_predict(
        pipeline(LogisticRegression(max_iter=1000, class_weight="balanced")),
        X, y, cv=cv, method="predict_proba")[:, 1]
    resumo["cv_logistica_auc"] = round(float(roc_auc_score(y, proba_cv)), 4)

    # Coeficientes interpretáveis da logística, com os nomes já expandidos
    # pelo one-hot: sinal positivo empurra para mau pagador, negativo
    # protege. Os 8 maiores e os 8 menores resumem os fatores dominantes.
    nomes = logistica.named_steps["pre"].get_feature_names_out()
    coefs = pd.Series(logistica.named_steps["modelo"].coef_[0], index=nomes)
    resumo["maiores_coeficientes_risco"] = {
        k: round(float(v), 3) for k, v in coefs.sort_values(ascending=False).head(8).items()}
    resumo["menores_coeficientes_risco"] = {
        k: round(float(v), 3) for k, v in coefs.sort_values().head(8).items()}
    # Regras da árvore exportadas em texto até a profundidade 3: leitura
    # executiva das divisões principais, sem despejar a árvore inteira.
    (RAIZ / "docs" / "arvore_regras.txt").write_text(
        export_text(arvore.named_steps["modelo"],
                    feature_names=list(arvore.named_steps["pre"].get_feature_names_out()),
                    max_depth=3), encoding="utf-8")

    # ---- Cutoff ótimo pelo custo 5:1, varrido no conjunto de teste, e
    # tradução monetária ilustrativa. A varredura fina (0,05 a 0,95, passo
    # 0,01) encontra o mínimo da curva de custo em vez de presumir 0,50.
    proba = res_log["proba"]
    cortes = np.arange(0.05, 0.96, 0.01)
    custos = [custo_total(yte, (proba >= c).astype(int)) for c in cortes]
    # Índice do menor custo total na grade define o cutoff operacional;
    # a matriz de confusão nesse corte mostra quantos bons são recusados
    # para evitar cada mau aprovado.
    i = int(np.argmin(custos)); corte_otimo = float(cortes[i])
    pred_otimo = (proba >= corte_otimo).astype(int)
    tn, fp, fn, tp = confusion_matrix(yte, pred_otimo).ravel()
    # Tradução ilustrativa: ticket da carteira pelo valor mediano (robusto
    # a contratos extremos); perda esperada ao aprovar mau = 50% do valor;
    # margem perdida ao recusar bom = 10% do valor. A razão 5:1 é
    # preservada; são premissas de leitura, não provisão contábil.
    ticket = float(df["valor_credito"].median())
    resumo["cutoff"] = {
        "corte_otimo_prob_mau": round(corte_otimo, 2),
        "custo_unidades_teste": custos[i],
        # Custo no corte padrão de 0,50 registrado ao lado do ótimo: é a
        # economia da decisão por custo, quantificada na mesma unidade.
        "custo_corte_050": custo_total(yte, (proba >= 0.5).astype(int)),
        "matriz_no_corte_otimo": {"TN_bom_aprovado": int(tn), "FP_bom_recusado": int(fp),
                                  "FN_mau_aprovado": int(fn), "TP_mau_recusado": int(tp)},
        "ticket_mediano_DM": ticket,
        "perda_ilustrativa_por_FN_R$": round(0.50 * ticket, 2),
        "margem_perdida_por_FP_R$": round(0.10 * ticket, 2),
        "custo_total_ilustrativo_R$_teste": round(fn * 0.50 * ticket + fp * 0.10 * ticket, 2),
    }

    # Painel de decisão: ROC dos dois modelos para comparar ordenação de
    # risco, precisão x recall da logística (classe minoritária) e a curva
    # de custo por cutoff com o mínimo marcado.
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

    # Matriz de confusão no cutoff ótimo, e não em 0,50: é o retrato da
    # política de aprovação que seria efetivamente operada.
    fig, ax = plt.subplots(figsize=(5, 4))
    ConfusionMatrixDisplay(confusion_matrix(yte, pred_otimo),
                           display_labels=["bom", "mau"]).plot(ax=ax, cmap="Blues")
    ax.set_title(f"Matriz de confusão — logística, cutoff {corte_otimo:.2f}")
    fig.tight_layout(); fig.savefig(RAIZ / "imagens" / "04_matriz_confusao.png", dpi=130)
    plt.close(fig)

    # ---- Score e faixas de risco em toda a carteira, a partir das
    # probabilidades de validação cruzada: nenhum cliente é pontuado por
    # modelo ajustado nele mesmo, o que evita score otimista.
    df["prob_mau_cv"] = proba_cv
    # Score invertido de 0 a 1.000, maior é melhor: convenção de mercado
    # para leitura operacional, derivada diretamente da probabilidade.
    df["score_0_1000"] = (1000 * (1 - df["prob_mau_cv"])).round().astype(int)
    # Faixas por probabilidade prevista (A até 0,15; B até 0,30; C até
    # 0,50; D acima): cortes de política que transformam probabilidade
    # contínua em alçada de aprovação e de monitoramento.
    df["faixa_risco"] = pd.cut(df["prob_mau_cv"], [0, 0.15, 0.30, 0.50, 1.0],
                               labels=["A baixo", "B médio", "C alto", "D muito alto"],
                               include_lowest=True)
    # Calibração por faixa: taxa real de mau ao lado do tamanho e da
    # exposição da faixa. Taxa crescente de A para D é a evidência de que
    # o score ordena o risco; observed=True restringe às faixas presentes.
    faixas = df.groupby("faixa_risco", observed=True).agg(
        clientes=("mau_pagador", "size"), taxa_mau_real=("mau_pagador", "mean"),
        valor_total=("valor_credito", "sum")).round(4)
    resumo["faixas_risco"] = faixas.reset_index().to_dict("records")
    # Carteira pontuada é a ponte para o monitoramento em SQL
    # ('sql/01_monitoramento_carteira.sql') e para a operação de crédito.
    df.to_csv(RAIZ / "dados" / "carteira_scored.csv", index=False)

    # Gráfico de calibração: inadimplência real por faixa prevista, a
    # leitura visual de que faixa pior concentra mais mau pagador.
    fig, ax = plt.subplots(figsize=(7, 4))
    faixas["taxa_mau_real"].plot.bar(ax=ax, color="#38618c")
    ax.set_ylabel("taxa real de mau pagador"); ax.set_xlabel("faixa de risco (prob. prevista)")
    ax.set_title("Calibração por faixa: risco previsto x inadimplência real")
    fig.tight_layout(); fig.savefig(RAIZ / "imagens" / "05_faixas_risco.png", dpi=130)
    plt.close(fig)

    # Resumo completo em JSON legível (ensure_ascii=False, indentado):
    # fonte dos números citados na documentação do projeto.
    (RAIZ / "docs" / "resultados.json").write_text(
        json.dumps(resumo, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(resumo, ensure_ascii=False, indent=2))


# Execução direta pelo comando 'python3 src/analise_credito.py'; importar
# o módulo expõe as funções sem disparar a análise.
if __name__ == "__main__":
    main()
