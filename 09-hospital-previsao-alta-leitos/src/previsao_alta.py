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

Objetivo: concentrar o núcleo reutilizável do projeto — modelo de risco
discreto de alta, métricas de avaliação, construção de variáveis das duas
bases (real e simulada), previsão em horizonte de vários dias e montagem do
painel da manhã por especialidade. Consumido por 'src/avaliar_e_painel.py',
'src/cli.py', 'app_streamlit.py' e 'tests/test_previsao_alta.py'.
Entradas: DataFrames de internações ou de manhãs-paciente (snapshots) já
carregados pelos chamadores; este módulo não lê arquivos nem acessa rede.
Saídas: probabilidades de alta, métricas, tabelas de calibração e os
DataFrames do painel (pacientes e resumo por especialidade).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

# Especialidades e capacidade instalada do hospital de referência (220
# leitos no total): constantes compartilhadas por painel, gráficos e SQL
# para que ocupação e saldo sejam calculados sobre a mesma base.
ESPECIALIDADES = ["Clínica Médica", "Cardiologia", "Cirurgia Geral",
                  "Ortopedia", "Pediatria", "UTI Adulto"]
LEITOS = {"Clínica Médica": 70, "Cardiologia": 30, "Cirurgia Geral": 45,
          "Ortopedia": 30, "Pediatria": 20, "UTI Adulto": 25}  # = Projeto 4 (220 leitos)


# ---------------------------------------------------------------- logística
def _sigmoide(z):
    """Sigmoide numericamente estável: o corte em ±30 evita overflow em
    'exp' sem alterar o resultado prático (além disso, p já é 0 ou 1)."""
    return 1.0 / (1.0 + np.exp(-np.clip(z, -30, 30)))


class LogisticaIRLS:
    """Regressão logística por IRLS (Newton) com ridge; coeficientes legíveis."""

    def __init__(self, ridge: float = 1.0, iteracoes: int = 50):
        """Hiperparâmetros: 'ridge' estabiliza coeficientes de categorias
        raras; 'iteracoes' é o teto de passos de Newton (para antes ao
        convergir, ver 'fit')."""
        self.ridge, self.iteracoes = ridge, iteracoes

    def fit(self, X: np.ndarray, y: np.ndarray) -> "LogisticaIRLS":
        """Ajusta por IRLS (Newton-Raphson sobre a log-verossimilhança).

        Entradas: matriz X sem intercepto e alvo binário y (alta hoje).
        Saída: a própria instância, com 'beta_' (intercepto na posição 0).
        O intercepto não é penalizado: encolhê-lo deslocaria a taxa-base
        prevista e prejudicaria a calibração das probabilidades.
        """
        Xb = np.column_stack([np.ones(len(X)), X])
        beta = np.zeros(Xb.shape[1])
        penal = self.ridge * np.eye(Xb.shape[1]); penal[0, 0] = 0.0
        # Cada iteração resolve o sistema linear gradiente/hessiana; os
        # pesos p(1-p) têm piso para não zerar linhas já perfeitamente
        # classificadas, o que tornaria a hessiana singular.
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
        """Probabilidade de alta hoje para cada linha de X (0 a 1)."""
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
    """Resumo de desempenho no conjunto avaliado, pronto para relatório.

    Além de AUC, traz o Brier do modelo e o da taxa-base constante: a
    comparação mostra se a probabilidade agrega informação além da média
    histórica. Precisão/sensibilidade/especificidade usam o 'corte'
    operacional informado (limiar de sinalização do painel).
    """
    y = np.asarray(y, float); p = np.asarray(p, float)
    pred = (p >= corte).astype(int)
    tp = int(((pred == 1) & (y == 1)).sum()); fp = int(((pred == 1) & (y == 0)).sum())
    fn = int(((pred == 0) & (y == 1)).sum()); tn = int(((pred == 0) & (y == 0)).sum())
    # Taxa-base: referência mínima que qualquer modelo útil precisa bater.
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
    """Probabilidade média prevista vs. taxa real de alta, por faixa.

    É a verificação que sustenta o uso operacional: somar probabilidades
    para estimar altas esperadas só é válido se '60% previsto' corresponder
    a cerca de 60% de altas observadas. Faixas por quantis ('qcut') mantêm
    contagens comparáveis mesmo com probabilidades concentradas.
    """
    df = pd.DataFrame({"y": y, "p": p})
    df["faixa"] = pd.qcut(df["p"], faixas, duplicates="drop")
    return (df.groupby("faixa", observed=True)
              .agg(n=("y", "size"), p_media=("p", "mean"), taxa_real=("y", "mean"))
              .reset_index(drop=True))


