#!/usr/bin/env python3
"""
Motor de regras: ruptura, estoque morto e ações priorizadas por SKU.

Objetivo
--------
Transformar vendas e estoque por SKU em decisões operacionais ordenadas
por impacto em reais. O problema atacado: o lojista descobre a ruptura
quando o produto já acabou (anúncio pausado, venda perdida, posição no
marketplace caindo) e descobre o estoque morto quando o dinheiro já
ficou preso há meses. As regras produzem quatro decisões — REPOR_JA,
LIQUIDAR, PROMOVER e PAUSAR_COMPRA, além de MONITORAR para o restante —
ordenadas para a rotina de revisão semanal de estoque.

Entradas
--------
Tabela por SKU (padrão: 'dados/entrada_skus.csv', gerada por
'dados/gerar_entrada.py'), com as colunas: 'sku', 'categoria',
'vendas_30d', 'vendas_90d', 'vendas_180d', 'dias_sem_venda',
'preco_medio', 'sigma_demanda_dia', 'estoque_atual',
'estoque_em_transito', 'custo_unitario' e 'lead_time_dias'. Parâmetros
de política (nível de serviço, taxa de carregamento, limiares e
desconto de liquidação) entram pela classe 'Parametros' ou pela linha
de comando.

Saídas
------
'analisar' devolve um DataFrame por SKU com métricas, ação, impacto
estimado e score de prioridade; 'resumir' devolve os KPIs da fotografia.
Pela linha de comando, grava 'dados/acoes_priorizadas.csv',
'dados/alertas.csv' (só SKUs com ação), 'dados/resultados.json' e
'relatorio_alertas.html' na raiz do projeto (relatório standalone,
pronto para anexo de e-mail), e imprime o resumo e o top 10 no terminal.

Fórmulas (por SKU)
------------------
- demanda_dia      = vendas_180d / 180. A validação em holdout
                     ('src/validacao.py') mostrou que ponderar recência
                     piora a previsão nesta loja (viés de +40% no total);
                     a aceleração recente vira flag separada
                     (tendencia_alta), não contamina a média.
- cobertura_dias   = estoque_atual / demanda_dia
- giro_anual       = demanda_dia·365 / max(estoque_atual, 1)
- estoque_segurança= z · sigma_demanda_dia · sqrt(lead_time)   [z p/ nível de serviço]
- ponto_reposição  = demanda_dia·lead_time + estoque_segurança
- risco_ruptura    = P(demanda no lead time > estoque + trânsito), aprox. Normal
                     com média demanda·lead e desvio sigma·sqrt(lead)
- capital_imobilizado = estoque_atual · custo_unitario
- estoque morto    = sem venda há >= 180 dias com estoque > 0
                     (parado = 90-179 dias sem venda, ou cobertura > 180 dias)

Impacto estimado em R$ de cada ação (estimativa declarada, não contabilidade)
-----------------------------------------------------------------------------
- REPOR_JA: falta esperada no lead time (função de perda da Normal:
  E[max(0, demanda − estoque)]) · margem unitária — a margem que se espera
  perder se a compra não sair agora. Severidade alta = risco >= 30% ou
  cobertura menor que o lead time.
  Quantidade sugerida repõe para cobertura de (lead_time + 30) dias.
- LIQUIDAR: receita potencial a 40% de desconto sobre o preço médio
  (estoque · preço · 0,60) — é o caixa que volta se liquidar tudo.
- PROMOVER: capital excedente acima de 60 dias de cobertura, a custo —
  é o caixa preso que a promoção precisa liberar.
- PAUSAR_COMPRA: custo de carregamento anual do excedente acima de 60 dias
  (excedente · custo · taxa_carregamento) — o que se economiza não comprando.

Uso (CLI):
    'python src/ferramenta.py --entrada dados/entrada_skus.csv'
    'python src/ferramenta.py --nivel-servico 0.98 --taxa-carregamento 0.30'
"""
from __future__ import annotations

import argparse
import json
import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

# Raiz do projeto derivada da localização do arquivo: os caminhos de
# entrada e saída funcionam a partir de qualquer diretório de trabalho.
RAIZ = Path(__file__).resolve().parent.parent

