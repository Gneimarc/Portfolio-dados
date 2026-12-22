"""Projeto 5 — Laboratórios/metrologia: incerteza de medição e calibração.

Executa, sobre os dados SIMULADOS de ../dados/ (gerar antes com
dados/gerar_dados_simulados.py):

  1. Orçamento de incerteza no espírito do GUM (JCGM 100): Tipo A e B,
     coeficientes de sensibilidade, incerteza combinada uc, graus de
     liberdade efetivos (Welch–Satterthwaite), fator k (t de Student, 95%)
     e incerteza expandida U. Tabela de contribuições percentuais.
  2. Erro normalizado En e decisão de aceitação contra o MPE, com banda
     de guarda (guard band) igual a U.
  3. Estudo R&R cruzado (ANOVA, componentes de variância, %GRR, ndc).
  4. Carta de controle do padrão de verificação + deriva (regressão) e
     regra de decisão do intervalo de calibração.
  5. Monte Carlo (GUM Supplement 1, JCGM 101) x método analítico.

Saídas: imagens/*.png e docs/resultados.json. Todos os números são de
dados simulados declarados — método real, valores de estudo.
"""
import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DADOS = os.path.join(BASE, "dados")
IMG = os.path.join(BASE, "imagens")
DOCS = os.path.join(BASE, "docs")
os.makedirs(IMG, exist_ok=True)
os.makedirs(DOCS, exist_ok=True)

MPE = 0.50          # erro máximo admissível do termômetro, em °C (±)
RESOLUCAO = 0.01    # resolução do mostrador, em °C


# --------------------------------------------------------------------------
# 1) Orçamento de incerteza (GUM)
# --------------------------------------------------------------------------
def orcamento_incerteza(erros):
    """Monta o orçamento. Modelo: E = indicação - referência + correções,
    todos os coeficientes de sensibilidade c_i = 1 (modelo aditivo)."""
    n = len(erros)
    erro_medio = float(np.mean(erros))
    s = float(np.std(erros, ddof=1))

    # Cada fonte: nome, tipo, valor de entrada, divisor/distribuição,
    # incerteza-padrão u, coeficiente c, graus de liberdade.
    fontes = [
        # Tipo A: repetibilidade das 10 leituras -> u = s/sqrt(n), gl = n-1
        ("Repetibilidade (Tipo A)", "A", s, np.sqrt(n), s / np.sqrt(n), 1.0, n - 1),
        # Tipo B: certificado do PRT, U=0,04 °C com k=2 -> u = U/k
        ("Padrão de referência (certificado)", "B", 0.04, 2.0, 0.04 / 2, 1.0, 50),
        # Tipo B retangular: u = semi-amplitude/sqrt(3)
        ("Uniformidade do banho (±0,06)", "B", 0.06, np.sqrt(3), 0.06 / np.sqrt(3), 1.0, np.inf),
        ("Estabilidade do banho (±0,04)", "B", 0.04, np.sqrt(3), 0.04 / np.sqrt(3), 1.0, np.inf),
        ("Resolução 0,01 °C (±0,005)", "B", RESOLUCAO / 2, np.sqrt(3),
         (RESOLUCAO / 2) / np.sqrt(3), 1.0, np.inf),
        ("Deriva do padrão desde a calibração (±0,03)", "B", 0.03, np.sqrt(3),
         0.03 / np.sqrt(3), 1.0, np.inf),
        ("Imersão/condução na haste (±0,05)", "B", 0.05, np.sqrt(3),
         0.05 / np.sqrt(3), 1.0, np.inf),
    ]
    # Incerteza combinada: raiz da soma dos quadrados de (c_i * u_i),
    # supondo fontes não correlacionadas (hipótese declarada no README).
    contrib = np.array([(c * u) ** 2 for *_, u, c, _gl in
                        [(f[0], f[1], f[2], f[3], f[4], f[5], f[6]) for f in fontes]])
    uc = float(np.sqrt(contrib.sum()))

    # Welch–Satterthwaite: gl efetivos só "pesam" onde gl é finito.
    denominador = sum((c * u) ** 4 / gl for *_, u, c, gl in
                      [(f[0], f[1], f[2], f[3], f[4], f[5], f[6]) for f in fontes]
                      if np.isfinite(gl))
    gl_ef = float(uc ** 4 / denominador) if denominador > 0 else float("inf")
    k = float(stats.t.ppf(0.975, gl_ef))     # ~95% de abrangência
    U = k * uc

    tabela = [{
        "fonte": nome, "tipo": tipo, "entrada": round(float(entrada), 4),
        "divisor": round(float(div), 4), "u": round(float(u), 5),
        "c": c, "gl": (None if np.isinf(gl) else int(gl)),
        "contribuicao_pct": round(100 * float((c * u) ** 2 / uc ** 2), 1),
    } for nome, tipo, entrada, div, u, c, gl in fontes]
    tabela.sort(key=lambda d: -d["contribuicao_pct"])

    return {
        "n_leituras": n, "erro_medio_c": round(erro_medio, 4),
        "desvio_padrao_c": round(s, 4), "uc_c": round(uc, 4),
        "gl_efetivos": round(gl_ef, 1), "k": round(k, 3),
        "U_expandida_c": round(U, 4),
        "resultado": f"erro = {erro_medio:+.2f} °C ± {U:.2f} °C (k={k:.2f}, ~95%)",
        "tur_mpe_sobre_U": round(MPE / U, 2),
        "tabela": tabela,
    }


