"""Análise de incerteza de medição e calibração (laboratórios/metrologia).

Objetivo
--------
Executar, de ponta a ponta, as cinco análises que sustentam a decisão de
calibração de um laboratório de temperatura:

  1. Orçamento de incerteza no espírito do GUM (JCGM 100): fontes Tipo A
     e Tipo B, coeficientes de sensibilidade, incerteza combinada uc,
     graus de liberdade efetivos (Welch–Satterthwaite), fator de
     abrangência k (t de Student, ~95%) e incerteza expandida U, com a
     tabela de contribuições percentuais de cada fonte.
  2. Erro normalizado En (comparação interlaboratorial) e decisão de
     aceitação contra o erro máximo admissível (MPE), com banda de
     guarda (guard band) igual a U.
  3. Estudo R&R cruzado por ANOVA: componentes de variância, %GRR em
     relação à tolerância e à variação total, e número de categorias
     distintas (ndc).
  4. Carta de controle do padrão de verificação, estimativa da deriva
     por regressão linear e regra de decisão do intervalo de calibração.
  5. Propagação por Monte Carlo (GUM Supplement 1, JCGM 101) confrontada
     com o método analítico do item 1, como verificação independente.

Entradas
--------
Arquivos CSV simulados e declarados, gerados previamente por
'dados/gerar_dados_simulados.py' (semente 42) e lidos da pasta 'dados/':
'leituras_ponto_50c.csv', 'instrumentos_aceitacao.csv', 'estudo_rr.csv'
e 'padrao_verificacao.csv'. O método é o aplicado em laboratório real;
os valores de entrada são simulados porque não há base pública de
calibrações com orçamento de incerteza completo.

Saídas
------
Cinco gráficos em 'imagens/' ('01_orcamento_contribuicoes.png',
'02_aceitacao_mpe.png', '03_rr_componentes.png',
'04_carta_controle_deriva.png' e '05_monte_carlo.png'), o resumo
numérico completo em 'docs/resultados.json' e um relatório resumido no
terminal. As pastas de saída são criadas se não existirem.

Uso: 'python3 src/analise_metrologia.py'
"""
import json
import os

import matplotlib
# Backend 'Agg': renderização sem interface gráfica, para o script rodar
# em servidor/CI e gravar os PNGs sem depender de display.
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats

# Caminhos derivados da localização do próprio arquivo: o script funciona
# a partir de qualquer diretório de trabalho, sem caminho absoluto fixo.
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DADOS = os.path.join(BASE, "dados")
IMG = os.path.join(BASE, "imagens")
DOCS = os.path.join(BASE, "docs")
os.makedirs(IMG, exist_ok=True)
os.makedirs(DOCS, exist_ok=True)

# Parâmetros do instrumento principal (termômetro digital T-042). Ficam
# como constantes nomeadas porque são premissas do cenário: mudá-los muda
# a decisão de aceitação e a regra de intervalo, não só a apresentação.
MPE = 0.50          # erro máximo admissível do termômetro, em °C (±)
RESOLUCAO = 0.01    # resolução do mostrador, em °C