# z da Normal padrão para níveis de serviço usuais (sem depender de scipy).
# Tabela fechada de propósito: nível de serviço é decisão de política com
# poucos valores práticos, e a tabela dispensa dependência estatística
# pesada só para uma função inversa da Normal.
Z_POR_NIVEL = {0.85: 1.036, 0.90: 1.282, 0.95: 1.645, 0.975: 1.960, 0.98: 2.054, 0.99: 2.326}


@dataclass
class Parametros:
    """Parâmetros de política de estoque, com os padrões do projeto.

    Centralizar os limiares aqui (em vez de constantes espalhadas pelas
    regras) permite ao CLI e ao painel Streamlit variarem a política sem
    tocar no motor, e o resumo registra os valores usados em cada rodada
    para o resultado ser reproduzível.
    """
    nivel_servico: float = 0.95        # probabilidade-alvo de não romper no lead time
    taxa_carregamento_anual: float = 0.24  # custo de capital + armazenagem + obsolescência
    dias_morto: int = 180              # sem venda há X dias (com estoque) = morto
    dias_parado: int = 90              # sem venda há X dias = parado
    cobertura_promover: float = 90.0   # cobertura acima disto (girando) = promover
    cobertura_pausar: float = 60.0     # cobertura acima disto = pausar compra
    desconto_liquidacao: float = 0.40
    dias_cobertura_alvo: int = 30      # após repor, mirar lead_time + 30 dias


def _phi(x: float) -> float:
    """CDF da Normal padrão via erf (biblioteca padrão).

    Evita depender de scipy para uma única função; a precisão de
    'math.erf' é mais que suficiente para probabilidade de ruptura.
    """
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def falta_esperada(estoque_disp: float, demanda_dia: float, sigma_dia: float, lead: int) -> float:
    """E[max(0, demanda no lead time − estoque)] — função de perda da Normal.

    É a venda esperada que se perde se a reposição não sair agora, em
    unidades. Multiplicada pela margem unitária, vira o impacto em R$ da
    ação REPOR_JA: precifica a urgência em vez de apenas sinalizar que o
    estoque está abaixo do ponto de reposição.

    Parâmetros: estoque disponível (atual + trânsito), demanda média
    diária, desvio-padrão da demanda diária e lead time em dias.
    Retorno: unidades esperadas de falta; 0,0 para SKU sem demanda.
    """
    if demanda_dia <= 0:
        return 0.0
    media = demanda_dia * lead
    # Piso Poisson para o desvio: demanda de contagem tem variância pelo
    # menos igual à média, então sigma estimado abaixo de sqrt(demanda)
    # é ruído de estimação e subestimaria o risco. O desvio no lead time
    # escala com sqrt(lead) porque somam-se dias aproximadamente
    # independentes.
    desvio = max(sigma_dia, math.sqrt(demanda_dia)) * math.sqrt(lead)
    z = (estoque_disp - media) / desvio
    phi_z = math.exp(-z * z / 2) / math.sqrt(2 * math.pi)
    return float(desvio * (phi_z - z * (1 - _phi(z))))


def risco_ruptura(estoque_disp: float, demanda_dia: float, sigma_dia: float, lead: int) -> float:
    """P(demanda durante o lead time superar o estoque disponível).

    Probabilidade complementar à do nível de serviço: com estoque igual
    ao ponto de reposição, o risco é aproximadamente 1 − nível de
    serviço da curva do SKU. Alimenta a severidade da ação REPOR_JA.

    Parâmetros: estoque disponível (atual + trânsito), demanda média
    diária, desvio-padrão da demanda diária e lead time em dias.
    Retorno: probabilidade entre 0 e 1; 0,0 para SKU sem demanda.
    """
    if demanda_dia <= 0:
        return 0.0
    media = demanda_dia * lead
    desvio = max(sigma_dia, math.sqrt(demanda_dia)) * math.sqrt(lead)  # piso Poisson
    return float(1.0 - _phi((estoque_disp + 0.5 - media) / desvio))  # +0,5: correção de continuidade


