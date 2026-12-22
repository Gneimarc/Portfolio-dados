"""App Streamlit do painel da manhã (demonstração com hospital simulado).

Rodar:  streamlit run app_streamlit.py
Em produção, troque os CSVs simulados pela exportação do prontuário/NIR
seguindo o mesmo esquema (ver README, seção "Como plugar num hospital real").
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import streamlit as st

RAIZ = Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ / "src"))
from avaliar_e_painel import treinar_simulado  # noqa: E402
from previsao_alta import montar_painel  # noqa: E402

st.set_page_config(page_title="Painel da manhã — altas e leitos", layout="wide")
st.title("Painel da manhã: quem tem alta hoje e quais leitos liberam?")
st.caption("Hospital simulado declarado (220 leitos, calibrado no Projeto 4). "
           "Probabilidade não é ordem de alta: decisão é sempre clínica.")


@st.cache_data
def carregar():
    inter = pd.read_csv(RAIZ / "dados/internacoes_simuladas.csv",
                        parse_dates=["data_admissao", "data_alta"])
    manhas = pd.read_csv(RAIZ / "dados/manhas_simuladas.csv", parse_dates=["data"])
    modelo, metricas, _, _ = treinar_simulado(manhas)
    return inter, manhas, modelo, metricas


inter, manhas, modelo, metricas = carregar()
data = st.sidebar.date_input("Manhã do painel", value=pd.Timestamp("2025-10-27"))
limiar = st.sidebar.slider("Limiar de ação (p de alta hoje)", 0.15, 0.70, 0.35, 0.05)
st.sidebar.metric("AUC do modelo (ano de teste simulado)", metricas["auc"])
st.sidebar.metric("Precisão no limiar 0,35", f"{metricas['precisao']:.0%}")

pacientes, resumo = montar_painel(inter, modelo, pd.Timestamp(data), manhas=manhas)
c1, c2, c3, c4 = st.columns(4)
c1.metric("Ocupados às 7h", int(resumo["ocupados_7h"].sum()),
          f"{resumo['ocupados_7h'].sum() / resumo['leitos'].sum():.0%} dos leitos")
c2.metric("Altas esperadas hoje", round(resumo["altas_esperadas_hoje"].sum(), 1))
c3.metric("Demanda esperada", round(resumo["demanda_esperada_admissoes"].sum(), 1))
c4.metric("Saldo esperado", round(resumo["saldo_esperado_hoje"].sum(), 1))

st.subheader("Resumo por especialidade")
st.dataframe(resumo, use_container_width=True)
st.bar_chart(resumo.set_index("especialidade")[
    ["altas_esperadas_hoje", "demanda_esperada_admissoes"]])

st.subheader(f"Ações de fluxo (p ≥ {limiar:.2f})")
acoes = pacientes[pacientes["p_alta_hoje"] >= limiar]
st.dataframe(acoes[["id_internacao", "especialidade", "idade", "dias_ja",
                    "gravidade", "exame_pendente", "parecer_pendente",
                    "p_alta_hoje", "p_alta_ate_amanha",
                    "dias_restantes_esperados", "acao"]].round(3),
             use_container_width=True)
st.download_button("Baixar painel completo (CSV)",
                   pacientes.round(3).to_csv(index=False),
                   file_name=f"painel_{data}.csv", mime="text/csv")