# ------------------------------------------------- snapshots (uma linha/manhã)
def expandir_manhas(df: pd.DataFrame, col_permanencia: str) -> pd.DataFrame:
    """Cada internação vira uma linha por manhã internado; alvo = alta naquele dia.

    Manhã k = 1..permanência; alta hoje = 1 apenas em k == permanência.
    'dias_ja' = k-1 (dias completos já internado ao acordar).

    Entrada: uma linha por internação, com a permanência total na coluna
    indicada. Saída: uma linha por manhã internado, com as colunas
    originais repetidas e 'dias_ja', 'alta_hoje' e 'restante_real'
    acrescentadas. É a transformação que converte o problema em risco
    discreto: cada manhã é uma observação condicionada a ainda estar
    internado, sem usar informação posterior àquela manhã.
    """
    # Vetorizado com repetição de índices: evita laço linha a linha, que
    # seria lento em bases com centenas de milhares de manhãs.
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
# Especialidades mais frequentes da base real; as demais caem na categoria
# de referência (todas as indicadoras zeradas), o que evita colunas raras
# e instáveis sem descartar pacientes.
ESPEC_REAL = ["InternalMedicine", "Emergency/Trauma", "Family/GeneralPractice",
              "Cardiology", "Surgery-General", "Nephrology", "Orthopedics"]


def features_real(manhas: pd.DataFrame, dias_extra: int = 0):
    """Só variáveis conhecidas na admissão/manhã (sem totais da internação).

    'dias_extra' projeta a mesma manhã para dias futuros (usado pela
    previsão em horizonte): só o tempo internado avança; o restante do
    perfil permanece o conhecido hoje, que é a hipótese declarada do
    cálculo de dias restantes esperados. Contagens prévias são truncadas
    em 5 para que poucos pacientes extremos não dominem o coeficiente.
    Saída: matriz de variáveis e lista de nomes, na mesma ordem.
    """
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

    Entrada: caminho do CSV da base. Saída: DataFrame filtrado, com
    'idade_mid' (ponto médio da faixa etária) pronta para 'features_real'.
    """
    d = pd.read_csv(caminho_csv)
    d = d[~d["discharge_disposition_id"].isin([11, 13, 14, 19, 20, 21])].copy()
    # A base traz idade em faixas textuais; o ponto médio é a aproximação
    # padrão quando a idade exata não está disponível.
    d["idade_mid"] = d["age"].str.extract(r"\[(\d+)-")[0].astype(float) + 5
    return d.reset_index(drop=True)


# -------------------------------------- features: hospital simulado (demo)
def features_sim(manhas: pd.DataFrame, dias_extra: int = 0):
    """Variáveis de manhã no hospital simulado, incl. pendências acionáveis.

    Exame e parecer pendentes entram porque são as alavancas do painel:
    quantificam quanto a pendência reduz a chance de alta e permitem
    priorizar quem está travado. 'dias_extra' avança também o dia da
    semana, pois o efeito de fim de semana muda ao longo do horizonte.
    Saída: matriz de variáveis e lista de nomes, na mesma ordem.
    """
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
    """P(alta hoje), P(alta até amanhã) e dias restantes esperados após hoje.

    Compõe o risco diário ao longo do horizonte: a sobrevivência (ainda
    internado) é multiplicada dia a dia por (1 - hazard), e a soma das
    sobrevivências a partir de amanhã é o tempo restante esperado. O
    horizonte de 14 dias cobre a cauda relevante sem custo computacional
    desnecessário. Saída: DataFrame alinhado ao índice de 'manhas'.
    """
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
    """Regra operacional transparente: probabilidade alta + pendência = agir cedo.

    Traduz a probabilidade em ação de fluxo para a reunião das 7h: o limiar
    de 0,35 marca alta provável (ação hoje) e o de 0,25 marca chance
    relevante (revisar/reavaliar); abaixo de 0,25 apenas se acompanha, e a
    pendência acionável (exame ou parecer) tem prioridade sobre o preparo
    genérico de alta, porque é o gargalo removível ainda pela manhã.
    """
    if p_hoje >= 0.35 and (exame or parecer):
        pend = "exame" if exame else "parecer"
        return f"PRIORIZAR {pend} até 10h — alta provável travada por pendência"
    if p_hoje >= 0.35:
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

    Entradas: internações (admissões e altas), modelo ajustado, data da
    manhã do painel, fila de espera opcional por especialidade e, quando
    disponível, os snapshots de manhãs com as pendências reais do dia.
    O resumo compara altas esperadas (soma das probabilidades) com a
    demanda esperada para expor o saldo de leitos por especialidade —
    é essa diferença, e não a ocupação isolada, que orienta a gestão.
    """
    data = pd.Timestamp(data)
    # Censo das 7h: admitidos até hoje e ainda não liberados antes de hoje.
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
    # Probabilidades e ações por paciente; a ordenação decrescente coloca
    # as altas mais prováveis no topo da lista de trabalho da manhã.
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

    # Uma linha por especialidade, sempre na mesma ordem e incluindo as
    # sem pacientes: o painel precisa mostrar também onde há folga.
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