def analisar(df: pd.DataFrame, p: Parametros = Parametros()) -> pd.DataFrame:
    """Aplica todas as regras e devolve um DataFrame por SKU, com ação e impacto.

    Pipeline em quatro blocos: métricas de demanda/cobertura e curva ABC;
    estoque de segurança, ponto de reposição e risco de ruptura por nível
    de serviço da curva; classe de estoque (morto/parado/excesso/
    saudável); e a ação primária exclusiva com impacto em R$, quantidade
    sugerida, severidade e score de prioridade. A saída vem ordenada do
    maior para o menor score: a primeira linha é a primeira decisão da
    revisão semanal.

    Parâmetros
    ----------
    df : pandas.DataFrame
        Tabela de entrada por SKU, no formato de 'dados/entrada_skus.csv'.
        Não é modificada: o trabalho é feito sobre uma cópia.
    p : Parametros
        Política de estoque; o padrão é o do projeto (nível de serviço
        de 95% para a curva A).

    Retorno
    -------
    pandas.DataFrame com as colunas de entrada acrescidas das métricas e
    da ação, ordenado por 'score_prioridade' decrescente.

    Levanta 'ValueError' se o nível de serviço não estiver na tabela de
    valores z suportados — falhar alto é preferível a interpolar um z
    silenciosamente diferente do declarado.
    """
    z = Z_POR_NIVEL.get(round(p.nivel_servico, 3))
    if z is None:
        raise ValueError(f"nivel_servico deve ser um de {sorted(Z_POR_NIVEL)}")
    d = df.copy()

    # --- Bloco 1: demanda, cobertura e curva ABC --------------------------
    # Demanda pela média de 180 dias: janela longa o bastante para SKU de
    # cauda longa ter alguma observação, e a validação em holdout mostrou
    # que ponderar recência enviesa a previsão para cima nesta loja.
    d["demanda_dia"] = d["vendas_180d"] / 180
    # Aceleração recente vira flag de atenção, não entra na média: SKU
    # vendendo ao dobro do ritmo histórico merece olhar humano, mas uma
    # janela de 30 dias é ruidosa demais para redefinir a demanda-base.
    d["tendencia_alta"] = (d["vendas_30d"] >= 3) & (d["vendas_30d"] / 30 > 2 * d["demanda_dia"])
    d["margem_unitaria"] = d["preco_medio"] - d["custo_unitario"]
    # Cobertura infinita para demanda zero: sem giro, o estoque dura para
    # sempre — e as regras de classe tratam esse caso por dias sem venda,
    # não por cobertura.
    d["cobertura_dias"] = np.where(d["demanda_dia"] > 0, d["estoque_atual"] / d["demanda_dia"], np.inf)
    # Giro com piso de 1 unidade no denominador: estoque zerado não pode
    # gerar divisão por zero nem giro infinito na saída.
    d["giro_anual"] = d["demanda_dia"] * 365 / d["estoque_atual"].clip(lower=1)
    # Curva ABC pela receita dos últimos 180 dias (preço médio x unidades).
    d["receita_180d"] = d["vendas_180d"] * d["preco_medio"]
    ordenado = d.sort_values("receita_180d", ascending=False)
    # Classe pelo acumulado ANTES do SKU: quem cruza os 80% ainda é A.
    # Sem isso, o SKU que fecha a faixa dos 80% cairia para B e perderia
    # proteção de nível de serviço justamente por ser grande.
    acum_antes = (ordenado["receita_180d"].cumsum() - ordenado["receita_180d"]) / max(d["receita_180d"].sum(), 1)
    d.loc[ordenado.index, "curva_abc"] = np.select(
        [acum_antes < 0.80, acum_antes < 0.95], ["A", "B"], default="C"
    )

    # --- Bloco 2: segurança, ponto de reposição e risco -------------------
    # Nível de serviço por curva: A protege 95%, B 90% (parâmetro é o teto, p/ A).
    # Proteger a cauda C no mesmo nível da A imobilizaria capital onde a
    # ruptura custa pouco; a curva concentra o estoque de segurança onde
    # a venda perdida é cara.
    nivel_por_curva = {"A": p.nivel_servico, "B": min(p.nivel_servico, 0.90), "C": 0.85}
    z_sku = d["curva_abc"].map({k: Z_POR_NIVEL[round(v, 3)] for k, v in nivel_por_curva.items()})
    d["estoque_seguranca"] = z_sku * d["sigma_demanda_dia"] * np.sqrt(d["lead_time_dias"])
    d["ponto_reposicao"] = d["demanda_dia"] * d["lead_time_dias"] + d["estoque_seguranca"]
    # Disponível inclui o trânsito: mercadoria a caminho já cobre parte da
    # demanda do lead time e não deve disparar compra duplicada.
    d["estoque_disponivel"] = d["estoque_atual"] + d["estoque_em_transito"]
    d["risco_ruptura"] = [
        risco_ruptura(e, dem, s, lt)
        for e, dem, s, lt in zip(d["estoque_disponivel"], d["demanda_dia"],
                                 d["sigma_demanda_dia"], d["lead_time_dias"])
    ]
    d["capital_imobilizado"] = d["estoque_atual"] * d["custo_unitario"]
    d["custo_carregamento_ano"] = d["capital_imobilizado"] * p.taxa_carregamento_anual
    # Classe de estoque por tempo sem venda, com excesso por cobertura:
    # morto e parado olham para o passado (não vende), excesso olha para
    # o futuro (vende, mas há estoque para mais de 180 dias).
    d["classe_estoque"] = np.select(
        [
            (d["dias_sem_venda"] >= p.dias_morto) & (d["estoque_atual"] > 0),
            (d["dias_sem_venda"] >= p.dias_parado) & (d["estoque_atual"] > 0),
            d["cobertura_dias"] > 180,
        ],
        ["morto", "parado", "excesso"],
        default="saudavel",
    )
    # ---- Ação primária (exclusiva, nesta ordem de prioridade) ----
    # Excedente acima da cobertura de pausa: base comum dos impactos de
    # PROMOVER (capital a liberar) e PAUSAR_COMPRA (carregamento a evitar).
    excedente_un = (d["estoque_atual"] - p.cobertura_pausar * d["demanda_dia"]).clip(lower=0)
    dias_sem_estoque = (d["lead_time_dias"] + 7 - d["estoque_disponivel"] / d["demanda_dia"].replace(0, np.nan)).clip(lower=0)
    acao = pd.Series("MONITORAR", index=d.index)
    impacto = pd.Series(0.0, index=d.index)
    qtd_sugerida = pd.Series(0, index=d.index)

    # REPOR/PROMOVER/PAUSAR só valem para curva A/B com demanda recente:
    # cobertura de SKU de cauda longa (1 venda/semestre) é ruído, e repor
    # cauda sem giro é exatamente como o estoque morto nasce. SKU C é
    # monitorado por dias sem venda (classe_estoque), não por cobertura.
    # As máscaras são mutuamente exclusivas pela ordem de prioridade:
    # repor antes de liquidar (SKU morto não repõe), liquidar antes de
    # promover, promover antes de pausar — cada SKU recebe uma só ação.
    repor = (d["vendas_90d"] >= 2) & (d["curva_abc"].isin(["A", "B"])) & (d["estoque_disponivel"] <= d["ponto_reposicao"])
    liquidar = d["classe_estoque"] == "morto"
    promover = ((~repor) & (~liquidar) & (d["estoque_atual"] >= 2) & (d["curva_abc"].isin(["A", "B"]))
                & (((d["cobertura_dias"] > p.cobertura_promover) & (d["vendas_90d"] >= 1))
                   | (d["classe_estoque"] == "parado")))
    pausar = ((~repor) & (~liquidar) & (~promover) & (d["vendas_90d"] >= 1) & (d["curva_abc"].isin(["A", "B"]))
              & (d["cobertura_dias"] > p.cobertura_pausar))

    acao[repor] = "REPOR_JA"  # REPOR_JA
    # Impacto de repor = margem esperada perdida na falta durante o lead
    # time; quantidade sugerida recompõe a cobertura-alvo (lead + 30 dias
    # mais o estoque de segurança), com piso de 1 unidade.
    falta = pd.Series([falta_esperada(e, dem, sg, lt) for e, dem, sg, lt in
                       zip(d["estoque_disponivel"], d["demanda_dia"],
                           d["sigma_demanda_dia"], d["lead_time_dias"])], index=d.index)
    impacto[repor] = falta * d["margem_unitaria"]
    qtd_sugerida[repor] = np.ceil(
        d["demanda_dia"] * (d["lead_time_dias"] + p.dias_cobertura_alvo)
        + d["estoque_seguranca"] - d["estoque_disponivel"]
    ).clip(lower=1)

    # Liquidar precifica o caixa que volta com o desconto declarado sobre
    # o preço médio — não o capital a custo, que é o que está preso hoje.
    acao[liquidar] = "LIQUIDAR"
    impacto[liquidar] = d["estoque_atual"] * d["preco_medio"] * (1 - p.desconto_liquidacao)

    # Promover precifica o capital excedente a custo: é o montante que a
    # promoção precisa liberar para a cobertura voltar ao teto de pausa.
    acao[promover] = "PROMOVER"
    impacto[promover] = excedente_un * d["custo_unitario"]

    # Pausar compra precifica só o carregamento anual do excedente: a
    # economia de não comprar, sem fingir que o estoque atual some.
    acao[pausar] = "PAUSAR_COMPRA"
    impacto[pausar] = excedente_un * d["custo_unitario"] * p.taxa_carregamento_anual

    d["acao"] = acao
    d["impacto_estimado_rs"] = impacto.round(2)
    d["qtd_sugerida_repor"] = qtd_sugerida.astype(int)
    d["pausar_compra"] = d["cobertura_dias"] > p.cobertura_pausar
    # Severidade alta só para REPOR_JA com risco relevante ou cobertura
    # menor que o lead time (ruptura antes de a reposição chegar, mesmo
    # comprando hoje); MONITORAR não tem severidade.
    d["severidade"] = np.where(
        (d["acao"] == "REPOR_JA") & ((d["risco_ruptura"] >= 0.30) | (d["cobertura_dias"] < d["lead_time_dias"])),
        "alta", np.where(d["acao"] == "MONITORAR", "-", "media"))
    # Prioridade: impacto manda; desempate pela urgência (menor cobertura / mais tempo morto).
    d["urgencia"] = np.where(d["acao"] == "REPOR_JA",
                             1 / (1 + d["cobertura_dias"].clip(upper=365)),
                             d["dias_sem_venda"] / 365)
    d["score_prioridade"] = (d["impacto_estimado_rs"] * (1 + d["urgencia"])).round(2)
    return d.sort_values("score_prioridade", ascending=False).reset_index(drop=True)


