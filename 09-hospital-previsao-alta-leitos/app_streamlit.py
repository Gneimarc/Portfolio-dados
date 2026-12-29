"""App Streamlit do painel da manhã (demonstração com hospital simulado).

Rodar: 'streamlit run app_streamlit.py'
Em produção, troque os CSVs simulados pela exportação do prontuário/NIR
seguindo o mesmo esquema (ver 'README.md', seção de integração hospitalar).

Objetivo: apresentar o painel da manhã de forma interativa — ocupação,
altas esperadas, demanda, saldo por especialidade e lista de ações de
fluxo filtrável por limiar de probabilidade.
Entradas: 'dados/internacoes_simuladas.csv' e 'dados/manhas_simuladas.csv';
na barra lateral, a data da manhã e o limiar de ação escolhidos pelo usuário.
Saídas: indicadores, tabela e gráfico por especialidade, lista de ações e
botão de download do painel completo em CSV. Nenhum dado é gravado.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import streamlit as st

# Caminhos relativos à raiz do projeto e import do núcleo em 'src/', para o
# comando 'streamlit run app_streamlit.py' funcionar a partir da raiz.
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
    """Carrega os CSVs e treina o modelo uma única vez por sessão.

    O cache evita retreinar a cada interação (troca de data ou limiar):
    só a montagem do painel, que é barata, roda de novo. Saída: internações,
    manhãs, modelo ajustado e métricas do ano de teste simulado.
    """
    inter = pd.read_csv(RAIZ / "dados/internacoes_simuladas.csv",
                        parse_dates=["data_admissao", "data_alta"])
    manhas = pd.read_csv(RAIZ / "dados/manhas_simuladas.csv", parse_dates=["data"])
    modelo, metricas, _, _ = treinar_simulado(manhas)
    return inter, manhas, modelo, metricas


inter, manhas, modelo, metricas = carregar()
# Controles da barra lateral: a data define o censo das 7h; o limiar define
# quem entra na lista de ações. AUC e precisão exibidas contextualizam o
# quanto confiar na sinalização antes de agir sobre ela.
data = st.sidebar.date_input("Manhã do painel", value=pd.Timestamp("2025-10-27"))
limiar = st.sidebar.slider("Limiar de ação (p de alta hoje)", 0.15, 0.70, 0.35, 0.05)
st.sidebar.metric("AUC do modelo (ano de teste simulado)", metricas["auc"])
st.sidebar.metric("Precisão no limiar 0,35", f"{metricas['precisao']:.0%}")

pacientes, resumo = montar_painel(inter, modelo, pd.Timestamp(data), manhas=manhas)
# Indicadores do topo: ocupação atual contra altas e demanda esperadas —
# o saldo resume se o dia tende a liberar ou a apertar leitos.
c1, c2, c3, c4 = st.columns(4)
c1.metric("Ocupados às 7h", int(resumo["ocupados_7h"].sum()),
          f"{resumo['ocupados_7h'].sum() / resumo['leitos'].sum():.0%} dos leitos")
c2.metric("Altas esperadas hoje", round(resumo["altas_esperadas_hoje"].sum(), 1))
c3.metric("Demanda esperada", round(resumo["demanda_esperada_admissoes"].sum(), 1))
c4.metric("Saldo esperado", round(resumo["saldo_esperado_hoje"].sum(), 1))

# Detalhe por especialidade: é onde a gestão realoca leitos e equipes,
# pois o saldo agregado pode esconder aperto localizado.
st.subheader("Resumo por especialidade")
st.dataframe(resumo, use_container_width=True)
st.bar_chart(resumo.set_index("especialidade")[
    ["altas_esperadas_hoje", "demanda_esperada_admissoes"]])

# Lista acionável ordenada por probabilidade (ordem vinda do núcleo):
# quem tem pendência removível aparece com a ação correspondente.
st.subheader(f"Ações de fluxo (p ≥ {limiar:.2f})")
acoes = pacientes[pacientes["p_alta_hoje"] >= limiar]
st.dataframe(acoes[["id_internacao", "especialidade", "idade", "dias_ja",
                    "gravidade", "exame_pendente", "parecer_pendente",
                    "p_alta_hoje", "p_alta_ate_amanha",
                    "dias_restantes_esperados", "acao"]].round(3),
             use_container_width=True)
# Exportação para a rotina do NIR (planilha/reunião), com todos os
# internados e não só os sinalizados pelo limiar.
st.download_button("Baixar painel completo (CSV)",
                   pacientes.round(3).to_csv(index=False),
                   file_name=f"painel_{data}.csv", mime="text/csv")
