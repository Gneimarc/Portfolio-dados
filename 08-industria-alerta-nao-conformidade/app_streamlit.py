"""App Streamlit — painel de alerta precoce de não conformidade.

Uso:  'streamlit run app_streamlit.py'

Duas abas:
1. Linha de usinagem (simulada declarada): escore por lote, semáforo, ação
   recomendada e custo; sliders de limiar e de premissas de custo para o
   gestor de qualidade testar o ponto de operação.
2. SECOM real (UCI): modelo de sensores, curva de captura e orçamento de
   inspeção — quantas unidades segregar para capturar quantas falhas.

Objetivo
--------
Dar à gestão de qualidade um painel interativo para testar o ponto de
operação do alerta (limiares e premissas de custo) e o orçamento de
inspeção do modelo de sensores, vendo o efeito na hora.

Entradas
--------
'dados/linha_simulada.csv' e 'dados/secom.csv.gz', gerados antes pelos
scripts de 'dados/'; limiares, custo de atraso e orçamento de inspeção
definidos nos controles da tela.

Saídas
--------
Indicadores de recall, precisão, antecedência e custo evitado; gráficos
de deriva e escore; tabela de lotes alertados com ação recomendada;
métricas e sensores de maior peso do modelo SECOM.
"""
from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path

import pandas as pd
import streamlit as st

RAIZ = Path(__file__).resolve().parent
# Núcleo importado de 'src/' por caminho relativo: a mesma regra de
# pontuação da CLI e da análise, sem duplicar lógica na interface.
sys.path.insert(0, str(RAIZ / "src"))
import alerta as A  # noqa: E402
from alerta import CUSTOS, avaliar_alertas, custo_evitado, pontuar_lotes, treinar_secom  # noqa: E402

st.set_page_config(page_title="Alerta precoce de não conformidade", layout="wide")
st.title("Alerta precoce de não conformidade")
st.caption("Sinalizar o lote/turno em risco ANTES da inspeção final — quando ainda dá "
           "para ajustar o processo em vez de pagar retrabalho, refugo e atraso. "
           "Autor: Glaube Neimar Carneiro (físico, analista de dados, Curitiba/PR).")

aba_linha, aba_secom = st.tabs(["Linha de usinagem (CEP)", "SECOM real (sensores)"])

with aba_linha:
    st.info("Dados **simulados declarados** (verdade plantada conhecida) — ver README. "
            "A base real é a aba SECOM.")
    col1, col2, col3 = st.columns(3)
    limiar_amarelo = col1.slider("Limiar amarelo", 30, 70, int(A.LIMIAR_AMARELO))
    limiar_vermelho = col2.slider("Limiar vermelho", 55, 90, int(A.LIMIAR_VERMELHO))
    custo_atraso = col3.number_input("Custo de atraso por lote NC (R$)",
                                     value=int(CUSTOS.custo_atraso_lote_nc), step=100)
    # Os limiares são globais do núcleo lidos por 'pontuar_lotes'; ajustá-los
    # aqui é o mecanismo de testar o ponto de operação na tela.
    A.LIMIAR_AMARELO, A.LIMIAR_VERMELHO = float(limiar_amarelo), float(limiar_vermelho)
    # Premissa alternativa via 'replace': o objeto padrão de custos,
    # congelado, permanece intacto para as demais avaliações.
    custos = replace(CUSTOS, custo_atraso_lote_nc=float(custo_atraso))

    # Repontuação a cada interação: mover limiar ou custo recalcula
    # semáforo, avaliação e custo evitado imediatamente.
    linha = pd.read_csv(RAIZ / "dados/linha_simulada.csv")
    p = pontuar_lotes(linha, custos=custos)
    av, cu = avaliar_alertas(p), custo_evitado(p, custos)

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Recall do alerta", f"{av['recall']:.0%}",
              help="Lotes NC na inspeção final que já estavam alertados")
    m2.metric("Precisão (horizonte 3 lotes)", f"{av['precisao_horizonte_3_lotes']:.0%}")
    m3.metric("Antecedência mediana", f"{av['antecedencia_mediana_lotes']:.0f} lotes",
              help="Lotes entre o 1º alerta do ciclo e a 1ª reprovação")
    m4.metric("Custo evitado estimado", f"R$ {cu['custo_evitado_rs']:,.0f}".replace(",", "."),
              f"{cu['reducao_pct']:.1f}% do custo da NC tardia")

    st.line_chart(p.set_index("lote")[["media_amostra_mm"]], height=260)
    st.caption("Média da amostra em processo (mm). Especificação 24,94–25,06; "
               "a deriva é o desgaste da ferramenta.")
    st.bar_chart(p.set_index("lote")[["escore_risco"]], height=260)

    st.subheader("Lotes alertados e ação recomendada")
    alertas = p[p["semaforo"] != "verde"][
        ["lote", "turno", "media_amostra_mm", "escore_risco", "semaforo",
         "frac_defeituosa_esperada", "custo_se_nc_final_rs", "acao_recomendada"]]
    st.dataframe(alertas, width="stretch", hide_index=True)

with aba_secom:
    st.info("Dados **reais**: SECOM (UCI), 1.567 unidades de uma linha de "
            "semicondutores, 590 sensores, falha conhecida só no teste final (6,64%).")
    orcamento = st.slider("Orçamento de inspeção (% de unidades mais arriscadas a segregar)",
                          5, 40, 15) / 100
    # O modelo é retreinado a cada mudança de orçamento para o limiar de
    # alerta acompanhar o orçamento escolhido; a validação interna do
    # núcleo garante que isso não olha o período de teste.
    secom = pd.read_csv(RAIZ / "dados/secom.csv.gz", parse_dates=["timestamp"])
    with st.spinner("Treinando (validação rolling-origin + teste cronológico)..."):
        _, met = treinar_secom(secom, orcamento_alerta=orcamento)
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("AUC (teste futuro)", f"{met['auc_teste']:.3f}")
    m2.metric("Unidades alertadas", f"{met['frac_alertada_teste']:.1%}")
    m3.metric("Falhas capturadas (recall)", f"{met['recall_teste']:.1%}")
    m4.metric("Precisão do alerta", f"{met['precisao_teste']:.1%}",
              f"{met['lift_precisao']:.1f}× a taxa base de {met['taxa_falha_teste']:.1%}")
    st.subheader("Sensores que mais pesam (coeficiente por +1σ)")
    st.bar_chart(pd.DataFrame(met["top_sensores"]).set_index("sensor")["coeficiente"])
    st.caption("Sensores anonimizados na base pública; numa fábrica, cada coeficiente "
               "aponta a variável de processo a investigar primeiro (Ishikawa guiado por dados).")