# --------------------------------------------------------------------------
# 2) En e aceitação com banda de guarda
# --------------------------------------------------------------------------
def en_e_aceitacao(df):
    """En = |E_lab - E_ref| / sqrt(U_lab² + U_ref²); |En| <= 1 satisfatório.
    Aceitação (regra com banda de guarda = U): aprova se |erro| + U <= MPE;
    reprova se |erro| - U > MPE; entre os dois, zona condicional."""
    linhas = []
    for _, r in df.iterrows():
        en = abs(r.erro_lab_c - r.erro_ref_c) / np.sqrt(r.U_lab_c**2 + r.U_ref_c**2)
        if abs(r.erro_lab_c) + r.U_lab_c <= r.mpe_c:
            decisao = "APROVADO"
        elif abs(r.erro_lab_c) - r.U_lab_c > r.mpe_c:
            decisao = "REPROVADO"
        else:
            decisao = "CONDICIONAL (risco compartilhado)"
        linhas.append({
            "instrumento": r.instrumento, "erro_c": float(r.erro_lab_c),
            "U_c": float(r.U_lab_c), "En": round(float(en), 2),
            "en_satisfatorio": bool(en <= 1), "decisao_mpe": decisao,
        })
    return linhas


# --------------------------------------------------------------------------
# 3) R&R cruzado por ANOVA (componentes de variância)
# --------------------------------------------------------------------------
def estudo_rr(df):
    """Modelo aleatório cruzado: peça, operador, interação, repetibilidade.
    Componentes estimados pelos quadrados médios esperados (AIAG MSA)."""
    ops = df.operador.unique(); pecas = df.instrumento.unique()
    a, b = len(ops), len(pecas)
    r = len(df) // (a * b)                      # réplicas por célula
    media = df.erro_c.mean()
    m_op = df.groupby("operador").erro_c.mean()
    m_pc = df.groupby("instrumento").erro_c.mean()
    m_cel = df.groupby(["operador", "instrumento"]).erro_c.mean()

    ss_op = b * r * float(((m_op - media) ** 2).sum())
    ss_pc = a * r * float(((m_pc - media) ** 2).sum())
    ss_int = 0.0
    for (op, pc), m in m_cel.items():
        ss_int += r * (m - m_op[op] - m_pc[pc] + media) ** 2
    ss_erro = 0.0
    for (op, pc), grupo in df.groupby(["operador", "instrumento"]):
        ss_erro += float(((grupo.erro_c - m_cel[(op, pc)]) ** 2).sum())

    ms_op = ss_op / (a - 1); ms_pc = ss_pc / (b - 1)
    ms_int = ss_int / ((a - 1) * (b - 1)); ms_erro = ss_erro / (a * b * (r - 1))

    # Componentes (truncados em zero, convenção do MSA):
    var_rep = ms_erro
    var_int = max((ms_int - ms_erro) / r, 0.0)
    var_op = max((ms_op - ms_int) / (b * r), 0.0)
    var_pc = max((ms_pc - ms_int) / (a * r), 0.0)
    var_grr = var_rep + var_op + var_int
    var_total = var_grr + var_pc
    sigma_grr, sigma_pc = np.sqrt(var_grr), np.sqrt(var_pc)
    tolerancia = 2 * MPE                        # faixa total: -0,50 a +0,50

    return {
        "operadores": a, "instrumentos": b, "replicas": r,
        "sigma_repetibilidade_c": round(float(np.sqrt(var_rep)), 4),
        "sigma_operador_c": round(float(np.sqrt(var_op)), 4),
        "sigma_interacao_c": round(float(np.sqrt(var_int)), 4),
        "sigma_grr_c": round(float(sigma_grr), 4),
        "sigma_peca_c": round(float(sigma_pc), 4),
        "pct_grr_tolerancia_6sigma": round(100 * 6 * sigma_grr / tolerancia, 1),
        "pct_grr_variacao_total": round(100 * sigma_grr / np.sqrt(var_total), 1),
        "ndc": int(1.41 * sigma_pc / sigma_grr) if sigma_grr > 0 else None,
        "leitura": ("<10% da tolerância: excelente; 10–30%: aceitável conforme "
                    "custo/criticidade; >30%: melhorar o sistema de medição (AIAG)."),
    }


