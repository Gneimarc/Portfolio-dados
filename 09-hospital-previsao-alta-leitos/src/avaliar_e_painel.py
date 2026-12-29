"""Pipeline completo: valida o método na base real, treina no hospital
simulado, monta o painel de exemplo, simula a intervenção e gera gráficos
+ 'docs/resultados.json'. Rode: 'python3 src/avaliar_e_painel.py'

Objetivo: reproduzir de ponta a ponta os números e gráficos do projeto —
validação do método na base real, desempenho no hospital simulado, painel
de exemplo, simulação da intervenção e consolidação dos resultados.
Entradas: 'dados/internacoes_simuladas.csv' e 'dados/manhas_simuladas.csv'
(gerados por 'dados/gerar_internacoes_simuladas.py') e o CSV da base real
do projeto vizinho de indicadores hospitalares.
Saídas: 'dados/painel_manha_exemplo.csv', 'dados/painel_resumo_exemplo.csv',
os quatro gráficos em 'imagens/' e 'docs/resultados.json' (também impresso).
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

# Import do núcleo vizinho sem exigir instalação do projeto como pacote:
# o pipeline roda a partir de qualquer diretório de trabalho.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from previsao_alta import (ESPECIALIDADES, LogisticaIRLS, calibracao,  # noqa: E402
                           expandir_manhas, features_real, features_sim,
                           metricas, montar_painel, preparar_real,
                           prever_horizonte)

RAIZ = Path(__file__).resolve().parents[1]
REAL_CSV = RAIZ.parent / "04-hospital-indicadores/dados/diabetes_internacoes.csv"
# Semente fixa: a divisão treino/teste da base real é reproduzível e os
# números publicados podem ser conferidos por terceiros.
rng = np.random.default_rng(42)


def avaliar_real() -> tuple[dict, pd.DataFrame, np.ndarray, np.ndarray]:
    """Validação do método: base real UCI (Projeto 4), divisão por internação.

    A divisão é por internação (70/30), nunca por manhã: manhãs do mesmo
    paciente nos dois lados vazariam informação e inflariam o desempenho.
    Saída: métricas e coeficientes, tabela de calibração e os vetores
    (real, previsto) do teste para os gráficos.
    """
    d = preparar_real(str(REAL_CSV))
    ordem = rng.permutation(len(d))
    corte = int(0.7 * len(d))
    treino = expandir_manhas(d.iloc[ordem[:corte]], "time_in_hospital")
    teste = expandir_manhas(d.iloc[ordem[corte:]], "time_in_hospital")
    Xtr, nomes = features_real(treino)
    Xte, _ = features_real(teste)
    modelo = LogisticaIRLS(ridge=1.0).fit(Xtr, treino["alta_hoje"].to_numpy(float))
    p = modelo.predict_proba(Xte)
    y = teste["alta_hoje"].to_numpy(float)
    # tempo restante: modelo vs. mediana histórica por dias já internado
    prev = prever_horizonte(modelo, teste, features_real)
    mediana = treino.groupby("dias_ja")["restante_real"].median()
    base = teste["dias_ja"].map(mediana).fillna(0).to_numpy(float)
    mae_modelo = float(np.mean(np.abs(prev["dias_restantes_esperados"] - teste["restante_real"])))
    mae_base = float(np.mean(np.abs(base - teste["restante_real"])))
    res = {"internacoes": int(len(d)), "manhas_teste": int(len(teste)),
           **metricas(y, p, corte=0.35),
           "mae_dias_restantes_modelo": round(mae_modelo, 3),
           "mae_dias_restantes_mediana": round(mae_base, 3),
           "coeficientes": {n: round(float(b), 3)
                            for n, b in zip(["intercepto"] + nomes, modelo.beta_)}}
    return res, calibracao(y, p), y, p


def treinar_simulado(manhas: pd.DataFrame):
    """Treina no 1º ano simulado, avalia no 2º (divisão temporal, sem vazamento).

    A divisão temporal reproduz o uso real (treinar no passado, prever o
    futuro) e expõe qualquer degradação do modelo ao longo do tempo.
    Saída: modelo ajustado, métricas com coeficientes, manhãs de teste com
    a probabilidade prevista e a tabela de calibração.
    """
    manhas = manhas.copy()
    manhas["data"] = pd.to_datetime(manhas["data"])
    limite = manhas["data"].min() + pd.Timedelta(days=365)
    treino, teste = manhas[manhas["data"] < limite], manhas[manhas["data"] >= limite]
    Xtr, nomes = features_sim(treino)
    modelo = LogisticaIRLS(ridge=1.0).fit(Xtr, treino["alta_hoje"].to_numpy(float))
    Xte, _ = features_sim(teste)
    p = modelo.predict_proba(Xte)
    y = teste["alta_hoje"].to_numpy(float)
    prev = prever_horizonte(modelo, teste, features_sim)
    # Tempo restante real de cada manhã de teste, para o erro absoluto
    # médio dos dias restantes esperados.
    restante_real = teste.groupby("id_internacao")["dias_ja"].transform("max") - teste["dias_ja"]
    res = {**metricas(y, p, corte=0.35),
           "mae_dias_restantes": round(float(np.mean(
               np.abs(prev["dias_restantes_esperados"] - restante_real))), 3),
           "coeficientes": {n: round(float(b), 3)
                            for n, b in zip(["intercepto"] + nomes, modelo.beta_)}}
    teste = teste.assign(p_alta_hoje=p)
    return modelo, res, teste, calibracao(y, p)


def simular_intervencao(teste: pd.DataFrame, internacoes: pd.DataFrame) -> dict:
    """Cenário declarado: painel das 7h prioriza quem tem p>=0,35.

    Premissas (sensibilidade no README): pendência resolvida de manhã
    antecipa a alta em 3h; sem pendência, preparo antecipado ganha 1h;
    higienização pré-agendada cai de ~90 para 45 min. Só contam altas
    reais daquele dia que o painel sinalizou (p>=0,35).

    Entradas: manhãs de teste com probabilidade prevista e internações com
    hora de alta e tempo de limpeza. Saída: indicadores diários do cenário
    (leitos prontos até 12h/14h, horas-leito antecipadas, espera evitada)
    com análise de sensibilidade da antecipação, mais as séries internas
    de hora do leito pronto usadas no gráfico de distribuição.
    """
    altas = teste[teste["alta_hoje"] == 1].merge(
        internacoes[["id_internacao", "hora_alta", "limpeza_min"]],
        on="id_internacao", how="left")
    dias = teste["data"].nunique()
    sinalizadas = altas[altas["p_alta_hoje"] >= 0.35].copy()
    antecipa = np.where((sinalizadas["exame_pendente"] == 1)
                        | (sinalizadas["parecer_pendente"] == 1), 3.0, 1.0)
    pronto_base = sinalizadas["hora_alta"] + sinalizadas["limpeza_min"] / 60
    pronto_int = sinalizadas["hora_alta"] - antecipa + 0.75
    horas_antecipadas = float((pronto_base - pronto_int).sum())
    # espera evitada: 80% das horas-leito antecipadas antes das 18h são
    # aproveitadas por quem aguarda no PS (premissa; sensibilidade 50–100%)
    admissoes_dia = len(internacoes) / internacoes["data_admissao"].nunique()
    sinalizados_total = int((teste["p_alta_hoje"] >= 0.35).sum())
    # Sensibilidade: metade, base e 1,5x da antecipação premissada, para o
    # leitor ver quanto da conclusão depende da premissa e não do modelo.
    sensibilidade = {}
    for rotulo, fator in [("antecipacao_metade", 0.5), ("antecipacao_base", 1.0),
                          ("antecipacao_1,5x", 1.5)]:
        pronto = sinalizadas["hora_alta"] - antecipa * fator + 0.75
        sensibilidade[rotulo] = {
            "horas_leito_antecipadas_dia": round(float((pronto_base - pronto).sum()) / dias, 1),
            "leitos_prontos_ate_14h_dia": round(float((pronto <= 14).sum()) / dias, 2)}
    return {
        "sinalizados_total_dia": round(sinalizados_total / dias, 1),
        "precisao_sinalizacao_pct": round(100 * len(sinalizadas) / sinalizados_total, 1),
        "sensibilidade_cenarios": sensibilidade,
        "altas_reais_dia": round(len(altas) / dias, 1),
        "altas_sinalizadas_p>=0,35_dia": round(len(sinalizadas) / dias, 1),
        "cobertura_sinalizacao_pct": round(100 * len(sinalizadas) / len(altas), 1),
        "leitos_prontos_ate_12h_base_dia": round(float((pronto_base <= 12).sum()) / dias, 2),
        "leitos_prontos_ate_12h_intervencao_dia": round(float((pronto_int <= 12).sum()) / dias, 2),
        "leitos_prontos_ate_14h_base_dia": round(float((pronto_base <= 14).sum()) / dias, 2),
        "leitos_prontos_ate_14h_intervencao_dia": round(float((pronto_int <= 14).sum()) / dias, 2),
        "horas_leito_antecipadas_dia": round(horas_antecipadas / dias, 1),
        "espera_evitada_horas_dia_premissa80": round(0.8 * horas_antecipadas / dias, 1),
        "espera_evitada_min_por_admissao": round(
            60 * 0.8 * horas_antecipadas / dias / admissoes_dia, 1),
        "_pronto_base": pronto_base, "_pronto_int": pronto_int,
    }


def graficos(cal_real, cal_sim, resumo_painel, interv, data_painel):
    """Gera os quatro gráficos do projeto em 'imagens/' (PNG, fundo Agg).

    Entradas: calibrações das bases real e simulada, resumo do painel de
    exemplo, resultado da intervenção simulada e data do painel. Backend
    'Agg' porque o pipeline roda sem interface gráfica (terminal/CI).
    """
    plt.rcParams.update({"figure.dpi": 130, "axes.grid": True, "grid.alpha": .3})
    # 1 calibração
    fig, ax = plt.subplots(figsize=(6.5, 4.5))
    ax.plot([0, 1], [0, 1], "--", color="gray", label="perfeita")
    ax.plot(cal_real["p_media"], cal_real["taxa_real"], "o-", label="base real (UCI)")
    ax.plot(cal_sim["p_media"], cal_sim["taxa_real"], "s-", label="hospital simulado")
    ax.set_xlabel("Probabilidade prevista de alta hoje"); ax.set_ylabel("Fração que teve alta")
    ax.set_title("Calibração por decil — '60%' significa ~60%?"); ax.legend()
    fig.tight_layout(); fig.savefig(RAIZ / "imagens/01_calibracao.png"); plt.close(fig)
    # 2 painel do dia
    r = resumo_painel.set_index("especialidade")
    fig, ax = plt.subplots(figsize=(8, 4.5))
    x = np.arange(len(r)); w = .27
    ax.bar(x - w, r["ocupados_7h"], w, label="ocupados às 7h")
    ax.bar(x, r["altas_esperadas_hoje"], w, label="altas esperadas hoje")
    ax.bar(x + w, r["demanda_esperada_admissoes"], w, label="demanda esperada")
    ax.set_xticks(x, r.index, rotation=20, ha="right"); ax.set_ylabel("leitos / pacientes")
    ax.set_title(f"Painel da manhã — {data_painel.date()} (exemplo simulado)"); ax.legend()
    fig.tight_layout(); fig.savefig(RAIZ / "imagens/02_painel_manha.png"); plt.close(fig)
    # 3 hora do leito pronto
    fig, ax = plt.subplots(figsize=(7, 4.5))
    bins = np.arange(8, 24.5, 1)
    ax.hist(interv["_pronto_base"], bins, alpha=.65, label="sem painel (alta tardia)")
    ax.hist(interv["_pronto_int"], bins, alpha=.65, label="com painel + priorização")
    ax.axvline(12, color="red", ls="--", label="meio-dia")
    ax.set_xlabel("Hora em que o leito fica pronto"); ax.set_ylabel("altas sinalizadas (ano de teste)")
    ax.set_title("Leito pronto mais cedo = menos boarding no PS"); ax.legend()
    fig.tight_layout(); fig.savefig(RAIZ / "imagens/03_leito_pronto.png"); plt.close(fig)
    # 4 saldo por especialidade
    fig, ax = plt.subplots(figsize=(7, 4.2))
    cores = ["#c0392b" if v < 0 else "#1e8449" for v in r["saldo_esperado_hoje"]]
    ax.barh(r.index, r["saldo_esperado_hoje"], color=cores); ax.axvline(0, color="k")
    ax.set_xlabel("altas esperadas − demanda esperada (leitos)")
    ax.set_title("Onde aperta hoje? Saldo esperado por especialidade")
    fig.tight_layout(); fig.savefig(RAIZ / "imagens/04_saldo_especialidade.png"); plt.close(fig)


def main():
    """Executa o pipeline completo e grava painel, gráficos e resultados.

    Sem argumentos: caminhos são resolvidos a partir da raiz do projeto,
    para o comando 'python3 src/avaliar_e_painel.py' funcionar de qualquer
    diretório. Imprime o JSON de resultados ao final para conferência.
    """
    inter = pd.read_csv(RAIZ / "dados/internacoes_simuladas.csv",
                        parse_dates=["data_admissao", "data_alta"])
    manhas = pd.read_csv(RAIZ / "dados/manhas_simuladas.csv", parse_dates=["data"])

    real, cal_real, _, _ = avaliar_real()
    modelo, sim, teste, cal_sim = treinar_simulado(manhas)
    interv = simular_intervencao(teste, inter)

    # painel de exemplo: segunda-feira mais ocupada do último trimestre
    censo = manhas.groupby("data").size()
    segundas = censo[(censo.index >= censo.index.max() - pd.Timedelta(days=90))
                     & (censo.index.dayofweek == 0)]
    data_painel = segundas.idxmax()
    pacientes, resumo = montar_painel(inter, modelo, data_painel, manhas=manhas)
    cols = ["id_internacao", "especialidade", "idade", "dias_ja", "gravidade",
            "exame_pendente", "parecer_pendente", "p_alta_hoje",
            "p_alta_ate_amanha", "dias_restantes_esperados", "acao"]
    painel = pacientes[cols].copy()
    for c in ["p_alta_hoje", "p_alta_ate_amanha", "dias_restantes_esperados"]:
        painel[c] = painel[c].round(3)
    painel.to_csv(RAIZ / "dados/painel_manha_exemplo.csv", index=False)
    resumo.to_csv(RAIZ / "dados/painel_resumo_exemplo.csv", index=False)

    # Acerto agregado: altas esperadas vs. reais por dia (ano de teste).
    # Para a gestão, o erro diário total importa tanto quanto a AUC por
    # paciente: é ele que dimensiona leitos e equipes.
    por_dia = teste.groupby("data").agg(esperado=("p_alta_hoje", "sum"),
                                        real=("alta_hoje", "sum"))
    agregado = {"mae_altas_dia": round(float(np.abs(
                    por_dia["esperado"] - por_dia["real"]).mean()), 2),
                "altas_reais_media_dia": round(float(por_dia["real"].mean()), 1),
                "correlacao_esperado_real": round(float(
                    por_dia["esperado"].corr(por_dia["real"])), 3)}

    graficos(cal_real, cal_sim, resumo, interv, data_painel)
    # Consolidação única dos números do projeto: tudo o que é citado fora
    # do código sai deste dicionário, evitando divergência entre artefatos.
    resultados = {
        "base_real_uci": real, "hospital_simulado": sim, "agregado_diario": agregado,
        "intervencao_simulada": {k: v for k, v in interv.items() if not k.startswith("_")},
        "painel_exemplo": {"data": str(data_painel.date()),
                           "resumo": resumo.to_dict("records")},
        "simulado": {"internacoes": int(len(inter)),
                     "permanencia_media_por_especialidade":
                         inter.groupby("especialidade")["permanencia_dias"].mean().round(2).to_dict(),
                     "hora_media_alta": round(float(inter["hora_alta"].mean()), 2)},
    }
    (RAIZ / "docs/resultados.json").write_text(
        json.dumps(resultados, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(resultados, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