def resumir(d: pd.DataFrame, p: Parametros) -> dict:
    """KPIs da fotografia, para README, HTML e Streamlit usarem os mesmos números.

    Fonte única dos indicadores agregados: capital imobilizado total,
    capital morto e parado/excesso, custo de carregamento anual, SKUs a
    repor com margem em risco, receita potencial de liquidação, capital
    excedente a promover, contagem e impacto por ação e os parâmetros da
    rodada. Centralizar aqui impede que painel, relatório e documentação
    publiquem números divergentes da mesma fotografia.

    Parâmetros: DataFrame já analisado por 'analisar' e os parâmetros da
    rodada. Retorno: dict serializável em JSON.
    """
    por_acao = d.groupby("acao").agg(skus=("sku", "count"), impacto=("impacto_estimado_rs", "sum"))
    morto = d[d["classe_estoque"] == "morto"]
    parado = d[d["classe_estoque"].isin(["parado", "excesso"])]
    repor = d[d["acao"] == "REPOR_JA"]
    return {
        "skus_catalogo": int(len(d)),
        "skus_ativos_180d": int((d["vendas_180d"] > 0).sum()),
        "capital_imobilizado_total_rs": round(float(d["capital_imobilizado"].sum()), 2),
        "capital_morto_rs": round(float(morto["capital_imobilizado"].sum()), 2),
        "skus_mortos": int(len(morto)),
        "capital_parado_excesso_rs": round(float(parado["capital_imobilizado"].sum()), 2),
        # Percentual do capital preso em morto/parado/excesso: o indicador
        # de manchete da fotografia. Denominador com piso de 1 para catálogo
        # vazio não gerar divisão por zero.
        "pct_capital_morto_parado": round(
            float(100 * (morto["capital_imobilizado"].sum() + parado["capital_imobilizado"].sum())
                  / max(d["capital_imobilizado"].sum(), 1)), 1),
        "custo_carregamento_ano_rs": round(float(d["custo_carregamento_ano"].sum()), 2),
        "skus_repor_ja": int(len(repor)),
        "skus_repor_severidade_alta": int((repor["severidade"] == "alta").sum()),
        "margem_em_risco_repor_rs": round(float(repor["impacto_estimado_rs"].sum()), 2),
        "receita_liquidacao_potencial_rs": round(
            float(d.loc[d["acao"] == "LIQUIDAR", "impacto_estimado_rs"].sum()), 2),
        "capital_excedente_promover_rs": round(
            float(d.loc[d["acao"] == "PROMOVER", "impacto_estimado_rs"].sum()), 2),
        "acoes": {a: {"skus": int(r.skus), "impacto_rs": round(float(r.impacto), 2)}
                  for a, r in por_acao.iterrows()},
        # Parâmetros gravados junto: sem eles, o JSON não é reproduzível.
        "parametros": vars(p),
    }


