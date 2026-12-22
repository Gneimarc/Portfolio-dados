"""Previsão de alta e liberação de leitos — núcleo reutilizável.

Ideia central (modelo de risco discreto / hazard): em cada manhã, para cada
paciente ainda internado, estimamos P(alta hoje | ainda internado hoje de
manhã). Repetindo a probabilidade para os dias seguintes obtemos também
P(alta até amanhã) e o tempo restante esperado de permanência:

    E[dias restantes após hoje] = soma_{h>=1} P(ainda internado após h dias)

A regressão logística é implementada à mão (IRLS com penalização ridge leve),
sem caixa-preta: cada coeficiente pode ser lido e auditado pela gestão.
Nenhuma variável conhecida só no fim da internação (total de exames,
medicações, diagnósticos codificados na alta) entra no modelo — isso seria
vazamento (leakage) e inflaria o acerto de forma desonesta.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

ESPECIALIDADES = ["Clínica Médica", "Cardiologia", "Cirurgia Geral",
                  "Ortopedia", "Pediatria", "UTI Adulto"]
LEITOS = {"Clínica Médica": 70, "Cardiologia": 30, "Cirurgia Geral": 45,
          "Ortopedia": 30, "Pediatria": 20, "UTI Adulto": 25}  # = Projeto 4 (220 leitos)


# ---------------------------------------------------------------- logística
def _sigmoide(z):
    return 1.0 / (1.0 + np.exp(-np.clip(z, -30, 30)))


class LogisticaIRLS:
    """Regressão logística por IRLS (Newton) com ridge; coeficientes legíveis."""

    def __init__(self, ridge: float = 1.0, iteracoes: int = 50):
        self.ridge, self.iteracoes = ridge, iteracoes

    def fit(self, X: np.ndarray, y: np.ndarray) -> "LogisticaIRLS":
        Xb = np.column_stack([np.ones(len(X)), X])
        beta = np.zeros(Xb.shape[1])
        penal = self.ridge * np.eye(Xb.shape[1]); penal[0, 0] = 0.0
        for _ in range(self.iteracoes):
            p = _sigmoide(Xb @ beta)
            w = np.clip(p * (1 - p), 1e-9, None)
            grad = Xb.T @ (y - p) - penal @ beta
            hess = (Xb.T * w) @ Xb + penal
            passo = np.linalg.solve(hess, grad)
            beta += passo
            if np.max(np.abs(passo)) < 1e-8:
                break
        self.beta_ = beta
        return self

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        return _sigmoide(np.column_stack([np.ones(len(X)), X]) @ self.beta_)


def auc(y: np.ndarray, p: np.ndarray) -> float:
    """AUC por postos (Mann-Whitney), com empates tratados pela média dos postos."""
    y = np.asarray(y); ordem = np.argsort(p, kind="mergesort")
    postos = np.empty(len(p), float); postos[ordem] = np.arange(1, len(p) + 1)
    # média dos postos em empates
    s = pd.Series(p)
    postos = s.rank(method="average").to_numpy()
    n1, n0 = y.sum(), len(y) - y.sum()
    return float((postos[y == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0))


def metricas(y: np.ndarray, p: np.ndarray, corte: float = 0.5) -> dict:
    y = np.asarray(y, float); p = np.asarray(p, float)
    pred = (p >= corte).astype(int)
    tp = int(((pred == 1) & (y == 1)).sum()); fp = int(((pred == 1) & (y == 0)).sum())
    fn = int(((pred == 0) & (y == 1)).sum()); tn = int(((pred == 0) & (y == 0)).sum())
    base = y.mean()
    return {
        "n_manhas": int(len(y)), "taxa_alta_hoje": round(float(base), 4),
        "auc": round(auc(y, p), 3),
        "brier": round(float(np.mean((p - y) ** 2)), 4),
        "brier_taxa_base": round(float(np.mean((base - y) ** 2)), 4),
        "corte": corte,
        "precisao": round(tp / max(tp + fp, 1), 3),
        "sensibilidade": round(tp / max(tp + fn, 1), 3),
        "especificidade": round(tn / max(tn + fp, 1), 3),
        "matriz": {"tp": tp, "fp": fp, "fn": fn, "tn": tn},
    }


def calibracao(y: np.ndarray, p: np.ndarray, faixas: int = 10) -> pd.DataFrame:
    df = pd.DataFrame({"y": y, "p": p})
    df["faixa"] = pd.qcut(df["p"], faixas, duplicates="drop")
    return (df.groupby("faixa", observed=True)
              .agg(n=("y", "size"), p_media=("p", "mean"), taxa_real=("y", "mean"))
              .reset_index(drop=True))


# ------------------------------------------------- snapshots (uma linha/manhã)
def expandir_manhas(df: pd.DataFrame, col_permanencia: str) -> pd.DataFrame:
    """Cada internação vira uma linha por manhã internado; alvo = alta naquele dia.

    Manhã k = 1..permanência; alta hoje = 1 apenas em k == permanência.
    `dias_ja` = k-1 (dias completos já internado ao acordar).
    """
    rep = df[col_permanencia].astype(int).to_numpy()
    idx = np.repeat(np.arange(len(df)), rep)
    k = np.concatenate([np.arange(1, r + 1) for r in rep])
    out = df.iloc[idx].copy().reset_index(drop=True)
    out["dias_ja"] = k - 1
    out["alta_hoje"] = (k == rep[idx]).astype(int)
    out["restante_real"] = rep[idx] - k  # dias após hoje até a alta
    return out



def _faixas_dias(dias):
    """Hazard por faixa de dias já internado: sobe, atinge pico e cai nos
    casos longos (quem fica muito tende a ficar mais) — forma que uma reta
    não captura. Referência: dia 0 (primeira manhã)."""
    limites = [(1, 1), (2, 2), (3, 3), (4, 4), (5, 6), (7, 9), (10, 10**9)]
    cols = [((dias >= a) & (dias <= b)).astype(float) for a, b in limites]
    nomes = ["dias=1", "dias=2", "dias=3", "dias=4", "dias=5-6", "dias=7-9", "dias>=10"]
    return cols, nomes

# ------------------------------------------- features: base real (Projeto 4)
ESPEC_REAL = ["InternalMedicine", "Emergency/Trauma", "Family/GeneralPractice",
              "Cardiology", "Surgery-General", "Nephrology", "Orthopedics"]


def features_real(manhas: pd.DataFrame, dias_extra: int = 0):
    """Só variáveis conhecidas na admissão/manhã (sem totais da internação)."""
    dias = manhas["dias_ja"].to_numpy(float) + dias_extra
    idade = manhas["idade_mid"].to_numpy(float)
    cols_dias, nomes_dias = _faixas_dias(dias)
    cols = cols_dias + [idade / 10.0,
            (manhas["admission_type_id"] == 1).astype(float).to_numpy(),   # urgência
            (manhas["admission_type_id"] == 3).astype(float).to_numpy(),   # eletiva
            np.clip(manhas["number_inpatient"].to_numpy(float), 0, 5),
            np.clip(manhas["number_emergency"].to_numpy(float), 0, 5),
            (manhas["gender"] == "Female").astype(float).to_numpy()]
    nomes = nomes_dias + ["idade/10", "urgencia", "eletiva",
             "internacoes_previas", "emergencias_previas", "sexo_f"]
    espec = manhas["medical_specialty"].replace(
        {"Orthopedics-Reconstructive": "Orthopedics"}).to_numpy()
    for e in ESPEC_REAL:
        cols.append((espec == e).astype(float)); nomes.append(f"espec:{e}")
    return np.column_stack(cols), nomes


def preparar_real(caminho_csv: str) -> pd.DataFrame:
    """Base Diabetes 130-US Hospitals (UCI), reaproveitada do Projeto 4.

    Exclui óbitos e hospice (discharge_disposition_id 11,13,14,19,20,21):
    o painel prevê alta/liberação planejável, não óbito.
    """
    d = pd.read_csv(caminho_csv)
    d = d[~d["discharge_disposition_id"].isin([11, 13, 14, 19, 20, 21])].copy()
    d["idade_mid"] = d["age"].str.extract(r"\[(\d+)-")[0].astype(float) + 5
    return d.reset_index(drop=True)


# -------------------------------------- features: hospital simulado (demo)
def features_sim(manhas: pd.DataFrame, dias_extra: int = 0):
    """Variáveis de manhã no hospital simulado, incl. pendências acionáveis."""
    dias = manhas["dias_ja"].to_numpy(float) + dias_extra
    dow = (manhas["dia_semana"].to_numpy(int) + dias_extra) % 7
    cols_dias, nomes_dias = _faixas_dias(dias)
    cols = cols_dias + [manhas["idade"].to_numpy(float) / 10.0,
            manhas["comorbidades"].to_numpy(float),
            manhas["gravidade"].to_numpy(float),
            manhas["exame_pendente"].to_numpy(float),
            manhas["parecer_pendente"].to_numpy(float),
            manhas["origem_emergencia"].to_numpy(float),
            (dow >= 5).astype(float)]                     # fim de semana
    nomes = nomes_dias + ["idade/10", "comorbidades",
             "gravidade", "exame_pendente", "parecer_pendente",
             "origem_emergencia", "fim_de_semana"]
    for e in ESPECIALIDADES[1:]:                          # referência: Clínica Médica
        cols.append((manhas["especialidade"] == e).astype(float).to_numpy())
        nomes.append(f"espec:{e}")
    return np.column_stack(cols), nomes


# ------------------------------------------------ previsão multi-dia (hazard)
def prever_horizonte(modelo, manhas: pd.DataFrame, funcao_features,
                     horizonte: int = 14) -> pd.DataFrame:
    """P(alta hoje), P(alta até amanhã) e dias restantes esperados após hoje."""
    sobrevivencia = np.ones(len(manhas))       # P(ainda internado após h dias)
    esperado = np.zeros(len(manhas))
    p_hoje = p_ate_amanha = None
    for h in range(horizonte + 1):
        X, _ = funcao_features(manhas, dias_extra=h)
        hazard = modelo.predict_proba(X)
        if h == 0:
            p_hoje = hazard
        sobrevivencia = sobrevivencia * (1 - hazard)
        if h == 1:
            p_ate_amanha = 1 - sobrevivencia
        if h >= 1:
            esperado += sobrevivencia          # E[restante] = soma das sobrevivências
    return pd.DataFrame({"p_alta_hoje": p_hoje,
                         "p_alta_ate_amanha": p_ate_amanha,
                         "dias_restantes_esperados": esperado},
                        index=manhas.index)


# ------------------------------------------------------------- painel da manhã
def acao_recomendada(p_hoje: float, exame: int, parecer: int) -> str:
    """Regra operacional transparente: probabilidade alta + pendência = agir cedo."""
    if p_hoje >= 0.25 and (exame or parecer):
        pend = "exame" if exame else "parecer"
        return f"PRIORIZAR {pend} até 10h — alta provável travada por pendência"
    if p_hoje >= 0.25:
        return "Preparar alta: documentos, transporte, avisar higienização"
    if p_hoje >= 0.25 and (exame or parecer):
        return "Revisar pendência hoje — pode virar alta amanhã"
    if p_hoje >= 0.25:
        return "Reavaliar na visita — chance relevante de alta"
    return "Sem ação de fluxo hoje"


def montar_painel(internacoes: pd.DataFrame, modelo, data: pd.Timestamp,
                  fila_espera: dict | None = None,
                  manhas: pd.DataFrame | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Painel das 7h: quem está internado, probabilidade de alta e ações.

    Retorna (pacientes, resumo_por_especialidade). A demanda esperada de
    admissões usa a média das últimas 8 semanas no mesmo dia da semana.
    """
    data = pd.Timestamp(data)
    ativos = internacoes[(internacoes["data_admissao"] <= data)
                         & (internacoes["data_alta"] >= data)].copy()
    ativos["dias_ja"] = (data - ativos["data_admissao"]).dt.days
    ativos["dia_semana"] = data.dayofweek
    # pendências do dia vêm das colunas *_no_dia_alta só no dia da alta; nos
    # demais dias usamos a pendência registrada na internação (aproximação demo)
    if manhas is not None:  # pendência real daquela manhã (snapshots)
        dia = manhas[manhas["data"] == data].set_index("id_internacao")
        ativos["exame_pendente"] = ativos["id_internacao"].map(dia["exame_pendente"])
        ativos["parecer_pendente"] = ativos["id_internacao"].map(dia["parecer_pendente"])
    ativos["exame_pendente"] = ativos["exame_pendente"].fillna(0).astype(int)
    ativos["parecer_pendente"] = ativos["parecer_pendente"].fillna(0).astype(int)
    prev = prever_horizonte(modelo, ativos, features_sim)
    pacientes = pd.concat([ativos.reset_index(drop=True),
                           prev.reset_index(drop=True)], axis=1)
    pacientes["acao"] = [acao_recomendada(r.p_alta_hoje, r.exame_pendente,
                                          r.parecer_pendente)
                         for r in pacientes.itertuples()]
    pacientes = pacientes.sort_values("p_alta_hoje", ascending=False)

    # demanda esperada: admissões históricas no mesmo dia da semana (8 semanas)
    hist = internacoes[(internacoes["data_admissao"] < data)
                       & (internacoes["data_admissao"] >= data - pd.Timedelta(weeks=8))]
    demanda = (hist[hist["data_admissao"].dt.dayofweek == data.dayofweek]
               .groupby("especialidade").size() / 8.0)

    linhas = []
    for esp in ESPECIALIDADES:
        sub = pacientes[pacientes["especialidade"] == esp]
        dem = float(demanda.get(esp, 0.0))
        linhas.append({
            "especialidade": esp, "leitos": LEITOS[esp],
            "ocupados_7h": len(sub),
            "ocupacao_pct": round(100 * len(sub) / LEITOS[esp], 1),
            "altas_esperadas_hoje": round(sub["p_alta_hoje"].sum(), 1),
            "altas_provaveis_p>=0,35": int((sub["p_alta_hoje"] >= 0.35).sum()),
            "leitos_liberando_ate_amanha": round(sub["p_alta_ate_amanha"].sum(), 1),
            "demanda_esperada_admissoes": round(dem, 1),
            "saldo_esperado_hoje": round(sub["p_alta_hoje"].sum() - dem, 1),
            "fila_espera_ps": (fila_espera or {}).get(esp, 0),
        })
    return pacientes, pd.DataFrame(linhas)