# --------------------------------------------------------------------------
# 1) Orçamento de incerteza (GUM)
# --------------------------------------------------------------------------
def orcamento_incerteza(erros):
    """Monta o orçamento de incerteza do erro do T-042 no ponto de 50 °C.

    Modelo de medição aditivo: E = indicação - referência + correções,
    portanto todos os coeficientes de sensibilidade c_i valem 1 e cada
    fonte entra na combinação com seu próprio desvio-padrão.

    Parâmetros
    ----------
    erros : array-like de float
        Erros das repetições (indicação - referência), em °C. Alimentam a
        avaliação Tipo A e o erro médio reportado.

    Retorno
    -------
    dict com erro médio, desvio-padrão das leituras, incerteza combinada
    uc, graus de liberdade efetivos, fator k, incerteza expandida U, a
    frase de resultado formatada, a razão TUR (MPE/U) e a tabela de
    fontes ordenada da maior para a menor contribuição percentual.
    """
    n = len(erros)
    erro_medio = float(np.mean(erros))
    # ddof=1: desvio-padrão amostral (divisor n-1), estimador não viesado
    # da dispersão das leituras — é o s da avaliação Tipo A do GUM.
    s = float(np.std(erros, ddof=1))

    # Cada fonte: nome, tipo, valor de entrada, divisor/distribuição,
    # incerteza-padrão u, coeficiente c, graus de liberdade.
    # A conversão para incerteza-padrão segue a distribuição assumida:
    # certificado com U e k conhecidos divide por k; limites declarados
    # como ±a sem nível de confiança são tratados como distribuição
    # retangular, cuja variância é a²/3 (divisor raiz de 3). Fontes
    # retangulares têm graus de liberdade infinitos por convenção do GUM,
    # pois o limite é tomado como exato; o certificado entra com 50 gl,
    # valor típico de calibração de padrão de referência.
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
    # A soma em quadratura é o ponto central do método: fontes pequenas
    # pesam pouco, e reduzir a maior contribuição é o que de fato reduz U.
    contrib = np.array([(c * u) ** 2 for *_, u, c, _gl in
                        [(f[0], f[1], f[2], f[3], f[4], f[5], f[6]) for f in fontes]])
    uc = float(np.sqrt(contrib.sum()))

    # Welch–Satterthwaite: gl efetivos só "pesam" onde gl é finito.
    # Fontes com gl infinito não entram no denominador; se nenhuma fonte
    # tivesse gl finito, a distribuição de saída seria normal e k viria
    # do limite da t com gl infinito.
    denominador = sum((c * u) ** 4 / gl for *_, u, c, gl in
                      [(f[0], f[1], f[2], f[3], f[4], f[5], f[6]) for f in fontes]
                      if np.isfinite(gl))
    gl_ef = float(uc ** 4 / denominador) if denominador > 0 else float("inf")
    # k da t de Student bilateral a 95%: com gl efetivos altos, k ≈ 2;
    # com poucas repetições dominando o orçamento, k cresce e penaliza a
    # escassez de dados, como deve ser.
    k = float(stats.t.ppf(0.975, gl_ef))     # ~95% de abrangência
    U = k * uc

    # Tabela de contribuições: percentual de cada fonte em uc² (não em
    # uc), porque é em variância que as fontes se somam. Ordenada da
    # maior para a menor para leitura direta de onde investir em melhoria.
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
        # TUR (test uncertainty ratio): quantas vezes o MPE comporta U.
        # TUR baixo significa decisão de aceitação frágil, mesmo com
        # erro aparentemente dentro do limite.
        "tur_mpe_sobre_U": round(MPE / U, 2),
        "tabela": tabela,
    }