# --------------------------------------------------------------------------
# 4) Carta de controle + deriva do padrão de verificação
# --------------------------------------------------------------------------
def carta_e_deriva(df):
    """Limites pela linha de base (12 primeiros meses): média ± 3s.
    Deriva por regressão linear nos 24 meses; regra de intervalo: a deriva
    projetada no intervalo não deve passar de 1/3 do MPE do instrumento
    calibrado (critério interno declarado, não norma)."""
    base = df.iloc[:12].valor_c
    centro, s_base = float(base.mean()), float(base.std(ddof=1))
    lsc, lic = centro + 3 * s_base, centro - 3 * s_base
    fora = df[(df.valor_c > lsc) | (df.valor_c < lic)].mes.tolist()

    reg = stats.linregress(df.mes, df.valor_c)
    deriva_mes = float(reg.slope)
    limite_deriva = MPE / 3
    meses_ate_limite = limite_deriva / deriva_mes if deriva_mes > 0 else float("inf")
    # Intervalo recomendado: maior dos prazos padrão que mantém a deriva
    # projetada abaixo do limite, com teto de 12 meses.
    intervalo = 12
    for candidato in (12, 6, 3):
        if deriva_mes * candidato <= limite_deriva:
            intervalo = candidato
            break
    else:
        intervalo = 3
    return {
        "linha_base_meses": 12, "centro_c": round(centro, 4),
        "s_base_c": round(s_base, 4), "lic_c": round(lic, 4),
        "lsc_c": round(lsc, 4), "meses_fora_dos_limites": [int(m) for m in fora],
        "deriva_c_por_mes": round(deriva_mes, 5),
        "deriva_c_por_ano": round(12 * deriva_mes, 4),
        "p_valor_deriva": float(reg.pvalue),
        "limite_deriva_c": round(limite_deriva, 4),
        "meses_ate_limite_deriva": round(float(meses_ate_limite), 1),
        "intervalo_recomendado_meses": intervalo,
    }, (centro, lic, lsc, reg)


# --------------------------------------------------------------------------
# 5) Monte Carlo (GUM Supplement 1)
# --------------------------------------------------------------------------
def monte_carlo(erros, orc, n_sim=200_000, semente=7):
    """Propaga as distribuições de entrada: Tipo A ~ Normal(0, s/sqrt(n));
    certificado ~ Normal(0, U/k); retangulares ~ Uniforme(-a, +a).
    Compara desvio-padrão e intervalo de 95% com uc e U analíticos."""
    rng = np.random.default_rng(semente)
    s = float(np.std(erros, ddof=1)); n = len(erros)
    amostras = (
        rng.normal(0, s / np.sqrt(n), n_sim)
        + rng.normal(0, 0.04 / 2, n_sim)
        + rng.uniform(-0.06, 0.06, n_sim)
        + rng.uniform(-0.04, 0.04, n_sim)
        + rng.uniform(-RESOLUCAO / 2, RESOLUCAO / 2, n_sim)
        + rng.uniform(-0.03, 0.03, n_sim)
        + rng.uniform(-0.05, 0.05, n_sim)
    )
    erro = orc["erro_medio_c"] + amostras
    lo, hi = np.percentile(erro, [2.5, 97.5])
    return {
        "n_simulacoes": n_sim,
        "media_c": round(float(erro.mean()), 4),
        "desvio_padrao_c": round(float(erro.std(ddof=1)), 4),
        "intervalo_95_c": [round(float(lo), 4), round(float(hi), 4)],
        "semi_largura_95_c": round(float((hi - lo) / 2), 4),
        "uc_analitico_c": orc["uc_c"], "U_analitico_c": orc["U_expandida_c"],
    }, erro


