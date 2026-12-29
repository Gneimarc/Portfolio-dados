"""Núcleo da ferramenta de alerta precoce de não conformidade.

Duas frentes, uma só ideia — sinalizar o risco ANTES da inspeção final:

1. Linha com especificação de engenharia (usinagem simulada declarada):
   regras de CEP sobre as medições em processo — EWMA da média (deriva),
   tendência dos últimos lotes, proximidade do limite de especificação
   (margem em sigmas / Cpk instantâneo) e sensores (temperatura, vibração,
   desgaste). Cada regra gera um subescore 0–100 explicável; o escore final
   é a média ponderada e vira semáforo verde/amarelo/vermelho com ação
   recomendada e custo estimado.

2. Processo com centenas de sensores e sem especificação pública (SECOM
   real): regressão logística L2 interpretável (coeficientes = peso de cada
   sensor), treinada no passado e avaliada no futuro (divisão cronológica),
   com limiar de alerta escolhido no treino por orçamento de inspeção.

Sem scikit-learn de propósito: a logística é implementada em NumPy
(Newton/IRLS com regularização), o que mantém o projeto leve e auditável.

Objetivo
--------
Fornecer o núcleo reutilizável do alerta precoce: regras de CEP com escore
explicável para a linha com especificação, avaliação de precisão/recall/
antecedência, contabilidade de custo evitado e modelo de sensores para o
processo sem especificação pública. Nenhuma função aqui lê ou grava
arquivos; quem orquestra entrada e saída são 'src/analise.py',
'src/cli.py' e 'app_streamlit.py'.

Entradas
--------
DataFrame de medições em processo por lote (média e desvio da amostra,
temperatura, vibração, desgaste) ou DataFrame de sensores com 'timestamp'
e 'fail' (SECOM); premissas de custo e especificação como objetos com
padrão declarado.

Saídas
------
Lotes pontuados com subescores, escore de risco, semáforo e ação
recomendada; dicionários de avaliação e de custo; modelo logístico
treinado com limiar de alerta e métricas no período futuro.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import warnings

import numpy as np
import pandas as pd
from scipy import stats

# --------------------------------------------------------------------------
# Premissas de custo (declaradas — ajuste aos números da sua fábrica)
# Âncoras de ordem de grandeza: hora-máquina ~R$ 140/h e inspeção ~R$ 60/h
# são os valores do exemplo de usinagem citado no README (Downway).
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class Custos:
    """Premissas de custo da operação, em R$ por lote ou por peça.

    Congelada ('frozen') para a premissa usada numa avaliação não mudar no
    meio do cálculo; cenários alternativos são criados com 'replace'.
    São valores declarados de referência, a ajustar aos números da fábrica.
    """
    pecas_por_lote: int = 400
    custo_refugo_peca: float = 46.0        # R$/peça: material + operações já feitas
    custo_retrabalho_peca: float = 35.0    # R$/peça: 15 min a R$ 140/h
    frac_retrabalhavel: float = 0.60       # das defeituosas, 60% retrabalham; 40% refugam
    custo_inspecao_100_lote: float = 480.0 # R$: triagem 100% de 400 peças (8 h a R$ 60/h)
    custo_ajuste_processo: float = 350.0   # R$: parada curta + correção de offset/ferramenta
    custo_atraso_lote_nc: float = 900.0    # R$: hora extra / frete urgente / reprogramação
    eficacia_ajuste: float = 0.85          # ajustar a tempo evita 85% do custo da NC
    eficacia_segregacao: float = 0.95      # segregar + inspecionar 100% evita 95%


CUSTOS = Custos()


def custo_lote_nao_conforme(frac_defeituosa: float, custos: Custos = CUSTOS) -> float:
    """Custo de descobrir a NC só na inspeção final (retrabalho+refugo+atraso).

    Entrada: fração defeituosa do lote. Saída: custo em R$ somando o destino
    das peças defeituosas (parte retrabalha, parte refuga) e o custo fixo
    de atraso do lote não conforme. É o custo tardio que o alerta precoce
    tenta evitar.
    """
    defeituosas = frac_defeituosa * custos.pecas_por_lote
    custo_pecas = defeituosas * (
        custos.frac_retrabalhavel * custos.custo_retrabalho_peca
        + (1 - custos.frac_retrabalhavel) * custos.custo_refugo_peca
    )
    return custo_pecas + custos.custo_atraso_lote_nc


# --------------------------------------------------------------------------
# 1) Regras de CEP + escore de risco (linha com especificação)
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class Especificacao:
    """Especificação de engenharia da característica monitorada.

    Alvo, limites inferior/superior, sigma de curto prazo do processo e
    tamanho da amostra em processo. Congelada pelo mesmo motivo de
    'Custos': a régua da avaliação não muda durante o cálculo.
    """
    alvo: float = 25.00
    lie: float = 24.94
    lse: float = 25.06
    sigma_processo: float = 0.014   # sigma de curto prazo (Fase I / R-barra/d2)
    n_amostra: int = 25


ESP = Especificacao()

# Pesos dos subescores (somam 1,0) — proximidade do limite manda, deriva
# confirma: a margem é o sinal mais próximo da reprovação; EWMA e tendência
# antecipam; sensores corroboram a causa física (desgaste/temperatura).
PESOS = {"margem": 0.45, "ewma": 0.25, "tendencia": 0.15, "sensores": 0.15}
# Limiares do semáforo sobre o escore 0-100: amarelo pede ajuste barato e
# mais amostragem; vermelho pede segregação e inspeção total. O ponto de
# operação é testado na análise de sensibilidade de 'src/analise.py'.
LIMIAR_AMARELO, LIMIAR_VERMELHO = 50.0, 70.0

# Ação recomendada por cor do semáforo: o escore só vira valor operacional
# quando vem acompanhado da decisão que o turno deve tomar.
ACOES = {
    "verde": "Seguir produzindo; manter amostragem em processo.",
    "amarelo": "Ajustar o processo agora (corrigir offset / verificar ferramenta) "
               "e dobrar a frequência de amostragem no próximo lote.",
    "vermelho": "Segregar o lote, inspecionar 100% e parar para troca de "
                "ferramenta/ajuste antes do próximo lote.",
}


def _subescore_margem(media: float, desvio: float, esp: Especificacao = ESP) -> float:
    """Proximidade do limite: margem = min(LSE-média, média-LIE)/sigma.

    No alvo a margem é 0,06/0,014 ≈ 4,3σ (risco 0); margem de 2σ implica
    ~2,3% de peças fora de um lado — já é lote não conforme pelo critério
    de 2% — e margem <= 1,5σ é risco máximo. Interpolação linear entre
    4,3σ e 1,5σ. Usa o maior entre sigma do processo e desvio da amostra
    (conservador: dispersão inflada também aproxima do limite).
    """
    sigma = max(esp.sigma_processo, desvio)
    margem = min(esp.lse - media, media - esp.lie) / sigma
    return float(np.clip((4.3 - margem) / (4.3 - 1.5) * 100, 0, 100))


def _subescore_ewma(medias: pd.Series, esp: Especificacao = ESP, lam: float = 0.30) -> pd.Series:
    """Deriva: EWMA (λ=0,30) da média do lote, desvio em relação ao alvo.

    A EWMA suaviza o ruído da amostra (n=25) e expõe a deriva lenta do
    desgaste — é a carta clássica para deslocamentos pequenos e persistentes,
    que a carta X-barra demora a ver. Escala em mm, não em sigmas da média
    (que saturaria com deriva de 0,01 mm): desvio EWMA de 0,030 mm — metade
    da tolerância — é risco máximo.
    """
    ewma = medias.ewm(alpha=lam, adjust=False).mean()
    return ((ewma - esp.alvo).abs() / 0.030 * 100).clip(0, 100)


def _subescore_tendencia(medias: pd.Series, janela: int = 6) -> pd.Series:
    """Tendência: inclinação da regressão das últimas 'janela' médias.

    Inclinação de 0,0035 mm/lote (desgaste típico) projetada por 5 lotes
    consome ~0,018 mm da margem. Escala: 0 -> 0; >= 0,006 mm/lote afastando
    do alvo -> 100 (o desgaste típico pontua ~58: avisa, mas não grita —
    quem grita é a margem quando a deriva já consumiu a tolerância).
    """
    valores = medias.to_numpy(dtype=float)
    inclinacoes = np.zeros(len(valores))
    x = np.arange(janela, dtype=float)
    for i in range(len(valores)):
        ini = max(0, i - janela + 1)
        trecho = valores[ini:i + 1]
        if len(trecho) >= 3:
            inclinacoes[i] = np.polyfit(x[:len(trecho)], trecho, 1)[0]
    # só preocupa tendência que afasta do alvo (sinal da inclinação = sinal do desvio)
    desvio = valores - ESP.alvo
    afastando = np.where(np.sign(inclinacoes) == np.sign(desvio), np.abs(inclinacoes), 0.0)
    return pd.Series(np.clip(afastando / 0.006 * 100, 0, 100), index=medias.index)


def _subescore_sensores(df: pd.DataFrame) -> pd.Series:
    """Sensores em escala física declarada (não z vs. baseline, que satura
    quando o baseline já contém ciclos de desgaste):

    temperatura 62 °C -> 0, 76 °C -> 100; vibração 1,8 -> 0, 4,0 mm/s -> 100;
    desgaste da ferramenta é o próprio % da vida útil. Média dos três.
    Numa fábrica real, estes marcos vêm do histórico/FMEA da máquina.
    """
    temp = ((df["temperatura_c"] - 62) / 14 * 100).clip(0, 100)
    vib = ((df["vibracao_mm_s"] - 1.8) / 2.2 * 100).clip(0, 100)
    desgaste = df["desgaste_ferramenta_pct"].clip(0, 100)
    return (temp + vib + desgaste) / 3.0


def pontuar_lotes(df: pd.DataFrame, esp: Especificacao = ESP,
                  custos: Custos = CUSTOS) -> pd.DataFrame:
    """Aplica as regras de CEP lote a lote e devolve escore, semáforo e ação.

    Entrada: medições em processo por lote (media_amostra_mm,
    desvio_amostra_mm, temperatura_c, vibracao_mm_s, desgaste_ferramenta_pct).
    Não usa nenhuma coluna da inspeção final — é isso que torna o alerta
    "precoce": tudo aqui existe antes de o lote fechar.
    """
    # Cópia com índice reiniciado: os subescores de série (EWMA, tendência)
    # são posicionais e precisam alinhar linha a linha com a entrada.
    out = df.copy().reset_index(drop=True)
    out["sub_margem"] = [_subescore_margem(m, d, esp)
                         for m, d in zip(out["media_amostra_mm"], out["desvio_amostra_mm"])]
    out["sub_ewma"] = _subescore_ewma(out["media_amostra_mm"], esp)
    out["sub_tendencia"] = _subescore_tendencia(out["media_amostra_mm"])
    out["sub_sensores"] = _subescore_sensores(out)
    out["escore_risco"] = sum(PESOS[k] * out[f"sub_{k}"] for k in PESOS).round(1)
    # Vermelho testado antes do amarelo: quem passa do limiar maior também
    # passa do menor, e a ordem das condições define a cor mais severa.
    out["semaforo"] = np.select(
        [out["escore_risco"] >= LIMIAR_VERMELHO, out["escore_risco"] >= LIMIAR_AMARELO],
        ["vermelho", "amarelo"], default="verde")
    out["acao_recomendada"] = out["semaforo"].map(ACOES)
    # fração defeituosa esperada se nada for feito (normal com média/desvio da amostra)
    sigma = np.maximum(esp.sigma_processo, out["desvio_amostra_mm"])
    out["frac_defeituosa_esperada"] = (
        stats.norm.cdf(esp.lie, out["media_amostra_mm"], sigma)
        + 1 - stats.norm.cdf(esp.lse, out["media_amostra_mm"], sigma)).round(4)
    out["custo_se_nc_final_rs"] = [
        round(custo_lote_nao_conforme(f, custos), 2) for f in out["frac_defeituosa_esperada"]]
    out["custo_acao_rs"] = out["semaforo"].map(
        {"verde": 0.0, "amarelo": custos.custo_ajuste_processo,
         "vermelho": custos.custo_inspecao_100_lote + custos.custo_ajuste_processo})
    return out


def avaliar_alertas(pontuado: pd.DataFrame, horizonte: int = 3) -> dict:
    """Precisão/recall do alerta (amarelo+vermelho) vs. NC da inspeção final.

    Duas precisões, porque alerta precoce é punido pela métrica ingênua:
    - mesmo lote: o lote alertado reprovou na inspeção final dele?
    - horizonte de 'horizonte' lotes: houve NC no lote alertado ou nos
      próximos 'horizonte'? Um alerta 4 lotes antes da reprovação é o
      produto funcionando, não um falso positivo.
    Antecedência: lotes entre o 1º alerta de cada ciclo de ferramenta e a
    1ª reprovação daquele ciclo.
    """
    # Alerta é amarelo ou vermelho; verde é a ausência de alerta. As
    # contagens tp/fp/fn/tn são a base de precisão e recall do mesmo lote.
    alerta = (pontuado["semaforo"] != "verde").to_numpy()
    nc = pontuado["lote_nao_conforme"].astype(bool).to_numpy()
    tp = int((alerta & nc).sum()); fp = int((alerta & ~nc).sum())
    fn = int((~alerta & nc).sum()); tn = int((~alerta & ~nc).sum())

    nc_no_horizonte = np.array([
        nc[i:i + horizonte + 1].any() for i in range(len(nc))])
    tp_h = int((alerta & nc_no_horizonte).sum())

    # Antecedência por ciclo de ferramenta: quantos lotes o alerta precede
    # a primeira reprovação do ciclo — a medida direta de 'precoce'.
    antecedencias = []
    for _, grupo in pontuado.groupby("ciclo_ferramenta"):
        lotes_nc = grupo.loc[grupo["lote_nao_conforme"] == 1, "lote"]
        if lotes_nc.empty:
            continue
        primeiro_nc = int(lotes_nc.min())
        alertas_antes = grupo.loc[(grupo["semaforo"] != "verde")
                                  & (grupo["lote"] < primeiro_nc), "lote"]
        if not alertas_antes.empty:
            antecedencias.append(primeiro_nc - int(alertas_antes.min()))

    return {
        "lotes": len(pontuado), "lotes_nc_final": int(nc.sum()),
        "alertas": int(alerta.sum()),
        "amarelos": int((pontuado["semaforo"] == "amarelo").sum()),
        "vermelhos": int((pontuado["semaforo"] == "vermelho").sum()),
        "tp": tp, "fp": fp, "fn": fn, "tn": tn,
        "precisao_mesmo_lote": round(tp / (tp + fp), 4) if tp + fp else 0.0,
        "precisao_horizonte_3_lotes": round(tp_h / alerta.sum(), 4) if alerta.sum() else 0.0,
        "recall": round(tp / (tp + fn), 4) if tp + fn else 0.0,
        "antecedencia_lotes_por_ciclo": antecedencias,
        "antecedencia_mediana_lotes": float(np.median(antecedencias)) if antecedencias else None,
        "ciclos_com_nc": int(pontuado.loc[nc, "ciclo_ferramenta"].nunique()),
        "ciclos_com_alerta_antes_da_nc": len(antecedencias),
    }


def custo_evitado(pontuado: pd.DataFrame, custos: Custos = CUSTOS) -> dict:
    """Estimativa contrafactual de custo evitado (premissas em 'Custos').

    Contabilidade por EPISÓDIO de alerta (sequência consecutiva de lotes
    alertados dentro do ciclo): a intervenção — ajuste ou troca de
    ferramenta + segregação — é paga uma vez por episódio, no nível mais
    severo atingido, porque é ela que interrompe a deriva; cobrar a ação
    em todo lote alertado contaria a mesma troca de ferramenta 6 vezes.
    Lotes NC a partir do 1º alerta do episódio têm o custo tardio reduzido
    pela eficácia da ação; NC sem alerta prévio no ciclo custa o valor
    cheio, como hoje; episódio sem NC subsequente é alarme falso e custa
    só a ação. Também devolve a variante conservadora por lote, para o
    leitor ver o piso da estimativa.
    """
    nc = pontuado["lote_nao_conforme"].astype(bool).to_numpy()
    alerta = (pontuado["semaforo"] != "verde").to_numpy()
    # Custo tardio de cada lote a partir da fração defeituosa real da
    # inspeção final: é o contrafactual 'sem alerta' contra o qual o
    # custo com intervenção é comparado.
    custo_nc = pontuado["frac_fora_espec_final"].map(
        lambda f: custo_lote_nao_conforme(f, custos)).to_numpy()
    sem_alerta = float(custo_nc[nc].sum())

    # --- por episódio ---
    com_alerta, episodios, alarmes_falsos = 0.0, 0, 0
    i = 0
    coberto = np.zeros(len(nc), dtype=bool)   # NC já sob intervenção
    while i < len(nc):
        if not alerta[i]:
            i += 1
            continue
        j = i
        ciclo = pontuado["ciclo_ferramenta"].iloc[i]
        while (j + 1 < len(nc) and alerta[j + 1]
               and pontuado["ciclo_ferramenta"].iloc[j + 1] == ciclo):
            j += 1
        episodios += 1
        severo = "vermelho" in set(pontuado["semaforo"].iloc[i:j + 1])
        custo_acao = (custos.custo_inspecao_100_lote + custos.custo_ajuste_processo
                      if severo else custos.custo_ajuste_processo)
        eficacia = custos.eficacia_segregacao if severo else custos.eficacia_ajuste
        com_alerta += custo_acao
        # NC do episódio em diante, até o fim do ciclo, sob intervenção
        fim_ciclo = j
        while (fim_ciclo + 1 < len(nc)
               and pontuado["ciclo_ferramenta"].iloc[fim_ciclo + 1] == ciclo):
            fim_ciclo += 1
        houve_nc = False
        for k in range(i, fim_ciclo + 1):
            if nc[k] and not coberto[k]:
                houve_nc = True
                coberto[k] = True
                com_alerta += (1 - eficacia) * custo_nc[k]
        if not houve_nc:
            alarmes_falsos += 1
        i = j + 1
    com_alerta += float(custo_nc[nc & ~coberto].sum())   # NC sem alerta: custo cheio

    # --- variante conservadora: ação paga em todo lote alertado ---
    conservador = 0.0
    for k in range(len(nc)):
        if alerta[k] and nc[k]:
            efic = (custos.eficacia_segregacao
                    if pontuado["semaforo"].iloc[k] == "vermelho" else custos.eficacia_ajuste)
            conservador += pontuado["custo_acao_rs"].iloc[k] + (1 - efic) * custo_nc[k]
        elif alerta[k]:
            conservador += pontuado["custo_acao_rs"].iloc[k]
        elif nc[k]:
            conservador += custo_nc[k]

    return {
        "custo_sem_alerta_rs": round(sem_alerta, 2),
        "custo_com_alerta_rs": round(com_alerta, 2),
        "custo_evitado_rs": round(sem_alerta - com_alerta, 2),
        "reducao_pct": round((sem_alerta - com_alerta) / sem_alerta * 100, 1) if sem_alerta else 0.0,
        "episodios_de_alerta": episodios,
        "episodios_alarme_falso": alarmes_falsos,
        "custo_com_alerta_conservador_por_lote_rs": round(conservador, 2),
        "custo_evitado_conservador_rs": round(sem_alerta - conservador, 2),
    }


# --------------------------------------------------------------------------
# 2) Regressão logística interpretável (SECOM real)
# --------------------------------------------------------------------------
@dataclass
class ModeloLogistico:
    """Modelo logístico de sensores já treinado, pronto para pontuar.

    Guarda sensores selecionados e os parâmetros de preparo calculados no
    treino (mediana de imputação, média e desvio de padronização), para a
    pontuação de dados novos repetir exatamente o mesmo preparo.
    """
    sensores: list[str]
    mediana: np.ndarray
    media: np.ndarray
    desvio: np.ndarray
    coeficientes: np.ndarray      # por sensor (escala padronizada)
    intercepto: float
    limiar_alerta: float = 0.5
    historico: dict = field(default_factory=dict)

    def probabilidade(self, df: pd.DataFrame) -> np.ndarray:
        """Probabilidade de falha no teste final para cada unidade.

        Aplica imputação pela mediana do treino, padronização do treino e
        corte em ±5 desvios antes da logística: sensor ausente ou outlier
        extremo não pode dominar o escore de uma unidade.
        """
        X = df[self.sensores].to_numpy(dtype=float)
        X = np.where(np.isnan(X), self.mediana, X)
        X = np.clip((X - self.media) / self.desvio, -5, 5)  # winsoriza outliers
        z = self.intercepto + X @ self.coeficientes
        return 1.0 / (1.0 + np.exp(-z))


def _auc(y: np.ndarray, p: np.ndarray) -> float:
    """AUC por Mann-Whitney (sem sklearn).

    Mede só a ordenação do escore (probabilidade de uma unidade que falhou
    pontuar acima de uma que passou), com rank médio nos empates.
    """
    ordem = np.argsort(p)
    ranks = np.empty(len(p), dtype=float)
    ranks[ordem] = np.arange(1, len(p) + 1)
    # empates: rank médio
    s = pd.Series(p)
    ranks = s.rank(method="average").to_numpy()
    n1, n0 = y.sum(), len(y) - y.sum()
    return float((ranks[y == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0))


def _ajustar_logistica(Z: np.ndarray, y: np.ndarray, lam: float,
                       balanceado: bool) -> np.ndarray:
    """Logística L2 via IRLS/Newton. Devolve [intercepto, coeficientes...]."""
    # Balanceamento opcional: com falha rara, pesar as classes evita o
    # modelo aprender apenas a classe majoritária; se compensa ou não é
    # decidido na validação, não por preferência.
    pesos = (np.where(y == 1, len(y) / (2 * y.sum()),
                      len(y) / (2 * (len(y) - y.sum())))
             if balanceado else np.ones(len(y)))
    Xd = np.column_stack([np.ones(len(Z)), Z])
    beta = np.zeros(Xd.shape[1])
    penalidade = lam * np.eye(Xd.shape[1]); penalidade[0, 0] = 0.0
    # IRLS/Newton do log-verossimilhança penalizado; o teto de iterações e
    # a tolerância do passo são as travas de parada.
    for _ in range(100):
        p = 1.0 / (1.0 + np.exp(-Xd @ beta))
        W = pesos * p * (1 - p) + 1e-9
        grad = Xd.T @ (pesos * (y - p)) - penalidade @ beta
        hess = (Xd.T * W) @ Xd + penalidade
        passo = np.linalg.solve(hess, grad)
        beta += passo
        if np.max(np.abs(passo)) < 1e-8:
            break
    return beta


def _preparar(df_treino: pd.DataFrame, sensores: list[str], top_k: int):
    """Limpeza/seleção usando SÓ o treino: descarta sensor com >40% de
    ausência ou variância ~0, imputa mediana, padroniza, winsoriza em ±5σ
    (o SECOM tem outliers extremos que destroem a logística) e seleciona os
    'top_k' sensores de maior efeito padronizado fail vs. pass."""
    X = df_treino[sensores].to_numpy(dtype=float)
    y = df_treino["fail"].to_numpy(dtype=float)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)  # sensor 100% ausente
        variancia = np.nanvar(X, axis=0)
    uteis = (np.isnan(X).mean(axis=0) <= 0.40) & (variancia > 1e-12)
    sensores_uteis = [s for s, u in zip(sensores, uteis) if u]
    X = X[:, uteis]
    mediana = np.nanmedian(X, axis=0)
    X_imp = np.where(np.isnan(X), mediana, X)
    media, desvio = X_imp.mean(axis=0), X_imp.std(axis=0)
    desvio[desvio == 0] = 1.0
    Z = np.clip((X_imp - media) / desvio, -5, 5)
    efeito = np.abs(Z[y == 1].mean(axis=0) - Z[y == 0].mean(axis=0))
    idx = np.sort(np.argsort(efeito)[::-1][:top_k])
    return {
        "sensores_uteis": sensores_uteis,
        "sensores": [sensores_uteis[i] for i in idx],
        "mediana": mediana[idx], "media": media[idx], "desvio": desvio[idx],
        "Z": Z[:, idx], "y": y,
    }


def _modelo_de(prep: dict, beta: np.ndarray) -> ModeloLogistico:
    """Monta o modelo pontuável a partir do preparo e dos coeficientes.

    Centraliza a montagem para validação e modelo final usarem exatamente
    a mesma estrutura de pontuação.
    """
    return ModeloLogistico(
        sensores=prep["sensores"], mediana=prep["mediana"], media=prep["media"],
        desvio=prep["desvio"], coeficientes=beta[1:], intercepto=float(beta[0]))


def treinar_secom(df: pd.DataFrame, frac_treino: float = 0.70,
                  orcamento_alerta: float = 0.15) -> tuple[ModeloLogistico, dict]:
    """Treina no passado, avalia no futuro (divisão cronológica, sem vazamento).

    Hiperparâmetros (nº de sensores, λ, balanceamento) são escolhidos por
    validação rolling-origin DENTRO do treino — nunca olhando o teste.
    O limiar de alerta é o quantil (1 - orçamento) das probabilidades FORA
    da amostra dessa validação: limiar tirado das probabilidades do próprio
    treino subalerta no futuro, porque o modelo é otimista consigo mesmo.
    A fábrica define o orçamento (aqui: segregar/inspecionar as 15% de
    unidades mais arriscadas) e o modelo diz quais são.
    """
    # Ordenação cronológica é pré-condição de tudo: treino é o passado,
    # teste é o futuro, e embaralhar vazaria o futuro para o treino.
    df = df.sort_values("timestamp").reset_index(drop=True)
    corte = int(len(df) * frac_treino)
    treino, teste = df.iloc[:corte], df.iloc[corte:]
    sensores = [c for c in df.columns if c.startswith("s") and c[1:].isdigit()]

    # --- escolha de hiperparâmetros: rolling-origin dentro do treino ---
    # 3 janelas expansivas (treina 40% -> valida 40-60%, 60% -> 60-80%,
    # 80% -> 80-100% do treino). Uma única janela de validação no SECOM é
    # refém da deriva temporal; a média das três é mais estável.
    # Grade pequena e interpretável de hiperparâmetros: poucos sensores,
    # regularização forte o bastante para coeficiente estável e a opção de
    # balancear as classes. A escolha é pela AUC média da validação.
    melhor = None
    for top_k in (5, 10, 15, 30):
        for lam in (3.0, 10.0, 30.0, 100.0):
            for balanceado in (False, True):
                aucs, probs_oof = [], []
                for ini_frac, fim_frac in ((0.4, 0.6), (0.6, 0.8), (0.8, 1.0)):
                    sub = treino.iloc[:int(len(treino) * ini_frac)]
                    val = treino.iloc[int(len(treino) * ini_frac):
                                       int(len(treino) * fim_frac)]
                    prep_sub = _preparar(sub, sensores, top_k)
                    beta_sub = _ajustar_logistica(prep_sub["Z"], prep_sub["y"],
                                                  lam, balanceado)
                    p_val = _modelo_de(prep_sub, beta_sub).probabilidade(val)
                    aucs.append(_auc(val["fail"].to_numpy(dtype=int), p_val))
                    probs_oof.append(p_val)
                auc_medio = float(np.mean(aucs))
                if melhor is None or auc_medio > melhor[0]:
                    melhor = (auc_medio, top_k, lam, balanceado,
                              np.concatenate(probs_oof), aucs)
    auc_val, top_k, lam, balanceado, probs_oof, aucs_folds = melhor
    limiar = float(np.quantile(probs_oof, 1 - orcamento_alerta))

    # --- modelo final: todo o treino, hiperparâmetros escolhidos acima ---
    prep = _preparar(treino, sensores, top_k)
    beta = _ajustar_logistica(prep["Z"], prep["y"], lam, balanceado)
    modelo = _modelo_de(prep, beta)
    modelo.limiar_alerta = limiar

    # Avaliação única no futuro: o teste não participa de nenhuma escolha
    # acima, então estas métricas estimam o desempenho em produção.
    p_teste = modelo.probabilidade(teste)
    yte = teste["fail"].to_numpy(dtype=int)
    alerta = p_teste >= modelo.limiar_alerta
    tp = int((alerta & (yte == 1)).sum()); fp = int((alerta & (yte == 0)).sum())
    fn = int((~alerta & (yte == 1)).sum()); tn = int((~alerta & (yte == 0)).sum())
    metricas = {
        "n_total": len(df), "n_treino": len(treino), "n_teste": len(teste),
        "periodo": [str(df["timestamp"].min()), str(df["timestamp"].max())],
        "falhas_total": int(df["fail"].sum()),
        "taxa_falha_total": round(float(df["fail"].mean()), 4),
        "taxa_falha_treino": round(float(treino["fail"].mean()), 4),
        "taxa_falha_teste": round(float(teste["fail"].mean()), 4),
        "sensores_brutos": len(sensores),
        "sensores_uteis": len(prep["sensores_uteis"]),
        "sensores_no_modelo": top_k,
        "lambda_l2": lam, "balanceado": balanceado,
        "auc_validacao_rolling_origin": round(float(auc_val), 4),
        "auc_folds_validacao": [round(float(a), 4) for a in aucs_folds],
        "auc_teste": round(_auc(yte, p_teste), 4),
        "limiar_alerta": round(modelo.limiar_alerta, 4),
        "orcamento_alerta": orcamento_alerta,
        "alertas_teste": int(alerta.sum()),
        "frac_alertada_teste": round(float(alerta.mean()), 4),
        "tp": tp, "fp": fp, "fn": fn, "tn": tn,
        "precisao_teste": round(tp / (tp + fp), 4) if tp + fp else 0.0,
        "recall_teste": round(tp / (tp + fn), 4) if tp + fn else 0.0,
        "lift_precisao": round((tp / (tp + fp)) / teste["fail"].mean(), 2) if tp + fp else 0.0,
        "top_sensores": [
            {"sensor": s, "coeficiente": round(float(c), 3)}
            for s, c in sorted(zip(modelo.sensores, modelo.coeficientes),
                               key=lambda t: -abs(t[1]))[:10]],
        # Captura por orçamento de inspeção: segregando as unidades mais
        # arriscadas, quantas falhas do teste final são capturadas. É a
        # leitura operacional do modelo, além da AUC.
        "captura_no_teste": {
            f"top_{int(f * 100)}pct_risco": {
                "falhas_capturadas": int(yte[p_teste >= np.quantile(p_teste, 1 - f)].sum()),
                "recall": round(float(yte[p_teste >= np.quantile(p_teste, 1 - f)].sum()
                                       / yte.sum()), 4),
                "precisao": round(float(yte[p_teste >= np.quantile(p_teste, 1 - f)].mean()), 4),
            } for f in (0.10, 0.15, 0.20, 0.30)},
        "_p_teste": p_teste, "_y_teste": yte,
        "_timestamp_teste": teste["timestamp"].to_numpy(),
    }
    # Chaves com '_' são vetores internos de avaliação (probabilidades e
    # desfechos do teste) e ficam fora do histórico serializável do modelo.
    modelo.historico = {k: v for k, v in metricas.items() if not k.startswith("_")}
    return modelo, metricas