# --------------------------------------------------------------------------
# 2) En e aceitação com banda de guarda
# --------------------------------------------------------------------------
def en_e_aceitacao(df):
    """Calcula o erro normalizado En e a decisão de aceitação por instrumento.

    En = |E_lab - E_ref| / sqrt(U_lab² + U_ref²); |En| <= 1 é satisfatório
    porque a divergência entre laboratório e referência cabe nas
    incertezas declaradas pelos dois. En acima de 1 indica problema no
    processo de medição, ainda que o erro esteja dentro do MPE.

    Aceitação com banda de guarda igual a U (regra de decisão declarada):
    aprova se |erro| + U <= MPE (mesmo no pior caso dentro da incerteza,
    o instrumento está dentro do limite); reprova se |erro| - U > MPE
    (mesmo no melhor caso, está fora); entre os dois fica a zona
    condicional, de risco compartilhado entre laboratório e cliente.

    Parâmetros
    ----------
    df : pandas.DataFrame
        Uma linha por instrumento, com as colunas 'instrumento',
        'erro_lab_c', 'U_lab_c', 'erro_ref_c', 'U_ref_c' e 'mpe_c'.

    Retorno
    -------
    list[dict], um dicionário por instrumento, na ordem da entrada.
    """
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
    """Estima os componentes de variância do sistema de medição (R&R).

    Modelo aleatório cruzado: peça, operador, interação operador×peça e
    repetibilidade. Os componentes são estimados pelos quadrados médios
    esperados da ANOVA, conforme o manual AIAG MSA; o método da ANOVA é
    preferido ao método da média e amplitude porque separa a interação,
    que o método simplificado mistura aos demais efeitos.

    Parâmetros
    ----------
    df : pandas.DataFrame
        Medições do desenho cruzado, com colunas 'operador',
        'instrumento' (a peça) e 'erro_c'. O desenho deve ser balanceado:
        mesmo número de réplicas em todas as células operador×peça.

    Retorno
    -------
    dict com os desvios-padrão de cada componente, o sigma de GRR
    (repetibilidade + reprodutibilidade), %GRR sobre a tolerância
    (critério de 6 sigma) e sobre a variação total, o ndc e a faixa de
    leitura dos critérios do AIAG.
    """
    ops = df.operador.unique(); pecas = df.instrumento.unique()
    a, b = len(ops), len(pecas)
    r = len(df) // (a * b)                      # réplicas por célula
    media = df.erro_c.mean()
    m_op = df.groupby("operador").erro_c.mean()
    m_pc = df.groupby("instrumento").erro_c.mean()
    m_cel = df.groupby(["operador", "instrumento"]).erro_c.mean()

    # Somas de quadrados da ANOVA de dois fatores com interação. Cada SS
    # mede quanto as médias daquele fator se afastam da média geral,
    # ponderado pelo número de observações por média.
    ss_op = b * r * float(((m_op - media) ** 2).sum())
    ss_pc = a * r * float(((m_pc - media) ** 2).sum())
    # Interação: resíduo da média da célula depois de removidos os
    # efeitos principais de operador e peça. Interação relevante indica
    # que um operador mede certas peças sistematicamente diferente.
    ss_int = 0.0
    for (op, pc), m in m_cel.items():
        ss_int += r * (m - m_op[op] - m_pc[pc] + media) ** 2
    # Erro puro: dispersão das réplicas dentro de cada célula — é a
    # repetibilidade, o piso de ruído do sistema de medição.
    ss_erro = 0.0
    for (op, pc), grupo in df.groupby(["operador", "instrumento"]):
        ss_erro += float(((grupo.erro_c - m_cel[(op, pc)]) ** 2).sum())

    # Quadrados médios: SS dividido pelos respectivos graus de liberdade.
    ms_op = ss_op / (a - 1); ms_pc = ss_pc / (b - 1)
    ms_int = ss_int / ((a - 1) * (b - 1)); ms_erro = ss_erro / (a * b * (r - 1))

    # Componentes (truncados em zero, convenção do MSA):
    # cada componente é a diferença entre quadrados médios dividida pelo
    # número de observações que compõem a média correspondente. Estimativa
    # negativa é artefato amostral de componente pequeno e é truncada em
    # zero, pois variância negativa não tem interpretação física.
    var_rep = ms_erro
    var_int = max((ms_int - ms_erro) / r, 0.0)
    var_op = max((ms_op - ms_int) / (b * r), 0.0)
    var_pc = max((ms_pc - ms_int) / (a * r), 0.0)
    # GRR reúne tudo que é do sistema de medição (equipamento + operador);
    # a variação de peça é do processo/instrumentos medidos, não do método.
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
        # %GRR da tolerância com 6 sigma: compara a dispersão do sistema
        # de medição com a faixa que ele precisa julgar (o MPE bilateral).
        "pct_grr_tolerancia_6sigma": round(100 * 6 * sigma_grr / tolerancia, 1),
        "pct_grr_variacao_total": round(100 * sigma_grr / np.sqrt(var_total), 1),
        # ndc: quantas categorias distintas o sistema distingue entre as
        # peças; o fator 1,41 (raiz de 2) vem da definição do AIAG e o
        # truncamento para inteiro é parte da convenção de reporte.
        "ndc": int(1.41 * sigma_pc / sigma_grr) if sigma_grr > 0 else None,
        "leitura": ("<10% da tolerância: excelente; 10–30%: aceitável conforme "
                    "custo/criticidade; >30%: melhorar o sistema de medição (AIAG)."),
    }