# --------------------------------------------------------------------------
# Gráficos
# --------------------------------------------------------------------------
def graficos(orc, aceitacao, rr, df_padrao, carta, mc, amostras_mc):
    # 1) Contribuições do orçamento
    tab = orc["tabela"]
    fig, ax = plt.subplots(figsize=(8, 4.2))
    ax.barh([t["fonte"] for t in tab][::-1],
            [t["contribuicao_pct"] for t in tab][::-1], color="#2a7f9e")
    ax.set_xlabel("Contribuição para uc² (%)")
    ax.set_title("Orçamento de incerteza — onde está a incerteza (T-042, 50 °C)")
    for i, t in enumerate(tab[::-1]):
        ax.text(t["contribuicao_pct"] + 0.5, i, f"{t['contribuicao_pct']:.1f}%",
                va="center", fontsize=9)
    fig.tight_layout(); fig.savefig(f"{IMG}/01_orcamento_contribuicoes.png", dpi=150)
    plt.close(fig)

    # 2) Erro ± U contra o MPE
    fig, ax = plt.subplots(figsize=(8, 4.2))
    xs = [a["instrumento"] for a in aceitacao]
    ax.errorbar(xs, [a["erro_c"] for a in aceitacao],
                yerr=[a["U_c"] for a in aceitacao], fmt="o", capsize=5,
                color="#2a7f9e", ecolor="#555555")
    ax.axhline(MPE, color="#c0392b", ls="--", label="MPE +0,50 °C")
    ax.axhline(-MPE, color="#c0392b", ls="--", label="MPE −0,50 °C")
    ax.axhline(0, color="black", lw=0.8)
    ax.set_ylabel("Erro (°C) ± U (k≈2)")
    ax.set_title("Aceitação de instrumentos: erro ± U contra o MPE")
    ax.legend(fontsize=8)
    fig.tight_layout(); fig.savefig(f"{IMG}/02_aceitacao_mpe.png", dpi=150)
    plt.close(fig)

    # 3) Componentes do R&R
    rotulos = ["Repetibilidade", "Operador", "Interação", "Peça (instrumento)"]
    valores = [rr["sigma_repetibilidade_c"], rr["sigma_operador_c"],
               rr["sigma_interacao_c"], rr["sigma_peca_c"]]
    fig, ax = plt.subplots(figsize=(8, 4.2))
    ax.bar(rotulos, valores, color=["#2a7f9e", "#5aa469", "#e0a458", "#888888"])
    ax.set_ylabel("Desvio-padrão (°C)")
    ax.set_title(f"R&R: componentes de variância (%GRR tolerância = "
                 f"{rr['pct_grr_tolerancia_6sigma']:.1f}%)")
    fig.tight_layout(); fig.savefig(f"{IMG}/03_rr_componentes.png", dpi=150)
    plt.close(fig)

    # 4) Carta de controle + deriva
    centro, lic, lsc, reg = carta
    fig, ax = plt.subplots(figsize=(8, 4.4))
    ax.plot(df_padrao.mes, df_padrao.valor_c, "o-", color="#2a7f9e", ms=4,
            label="Padrão de verificação")
    ax.plot(df_padrao.mes, reg.intercept + reg.slope * df_padrao.mes,
            color="#c0392b", ls="--",
            label=f"Deriva ajustada ({reg.slope:+.4f} °C/mês)")
    ax.axhline(centro, color="black", lw=0.8, label="Centro (base 12 meses)")
    ax.axhline(lsc, color="#c0392b", lw=1, label="LSC/LIC (±3s da base)")
    ax.axhline(lic, color="#c0392b", lw=1)
    ax.axvline(12.5, color="gray", ls=":", lw=1)
    ax.set_xlabel("Mês"); ax.set_ylabel("Valor do padrão (°C)")
    ax.set_title("Carta de controle do padrão de verificação (24 meses)")
    ax.legend(fontsize=8)
    fig.tight_layout(); fig.savefig(f"{IMG}/04_carta_controle_deriva.png", dpi=150)
    plt.close(fig)

    # 5) Monte Carlo x analítico
    fig, ax = plt.subplots(figsize=(8, 4.2))
    ax.hist(amostras_mc, bins=80, density=True, color="#bcd9e5",
            edgecolor="#2a7f9e", lw=0.3, label="Monte Carlo (200 mil)")
    x = np.linspace(amostras_mc.min(), amostras_mc.max(), 400)
    ax.plot(x, stats.norm.pdf(x, mc["media_c"], mc["uc_analitico_c"]),
            color="#c0392b", lw=2, label="Normal analítica (uc do GUM)")
    lo, hi = mc["intervalo_95_c"]
    ax.axvline(lo, color="black", ls="--", lw=1)
    ax.axvline(hi, color="black", ls="--", lw=1, label="Intervalo 95% (MC)")
    ax.set_xlabel("Erro do T-042 (°C)"); ax.set_ylabel("Densidade")
    ax.set_title("Monte Carlo (GUM Suppl. 1) x método analítico")
    ax.legend(fontsize=8)
    fig.tight_layout(); fig.savefig(f"{IMG}/05_monte_carlo.png", dpi=150)
    plt.close(fig)