def gerar_html_alertas(d: pd.DataFrame, resumo: dict, destino: Path) -> None:
    """Alerta simulado: HTML standalone (sem assets externos), pronto p/ anexar em e-mail.

    Relatório de uma página com os KPIs de 'resumir' e o top 25 de ações
    priorizadas. CSS embutido e nenhum recurso externo: o arquivo abre
    igual no navegador, em anexo de e-mail ou arquivado. O SKU é truncado
    nos 8 primeiros caracteres porque o identificador completo da base
    pública não ajuda a leitura operacional.

    Parâmetros: DataFrame analisado, dict de 'resumir' e caminho de
    destino. Retorno: None; grava o arquivo HTML.
    """
    top = d[d["acao"] != "MONITORAR"].head(25)
    linhas = "\n".join(
        f"<tr><td>{i+1}</td><td><code>{r.sku[:8]}…</code></td><td>{r.categoria}</td>"
        f"<td><b>{r.acao}</b></td><td>{r.estoque_atual:.0f}</td>"
        f"<td>{'∞' if math.isinf(r.cobertura_dias) else f'{r.cobertura_dias:.0f}'}</td>"
        f"<td>{r.risco_ruptura:.0%}</td><td>R$ {r.impacto_estimado_rs:,.2f}</td></tr>"
        for i, r in enumerate(top.itertuples())
    )
    html = f"""<!DOCTYPE html><html lang="pt-BR"><head><meta charset="utf-8">
<title>Alertas de estoque — loja-modelo</title>
<style>body{{font-family:system-ui,sans-serif;margin:2rem;color:#123}}
h1{{color:#0b6e6e}}table{{border-collapse:collapse;width:100%}}
th,td{{border:1px solid #cfe3e3;padding:.4rem .6rem;text-align:left}}
th{{background:#e6f4f4}}.kpis{{display:flex;gap:1rem;flex-wrap:wrap}}
.kpi{{background:#eef7f7;border:1px solid #cfe3e3;border-radius:8px;padding:1rem}}
.kpi b{{font-size:1.3rem;color:#0b6e6e}}</style></head><body>
<h1>Alertas de estoque — ruptura e estoque morto</h1>
<p>Loja-modelo (vendedor real anonimizado da Olist, fotografia de 31/08/2018;
estoque/custo simulados e declarados — ver README). Gerado por
<code>src/ferramenta.py</code>. Em produção, este relatório iria por e-mail/
WhatsApp toda segunda de manhã, só com o que mudou.</p>
<div class="kpis">
<div class="kpi">Capital imobilizado<br><b>R$ {resumo['capital_imobilizado_total_rs']:,.2f}</b></div>
<div class="kpi">Capital morto<br><b>R$ {resumo['capital_morto_rs']:,.2f}</b> ({resumo['skus_mortos']} SKUs)</div>
<div class="kpi">Repor já<br><b>{resumo['skus_repor_ja']} SKUs</b><br>margem em risco R$ {resumo['margem_em_risco_repor_rs']:,.2f}</div>
<div class="kpi">Liquidação potencial<br><b>R$ {resumo['receita_liquidacao_potencial_rs']:,.2f}</b></div>
</div>
<h2>Top 25 ações priorizadas</h2>
<table><tr><th>#</th><th>SKU</th><th>Categoria</th><th>Ação</th><th>Estoque</th>
<th>Cobertura (dias)</th><th>Risco ruptura</th><th>Impacto estimado</th></tr>
{linhas}</table>
<p><small>Impacto é estimativa pelas regras do README (margem em risco, receita de
liquidação a 40% off, capital excedente a custo), não valor contábil.</small></p>
</body></html>"""
    destino.write_text(html, encoding="utf-8")