# --------------------------------------------------------------------------
# 4) Carta de controle + deriva do padrão de verificação
# --------------------------------------------------------------------------
def carta_e_deriva(df):
    """Carta de controle do padrão de verificação e regra de intervalo.

    Limites de controle pela linha de base (12 primeiros meses): média
    ± 3s. Usar só o primeiro ano como base evita que a própria deriva
    infle os limites e mascare a tendência que a carta deve detectar;
    pontos fora dos limites no segundo ano são o sinal de ação.

    A deriva é estimada por regressão linear nos 24 meses. Regra de
    intervalo (critério interno declarado, não norma): a deriva projetada
    ao longo do intervalo de calibração não deve passar de 1/3 do MPE do
    instrumento calibrado, reservando o restante da faixa para as demais
    fontes de incerteza.

    Parâmetros
    ----------
    df : pandas.DataFrame
        Série mensal do padrão, com colunas 'mes' e 'valor_c', ordenada
        cronologicamente.

    Retorno
    -------
    Tupla (resumo, elementos_do_grafico): o resumo é um dict com centro,
    limites, meses fora dos limites, deriva mensal/anual com p-valor e o
    intervalo recomendado; os elementos do gráfico são (centro, LIC, LSC,
    resultado da regressão), reutilizados por 'graficos' para não
    recalcular a mesma estatística em dois lugares.
    """
    base = df.iloc[:12].valor_c
    centro, s_base = float(base.mean()), float(base.std(ddof=1))
    lsc, lic = centro + 3 * s_base, centro - 3 * s_base
    fora = df[(df.valor_c > lsc) | (df.valor_c < lic)].mes.tolist()

    reg = stats.linregress(df.mes, df.valor_c)
    deriva_mes = float(reg.slope)
    limite_deriva = MPE / 3
    # Tempo até a deriva acumulada consumir o limite de 1/3 do MPE; sem
    # deriva positiva, esse prazo é infinito e o teto de 12 meses governa.
    meses_ate_limite = limite_deriva / deriva_mes if deriva_mes > 0 else float("inf")
    # Intervalo recomendado: maior dos prazos padrão que mantém a deriva
    # projetada abaixo do limite, com teto de 12 meses.
    # Prazos discretos (12/6/3) porque intervalo de calibração é decisão
    # administrativa de agenda, não variável contínua; se nem 3 meses
    # atendem, recomenda-se o menor prazo e trata-se a causa da deriva.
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
    """Propaga as distribuições de entrada por Monte Carlo (JCGM 101).

    Cada fonte do orçamento vira uma distribuição: Tipo A ~
    Normal(0, s/sqrt(n)); certificado ~ Normal(0, U/k); fontes de limites
    ±a ~ Uniforme(-a, +a). A soma das amostras é a distribuição de saída
    do erro, sem a hipótese de normalidade do método analítico — por isso
    serve de verificação independente do orçamento do GUM: desvio-padrão
    das amostras deve conferir com uc e a semi-largura do intervalo de
    95% deve conferir com U.

    Parâmetros
    ----------
    erros : array-like de float
        Repetições do T-042, para o desvio-padrão da fonte Tipo A.
    orc : dict
        Resultado de 'orcamento_incerteza', de onde vêm o erro médio e os
        valores analíticos uc e U usados na comparação.
    n_sim : int
        Número de amostras; 200 mil mantém o erro de Monte Carlo do
        desvio-padrão bem abaixo da quarta casa decimal reportada.
    semente : int
        Semente fixa para reprodutibilidade dos números publicados.

    Retorno
    -------
    Tupla (resumo, amostras): resumo com média, desvio-padrão, intervalo
    de 95% e os valores analíticos de confronto; amostras é o vetor
    completo da distribuição de saída, usado no histograma.
    """
    rng = np.random.default_rng(semente)
    s = float(np.std(erros, ddof=1)); n = len(erros)
    # As semi-amplitudes repetem as do orçamento analítico de propósito:
    # os dois métodos precisam partir exatamente das mesmas premissas para
    # a comparação ser válida. Alterar uma fonte exige alterar os dois.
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
    # Intervalo de abrangência de 95% pelos percentis 2,5 e 97,5 da
    # distribuição de saída (intervalo simétrico em probabilidade).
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
    """Gera os cinco gráficos do projeto em 'imagens/' (PNG, 150 dpi).

    Cada gráfico responde a uma pergunta de decisão: onde está a
    incerteza (contribuições), quem aprova/reprova contra o MPE, quanto
    do ruído é do sistema de medição, se o padrão está derivando e se o
    Monte Carlo confirma o método analítico. Recebe os resultados já
    calculados — nenhuma estatística é recalculada aqui, para o gráfico
    nunca divergir do número publicado em 'docs/resultados.json'.

    Parâmetros: resultados de 'orcamento_incerteza', 'en_e_aceitacao',
    'estudo_rr', a série do padrão, os elementos da carta de
    'carta_e_deriva', o resumo e as amostras de 'monte_carlo'.
    Retorno: None; grava os arquivos e fecha cada figura.
    """
    # 1) Contribuições do orçamento
    # Barras horizontais ordenadas: a maior fonte no topo, com o
    # percentual rotulado, porque a decisão prática é atacar a primeira.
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
    # A barra de erro é a própria banda de guarda: instrumento cuja barra
    # cruza a linha do MPE está na zona condicional, leitura imediata da
    # regra de decisão sem precisar da tabela.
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
    # Desvios-padrão (não variâncias) porque é nessa escala que o
    # laboratório compara com o MPE e com a resolução do instrumento.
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
    # Série, reta de deriva ajustada e limites da linha de base no mesmo
    # painel; a linha vertical marca o fim da base (mês 12), a partir de
    # onde ponto fora dos limites é sinal, não parte da estimativa.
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
    # Histograma da distribuição de saída sobreposto à Normal analítica
    # de mesmo centro e uc: a coincidência visual das curvas é a
    # evidência de que a hipótese de normalidade do GUM é adequada aqui.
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
    """Executa as cinco análises, grava gráficos e 'docs/resultados.json'.

    A ordem segue a dependência entre os resultados: o orçamento alimenta
    o Monte Carlo (erro médio, uc e U de confronto) e a carta fornece os
    elementos do seu gráfico. O JSON é a fonte única dos números citados
    na documentação; o relatório no terminal é apenas o resumo de
    conferência rápida da execução.
    """
    leituras = pd.read_csv(f"{DADOS}/leituras_ponto_50c.csv")
    erros = leituras.erro_c.to_numpy(dtype=float)
    orc = orcamento_incerteza(erros)

    aceitacao = en_e_aceitacao(pd.read_csv(f"{DADOS}/instrumentos_aceitacao.csv"))
    rr = estudo_rr(pd.read_csv(f"{DADOS}/estudo_rr.csv"))
    df_padrao = pd.read_csv(f"{DADOS}/padrao_verificacao.csv")
    deriva, carta = carta_e_deriva(df_padrao)
    mc, amostras = monte_carlo(erros, orc)

    graficos(orc, aceitacao, rr, df_padrao, carta, mc, amostras)

    # O aviso de dados simulados viaja dentro do próprio JSON para que
    # nenhum número seja reutilizado fora de contexto sem a declaração.
    resultados = {
        "aviso": "Dados SIMULADOS (semente 42) — método real, valores simulados declarados.",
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