def main():
    leituras = pd.read_csv(f"{DADOS}/leituras_ponto_50c.csv")
    erros = leituras.erro_c.to_numpy(dtype=float)
    orc = orcamento_incerteza(erros)

    aceitacao = en_e_aceitacao(pd.read_csv(f"{DADOS}/instrumentos_aceitacao.csv"))
    rr = estudo_rr(pd.read_csv(f"{DADOS}/estudo_rr.csv"))
    df_padrao = pd.read_csv(f"{DADOS}/padrao_verificacao.csv")
    deriva, carta = carta_e_deriva(df_padrao)
    mc, amostras = monte_carlo(erros, orc)

    graficos(orc, aceitacao, rr, df_padrao, carta, mc, amostras)

    resultados = {
        "aviso": "Dados SIMULADOS (semente 42) — método real, valores de estudo.",
        "orcamento_incerteza": orc,
        "en_e_aceitacao": aceitacao,
        "estudo_rr": rr,
        "carta_controle_deriva": deriva,
        "monte_carlo": mc,
    }
    with open(f"{DOCS}/resultados.json", "w", encoding="utf-8") as f:
        json.dump(resultados, f, ensure_ascii=False, indent=2)

    print(orc["resultado"], f"| uc={orc['uc_c']} °C, gl_ef={orc['gl_efetivos']}, "
          f"k={orc['k']}, TUR={orc['tur_mpe_sobre_U']}")
    print("Maior contribuição:", orc["tabela"][0]["fonte"],
          orc["tabela"][0]["contribuicao_pct"], "%")
    print("En:", {a["instrumento"]: a["En"] for a in aceitacao})
    print("Decisões:", {a["instrumento"]: a["decisao_mpe"] for a in aceitacao})
    print(f"R&R: %GRR tolerância={rr['pct_grr_tolerancia_6sigma']}%, "
          f"%variação total={rr['pct_grr_variacao_total']}%, ndc={rr['ndc']}")
    print(f"Deriva: {deriva['deriva_c_por_mes']} °C/mês "
          f"(p={deriva['p_valor_deriva']:.2g}), fora dos limites: "
          f"{deriva['meses_fora_dos_limites']}, intervalo recomendado: "
          f"{deriva['intervalo_recomendado_meses']} meses")
    print(f"Monte Carlo: dp={mc['desvio_padrao_c']} °C, semi-largura 95%="
          f"{mc['semi_largura_95_c']} °C x U analítico={mc['U_analitico_c']} °C")


if __name__ == "__main__":
    main()