def main() -> None:
    """Interface de linha de comando do motor de regras.

    Lê a tabela de entrada, aplica 'analisar' e 'resumir' com os
    parâmetros informados e grava as quatro saídas do projeto:
    'dados/acoes_priorizadas.csv' (todos os SKUs),
    'dados/alertas.csv' (só quem tem ação), 'dados/resultados.json'
    (KPIs) e 'relatorio_alertas.html'. Imprime o resumo em JSON e o
    top 10 de ações para conferência imediata da rodada.
    """
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--entrada", type=Path, default=RAIZ / "dados" / "entrada_skus.csv")
    ap.add_argument("--nivel-servico", type=float, default=0.95, choices=sorted(Z_POR_NIVEL))
    ap.add_argument("--taxa-carregamento", type=float, default=0.24)
    args = ap.parse_args()

    p = Parametros(nivel_servico=args.nivel_servico, taxa_carregamento_anual=args.taxa_carregamento)
    d = analisar(pd.read_csv(args.entrada), p)
    resumo = resumir(d, p)

    # Seleção e ordem das colunas da saída: decisão primeiro (ação, score,
    # impacto), depois as métricas que a justificam e, por fim, os dados
    # de entrada que permitem auditar a regra linha a linha.
    colunas = ["sku", "categoria", "curva_abc", "acao", "score_prioridade", "impacto_estimado_rs",
               "estoque_atual", "estoque_em_transito", "demanda_dia", "cobertura_dias", "giro_anual",
               "ponto_reposicao", "estoque_seguranca", "risco_ruptura", "dias_sem_venda",
               "classe_estoque", "capital_imobilizado", "severidade", "tendencia_alta", "qtd_sugerida_repor", "preco_medio",
               "custo_unitario", "lead_time_dias", "vendas_30d", "vendas_90d", "vendas_180d"]
    saida = d[colunas].copy()
    # Cobertura infinita (demanda zero) vira 999 no CSV: infinito quebra
    # planilha e BI, e 999 dias já comunica 'sem giro' sem ambiguidade.
    saida["cobertura_dias"] = saida["cobertura_dias"].replace(np.inf, 999).round(1)
    for c in ["demanda_dia", "giro_anual", "ponto_reposicao", "estoque_seguranca", "risco_ruptura"]:
        saida[c] = saida[c].round(3)
    saida.to_csv(RAIZ / "dados" / "acoes_priorizadas.csv", index=False)
    saida[saida["acao"] != "MONITORAR"].to_csv(RAIZ / "dados" / "alertas.csv", index=False)
    (RAIZ / "dados" / "resultados.json").write_text(
        json.dumps(resumo, ensure_ascii=False, indent=2), encoding="utf-8")
    gerar_html_alertas(d, resumo, RAIZ / "relatorio_alertas.html")

    print(json.dumps(resumo, ensure_ascii=False, indent=2))
    print("\nTop 10 ações:")
    print(saida.head(10)[["sku", "acao", "impacto_estimado_rs", "cobertura_dias",
                          "risco_ruptura", "qtd_sugerida_repor"]].to_string(index=False))


if __name__ == "__main__":
    main()
