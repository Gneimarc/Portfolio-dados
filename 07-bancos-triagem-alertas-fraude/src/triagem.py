"""Núcleo da triagem e priorização de alertas de fraude.

Ideia central
-------------
O sistema antifraude existente continua gerando os alertas (ele é sensível de
propósito: prefere alertar demais a deixar fraude passar). O problema tratado
aqui é o passo seguinte, operacional: **em que ordem o analista revisa a fila**
e **o que fazer com cada alerta** (bloquear / revisar / liberar).

A fila é ordenada pelo **valor esperado de perda**:

    perda_esperada = P(fraude) x valor_da_transacao x multiplicador_de_perda

e a ação sugerida é a de **menor custo esperado** entre três alternativas:

    liberar  -> P(fraude) x valor x multiplicador   (a fraude, se for, passa)
    revisar  -> custo_revisao                        (tempo do analista)
    bloquear -> (1 - P(fraude)) x custo_friccao      (cliente legítimo barrado)

Tudo é interpretável: cada alerta carrega a probabilidade, o valor em risco,
os três custos comparados e os sinais que mais empurraram o score.

O modelo de P(fraude) é uma regressão logística implementada com NumPy
(IRLS/Newton com regularização L2), sem dependência de scikit-learn: os
coeficientes são auditáveis e a contribuição de cada variável para um alerta
específico é simplesmente 'coeficiente x valor_padronizado'.

Autor: Glaube Neimar Carneiro — físico e analista de dados (Curitiba/PR).

Objetivo
--------
Fornecer o núcleo reutilizável da triagem: modelo de P(fraude), regra de
priorização da fila, ação sugerida pelo menor custo esperado e métricas de
avaliação da fila. Nenhuma função aqui lê ou grava arquivos; quem orquestra
entrada e saída são 'src/analise.py', 'src/cli.py' e 'app_streamlit.py'.

Entradas
--------
DataFrames com as variáveis do modelo (treino/predição) ou com as colunas
'p_fraude' e 'valor' por alerta (priorização); premissas de custo como
parâmetros com padrão declarado nas constantes abaixo.

Saídas
------
Probabilidades e contribuições por variável, fila ordenada com ação e
justificativa auditável por alerta e dicionários de métricas de captura.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

# ---------------------------------------------------------------------------
# Parâmetros de custo (valores padrão declarados; ajustáveis na CLI/Streamlit)
# ---------------------------------------------------------------------------
# Unidades: mesma unidade monetária da coluna Amount da base pública.
# São premissas operacionais explícitas, NÃO medições de um banco real:
#  - custo_revisao: tempo de analista para triar um alerta;
#  - custo_friccao: custo de barrar um cliente legítimo (contato, churn,
#    retrabalho) — a literatura mostra que ele é real e frequentemente
#    maior que o da revisão (ver README, seção da dor);
#  - multiplicador_perda: custo total por unidade perdida com fraude
#    (investigação, reembolso, reputação). O padrão 1,0 é conservador;
#    a LexisNexis mede multiplicadores acima de 5 (ver README).
CUSTO_REVISAO_PADRAO = 15.0
CUSTO_FRICCAO_PADRAO = 60.0
MULTIPLICADOR_PERDA_PADRAO = 1.0
# Trava operacional: acima deste valor, nunca bloquear automaticamente —
# o custo de barrar um cliente legítimo de alto valor (e o risco reputacional)
# não é capturado pelo custo de fricção fixo; um humano decide.
TETO_BLOQUEIO_AUTOMATICO_PADRAO = 5000.0


# ---------------------------------------------------------------------------
# Regressão logística (NumPy, IRLS com L2)
# ---------------------------------------------------------------------------
def _sigmoide(z: np.ndarray) -> np.ndarray:
    """Sigmoide numericamente estável.

    O corte em ±35 evita overflow em 'exp' para log-odds extremos sem
    alterar a probabilidade em precisão prática (sigmoide(35) já é 1,0
    em float64 para fins de ordenação e custo esperado).
    """
    z = np.clip(z, -35, 35)
    return 1.0 / (1.0 + np.exp(-z))


@dataclass
class RegressaoLogistica:
    """Regressão logística padronizada, treinada por IRLS (Newton-Raphson).

    Atributos após 'fit':
        media_, desvio_: padronização calculada só no treino (sem vazamento);
        coef_: coeficientes no espaço padronizado (comparáveis entre si);
        intercepto_: termo constante;
        nomes_: nomes das variáveis, na ordem das colunas.
    """

    l2: float = 1.0
    max_iter: int = 50
    tol: float = 1e-8

    def fit(self, X: pd.DataFrame, y: np.ndarray) -> "RegressaoLogistica":
        """Treina por IRLS/Newton com penalização L2 e guarda a padronização.

        Entradas: 'X' com uma coluna por variável e 'y' binário (1 = fraude).
        Saída: o próprio objeto, com 'media_', 'desvio_', 'coef_' e
        'intercepto_' preenchidos. A padronização é calculada só neste
        conjunto de treino para não vazar informação do período avaliado.
        """
        self.nomes_ = list(X.columns)
        valores = X.to_numpy(dtype=float)
        self.media_ = valores.mean(axis=0)
        self.desvio_ = valores.std(axis=0)
        # Coluna constante teria desvio zero: fixar 1,0 mantém a variável
        # inerte (valor padronizado zero) em vez de gerar divisão por zero.
        self.desvio_[self.desvio_ == 0] = 1.0
        Z = (valores - self.media_) / self.desvio_
        # Matriz de desenho com intercepto na primeira coluna.
        D = np.column_stack([np.ones(len(Z)), Z])
        y = np.asarray(y, dtype=float)
        beta = np.zeros(D.shape[1])
        # Penalização L2 em todos os coeficientes, exceto o intercepto.
        penalidade = np.eye(D.shape[1]) * self.l2
        penalidade[0, 0] = 0.0
        # IRLS: cada iteração resolve o sistema de Newton do log-verossimilhança
        # penalizado. Converge em poucas iterações neste tamanho de problema;
        # 'max_iter' e 'tol' são apenas as travas de parada.
        for _ in range(self.max_iter):
            p = _sigmoide(D @ beta)
            # Peso IRLS p(1-p); o piso evita hessiana singular quando o modelo
            # já está certo e confiante (p perto de 0 ou 1) em muitas linhas.
            w = np.clip(p * (1.0 - p), 1e-9, None)
            gradiente = D.T @ (y - p) - penalidade @ beta
            hessiana = (D.T * w) @ D + penalidade
            passo = np.linalg.solve(hessiana, gradiente)
            beta = beta + passo
            if np.max(np.abs(passo)) < self.tol:
                break
        self.intercepto_ = float(beta[0])
        self.coef_ = beta[1:]
        return self

    def _padronizar(self, X: pd.DataFrame) -> np.ndarray:
        """Aplica a padronização do treino, na ordem de colunas do treino.

        Reordenar por 'nomes_' protege contra DataFrame de entrada com as
        colunas em outra ordem, erro silencioso clássico em predição.
        """
        return (X[self.nomes_].to_numpy(dtype=float) - self.media_) / self.desvio_

    def predict_proba(self, X: pd.DataFrame) -> np.ndarray:
        """P(fraude) para cada linha."""
        return _sigmoide(self.intercepto_ + self._padronizar(X) @ self.coef_)

    def contribuicoes(self, linha: pd.Series) -> pd.Series:
        """Contribuição de cada variável para o log-odds de um alerta.

        contribuição_i = coeficiente_i x valor_padronizado_i. Positiva empurra
        para fraude; negativa, para legítimo. É a base da justificativa.
        """
        z = (linha[self.nomes_].to_numpy(dtype=float) - self.media_) / self.desvio_
        return pd.Series(self.coef_ * z, index=self.nomes_).sort_values(
            key=lambda s: s.abs(), ascending=False
        )


# ---------------------------------------------------------------------------
# Limiar de geração de alertas (o sistema "existente", sensível de propósito)
# ---------------------------------------------------------------------------
def limiar_para_recall(y_true: np.ndarray, p: np.ndarray, recall_alvo: float) -> float:
    """Menor limiar de score que ainda captura 'recall_alvo' das fraudes.

    Simula o antifraude atual: calibrado para não deixar fraude passar
    (recall alto), ao preço de gerar muitos falsos positivos. O limiar é
    escolhido no treino e aplicado ao período seguinte (teste).
    """
    # Só os scores das fraudes importam: o limiar é o score da k-ésima fraude
    # mais bem pontuada, com k cobrindo a fração alvo (teto, para não ficar
    # abaixo do recall pedido por arredondamento).
    p_fraude = np.sort(p[np.asarray(y_true) == 1])[::-1]  # decrescente
    k = int(np.ceil(recall_alvo * len(p_fraude)))
    return float(p_fraude[min(k, len(p_fraude)) - 1])


# ---------------------------------------------------------------------------
# Priorização e ação sugerida
# ---------------------------------------------------------------------------
def perda_esperada(
    p_fraude: float | np.ndarray,
    valor: float | np.ndarray,
    multiplicador: float = MULTIPLICADOR_PERDA_PADRAO,
) -> float | np.ndarray:
    """Valor esperado de perda se o alerta não for tratado.

    É a chave de ordenação da fila: combina probabilidade e exposição
    monetária, ao contrário de ordenar só por score (ignora o valor) ou
    só por valor (ignora a probabilidade). Aceita escalar ou vetor.
    """
    return p_fraude * valor * multiplicador


def custos_esperados(
    p_fraude: float,
    valor: float,
    custo_revisao: float = CUSTO_REVISAO_PADRAO,
    custo_friccao: float = CUSTO_FRICCAO_PADRAO,
    multiplicador: float = MULTIPLICADOR_PERDA_PADRAO,
) -> dict[str, float]:
    """Custo esperado de cada ação possível para um alerta.

    Devolve dicionário com 'liberar', 'revisar' e 'bloquear' na mesma
    unidade monetária de 'valor', para a decisão ser uma comparação
    direta e auditável dos três números.
    """
    return {
        "liberar": float(perda_esperada(p_fraude, valor, multiplicador)),
        "revisar": float(custo_revisao),
        "bloquear": float((1.0 - p_fraude) * custo_friccao),
    }


def sugerir_acao(
    p_fraude: float,
    valor: float,
    custo_revisao: float = CUSTO_REVISAO_PADRAO,
    custo_friccao: float = CUSTO_FRICCAO_PADRAO,
    multiplicador: float = MULTIPLICADOR_PERDA_PADRAO,
    teto_bloqueio_automatico: float = TETO_BLOQUEIO_AUTOMATICO_PADRAO,
) -> tuple[str, dict[str, float]]:
    """Ação de menor custo esperado: 'bloquear', 'revisar' ou 'liberar'.

    Trava de segurança: se 'valor' supera o teto de bloqueio automático,
    'bloquear' sai do conjunto de ações automáticas e o alerta vai para
    revisão humana, mesmo que o custo esperado aponte bloqueio.
    """
    custos = custos_esperados(p_fraude, valor, custo_revisao, custo_friccao, multiplicador)
    # Os três custos são sempre devolvidos (transparência da justificativa);
    # a trava apenas retira 'bloquear' das ações automáticas candidatas.
    candidatas = dict(custos)
    if valor > teto_bloqueio_automatico:
        candidatas.pop("bloquear")
    return min(candidatas, key=candidatas.get), custos


def priorizar(
    alertas: pd.DataFrame,
    custo_revisao: float = CUSTO_REVISAO_PADRAO,
    custo_friccao: float = CUSTO_FRICCAO_PADRAO,
    multiplicador: float = MULTIPLICADOR_PERDA_PADRAO,
) -> pd.DataFrame:
    """Ordena a fila por perda esperada e anexa ação + justificativa.

    Espera colunas 'p_fraude' e 'valor'. Devolve cópia ordenada com
    'posicao_fila', 'perda_esperada', 'acao_sugerida' e
    'justificativa' (texto curto e auditável por alerta).
    """
    # Cópia para não mutar o DataFrame do chamador: a fila é uma visão nova
    # dos alertas, e quem chamou pode querer a ordem original (ex.: FIFO).
    fila = alertas.copy()
    fila["perda_esperada"] = perda_esperada(
        fila["p_fraude"].to_numpy(), fila["valor"].to_numpy(), multiplicador
    )
    # Desempate por 'p_fraude': entre perdas esperadas iguais, revisa-se
    # primeiro o alerta com maior probabilidade de ser fraude de fato.
    fila = fila.sort_values(
        ["perda_esperada", "p_fraude"], ascending=False
    ).reset_index(drop=True)
    fila["posicao_fila"] = np.arange(1, len(fila) + 1)

    # Ação e justificativa alerta a alerta: a justificativa carrega os três
    # custos comparados para o analista poder contestar a sugestão sem
    # precisar recalcular nada.
    acoes, justificativas = [], []
    for _, alerta in fila.iterrows():
        acao, custos = sugerir_acao(
            alerta["p_fraude"], alerta["valor"],
            custo_revisao, custo_friccao, multiplicador,
        )
        acoes.append(acao)
        trava = (
            " Trava: valor acima do teto de bloqueio automático, decisão humana."
            if alerta["valor"] > TETO_BLOQUEIO_AUTOMATICO_PADRAO
            else ""
        )
        justificativas.append(
            f"P(fraude)={alerta['p_fraude']:.1%}; valor={alerta['valor']:.2f}; "
            f"perda esperada={alerta['perda_esperada']:.2f}. "
            f"Custos esperados — liberar {custos['liberar']:.2f}, "
            f"revisar {custos['revisar']:.2f}, bloquear {custos['bloquear']:.2f} "
            f"→ {acao} (menor custo).{trava}"
        )
    fila["acao_sugerida"] = acoes
    fila["justificativa"] = justificativas
    return fila


# ---------------------------------------------------------------------------
# Métricas de fila: o ganho da priorização contra FIFO e aleatória
# ---------------------------------------------------------------------------
# Estratégias de fila comparadas na avaliação: nome -> (coluna de ordenação,
# crescente?). FIFO é a única crescente (mais antigo primeiro); as demais
# colocam o maior risco/exposição no topo.
ESTRATEGIAS = {
    "priorizada (perda esperada)": ("perda_esperada", False),
    "só probabilidade": ("p_fraude", False),
    "só valor": ("valor", False),
    "cronológica (FIFO)": ("tempo", True),
}


def ordenar_por_estrategia(alertas: pd.DataFrame, estrategia: str) -> pd.DataFrame:
    """Ordena os alertas segundo uma estratégia de fila.

    Entrada: DataFrame de alertas e nome presente em 'ESTRATEGIAS'.
    Saída: cópia reordenada com índice reiniciado, pronta para
    'curva_captura' e 'resumo_capacidade'.
    """
    coluna, crescente = ESTRATEGIAS[estrategia]
    return alertas.sort_values(coluna, ascending=crescente).reset_index(drop=True)


def curva_captura(alertas_ordenados: pd.DataFrame) -> pd.DataFrame:
    """Curva acumulada: alertas revisados x fraudes/valor capturados.

    Requer colunas 'fraude' (0/1, desfecho conhecido só na avaliação) e
    'valor'. É a curva que responde "revisando os N primeiros, quanto da
    fraude eu pego?".
    """
    # Somas acumuladas na ordem de revisão: cada linha da curva é o estado
    # da operação após revisar aquela quantidade de alertas. Os denominadores
    # têm piso para a curva não quebrar numa fila sem nenhuma fraude.
    fraude = alertas_ordenados["fraude"].to_numpy(dtype=float)
    valor_fraude = fraude * alertas_ordenados["valor"].to_numpy(dtype=float)
    return pd.DataFrame(
        {
            "alertas_revisados": np.arange(1, len(alertas_ordenados) + 1),
            "fraudes_capturadas": np.cumsum(fraude),
            "pct_fraudes": np.cumsum(fraude) / max(fraude.sum(), 1),
            "valor_fraude_capturado": np.cumsum(valor_fraude),
            "pct_valor_fraude": np.cumsum(valor_fraude) / max(valor_fraude.sum(), 1e-9),
            "falsos_positivos_revisados": np.cumsum(1 - fraude),
        }
    )


def alertas_para_capturar(
    alertas_ordenados: pd.DataFrame, meta: float, base: str = "valor"
) -> int:
    """Quantos alertas revisar (na ordem dada) para capturar 'meta' da fraude.

    base igual a 'valor': meta sobre o valor total fraudado; base igual a 'casos':
    meta sobre o número de fraudes.
    """
    curva = curva_captura(alertas_ordenados)
    coluna = "pct_valor_fraude" if base == "valor" else "pct_fraudes"
    # Primeira posição em que a captura acumulada atinge a meta; se a fila
    # inteira não atinge (meta acima do capturável), devolve o tamanho da fila.
    atingiu = curva[curva[coluna] >= meta]
    if atingiu.empty:
        return len(alertas_ordenados)
    return int(atingiu.iloc[0]["alertas_revisados"])


def resumo_capacidade(alertas_ordenados: pd.DataFrame, capacidade: int) -> dict:
    """O que o analista colhe revisando os primeiros alertas da fila.

    Entradas: alertas já ordenados pela estratégia avaliada e a capacidade
    de revisão do período. Saída: fraudes e valor capturados, falsos
    positivos revisados e precisão no topo, em contagem e em fração.
    """
    topo = alertas_ordenados.head(capacidade)
    fraudes = int(topo["fraude"].sum())
    total_fraudes = int(alertas_ordenados["fraude"].sum())
    valor_capturado = float((topo["fraude"] * topo["valor"]).sum())
    valor_total = float((alertas_ordenados["fraude"] * alertas_ordenados["valor"]).sum())
    return {
        "capacidade": int(capacidade),
        "fraudes_capturadas": fraudes,
        "pct_fraudes": fraudes / total_fraudes if total_fraudes else 0.0,
        "valor_fraude_capturado": valor_capturado,
        "pct_valor_fraude": valor_capturado / valor_total if valor_total else 0.0,
        "falsos_positivos_revisados": int(capacidade - fraudes),
        "precisao_no_topo": fraudes / capacidade if capacidade else 0.0,
    }


def comparar_estrategias(
    alertas: pd.DataFrame,
    capacidades: tuple[int, ...] = (50, 100, 200, 500),
    metas: tuple[float, ...] = (0.5, 0.8, 0.9),
    semente: int = 42,
) -> dict:
    """Compara fila priorizada x probabilidade x valor x FIFO x aleatória.

    A fila aleatória é a esperança matemática de revisar ao acaso: para
    capturar X% da fraude é preciso revisar, em média, X% da fila; e em N
    revisões esperam-se N x (fraudes/alertas) fraudes. Não é simulação —
    é o valor esperado exato, sem ruído de sorteio.
    """
    alertas = alertas.copy()
    # A perda esperada é derivável de 'p_fraude' e 'valor'; calculá-la aqui
    # quando ausente permite comparar estratégias direto da fila bruta.
    if "perda_esperada" not in alertas.columns:
        alertas["perda_esperada"] = perda_esperada(
            alertas["p_fraude"].to_numpy(), alertas["valor"].to_numpy()
        )
    n = len(alertas)
    total_fraudes = int(alertas["fraude"].sum())
    resultado: dict = {"n_alertas": n, "n_fraudes": total_fraudes, "estrategias": {}}
    for nome in ESTRATEGIAS:
        ordenados = ordenar_por_estrategia(alertas, nome)
        resultado["estrategias"][nome] = {
            "alertas_para_capturar_valor": {
                f"{int(m * 100)}%": alertas_para_capturar(ordenados, m, "valor")
                for m in metas
            },
            "alertas_para_capturar_casos": {
                f"{int(m * 100)}%": alertas_para_capturar(ordenados, m, "casos")
                for m in metas
            },
            "por_capacidade": {
                str(c): resumo_capacidade(ordenados, min(c, n)) for c in capacidades
            },
        }
    # Referência aleatória (valor esperado exato).
    resultado["estrategias"]["aleatória (esperado)"] = {
        "alertas_para_capturar_valor": {f"{int(m * 100)}%": int(np.ceil(m * n)) for m in metas},
        "alertas_para_capturar_casos": {f"{int(m * 100)}%": int(np.ceil(m * n)) for m in metas},
        "por_capacidade": {
            str(c): {
                "capacidade": c,
                "fraudes_capturadas": c * total_fraudes / n,
                "pct_fraudes": c / n,
                "falsos_positivos_revisados": c * (1 - total_fraudes / n),
                "precisao_no_topo": total_fraudes / n,
            }
            for c in capacidades
        },
    }
    return resultado


def auc_roc(y_true: np.ndarray, p: np.ndarray) -> float:
    """AUC-ROC pela estatística de Mann-Whitney (sem scikit-learn).

    Mede só a ordenação do score (probabilidade de uma fraude pontuar
    acima de um legítimo), não a calibração da probabilidade. Empates
    recebem rank médio, como na definição clássica da estatística.
    """
    y = np.asarray(y_true)
    ordem = pd.Series(p).rank(method="average").to_numpy()
    n_pos = int((y == 1).sum())
    n_neg = int((y == 0).sum())
    return float((ordem[y == 1].sum() - n_pos * (n_pos + 1) / 2) / (n_pos * n_neg))


def auc_pr(y_true: np.ndarray, p: np.ndarray) -> float:
    """Área sob a curva precisão-recall (interpolação por degraus).

    Complementa a AUC-ROC em base muito desbalanceada: aqui o foco é a
    precisão entre os alertas mais bem pontuados, que é onde a fila vive.
    """
    y = np.asarray(y_true)
    idx = np.argsort(-p)
    y_ord = y[idx]
    tp = np.cumsum(y_ord == 1)
    fp = np.cumsum(y_ord == 0)
    precisao = tp / np.maximum(tp + fp, 1)
    recall = tp / max((y == 1).sum(), 1)
    # Integral por degraus: soma de precisão x incremento de recall.
    return float(np.sum(precisao * np.diff(np.concatenate([[0.0], recall]))))
