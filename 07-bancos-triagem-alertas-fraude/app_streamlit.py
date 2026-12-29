"""App Streamlit — mesa de triagem de alertas de fraude.

Uso:
    'pip install -r requirements.txt'
    'python dados/baixar_dados.py && python src/analise.py'   # gera a fila
    'streamlit run app_streamlit.py'

A tela reproduz a decisão do analista de prevenção: dada a capacidade de
revisão do dia e as premissas de custo da operação, qual é a ordem da fila,
o que bloquear/revisar/liberar e quanto da perda esperada fica coberto.
Se o CSV trouxer o desfecho (coluna 'fraude', avaliação retrospectiva),
o app mostra também a captura real contra a fila cronológica (FIFO).

Objetivo
--------
Dar à operação uma mesa de triagem interativa: ajustar capacidade e
premissas de custo e ver, na hora, a ordem da fila, a repartição das ações
e a cobertura da perda esperada.

Entradas
--------
'dados/alertas_priorizados.csv' gerado pelo pipeline ou CSV de alertas
enviado na barra lateral (colunas 'valor' e 'p_fraude'; opcionais 'tempo'
e 'fraude'); capacidade e custos definidos nos controles da barra lateral.

Saídas
------
Indicadores da fila, comparação retrospectiva quando há desfecho, tabela
dos primeiros alertas com justificativa e download da fila completa.
"""

from __future__ import annotations

import pathlib
import sys

import pandas as pd
import streamlit as st

# Núcleo importado de 'src/' por caminho relativo: a mesma regra de
# priorização da CLI e do pipeline, sem duplicar lógica na interface.
sys.path.insert(0, str(pathlib.Path(__file__).parent / "src"))
from triagem import (  # noqa: E402
    alertas_para_capturar,
    curva_captura,
    ordenar_por_estrategia,
    priorizar,
    resumo_capacidade,
)

RAIZ = pathlib.Path(__file__).resolve().parent
ARQUIVO_PADRAO = RAIZ / "dados" / "alertas_priorizados.csv"

st.set_page_config(page_title="Triagem de alertas de fraude", layout="wide")
st.title("Triagem e priorização de alertas de fraude")
st.caption(
    "Fila ordenada por perda esperada = P(fraude) × valor. "
    "Ação sugerida = menor custo esperado entre bloquear, revisar e liberar."
)

# --- Entrada de dados -------------------------------------------------------
enviado = st.sidebar.file_uploader(
    "Alertas (CSV com valor,p_fraude[,tempo,fraude])", type="csv"
)
if enviado is not None:
    alertas = pd.read_csv(enviado)
elif ARQUIVO_PADRAO.exists():
    alertas = pd.read_csv(ARQUIVO_PADRAO)
    st.sidebar.info("Usando a fila gerada pelo pipeline (período de teste da base ULB).")
else:
    st.error(
        "Nenhuma fila encontrada. Rode `python dados/baixar_dados.py` e "
        "`python src/analise.py`, ou envie um CSV de alertas na barra lateral."
    )
    st.stop()

# Sem coluna de tempo, a ordem do CSV faz o papel de ordem de chegada
# para a comparação com a fila cronológica (FIFO).
if "tempo" not in alertas.columns:
    alertas["tempo"] = range(len(alertas))

# --- Premissas operacionais -------------------------------------------------
st.sidebar.header("Capacidade e custos")
capacidade = st.sidebar.slider(
    "Alertas que o time revisa no período", 10, max(10, len(alertas)),
    min(200, len(alertas)), step=10,
)
custo_revisao = st.sidebar.number_input(
    "Custo de revisar um alerta", min_value=0.0, value=15.0, step=1.0,
    help="Tempo do analista, na unidade monetária dos valores.",
)
custo_friccao = st.sidebar.number_input(
    "Custo de bloquear cliente legítimo", min_value=0.0, value=60.0, step=5.0,
    help="Contato, retrabalho e churn de quem foi barrado sem ser fraude.",
)
multiplicador = st.sidebar.slider(
    "Multiplicador de perda (custo total por unidade fraudada)",
    1.0, 6.0, 1.0, step=0.5,
    help="1,0 = só o valor da transação (conservador). A LexisNexis mede "
         "mais de 5× somando investigação, reembolso e reputação.",
)

# Recálculo a cada interação: mudar capacidade ou premissa de custo
# reordena a fila e redistribui as ações imediatamente, que é o ponto
# da mesa de triagem (testar o ponto de operação antes de adotá-lo).
fila = priorizar(alertas, custo_revisao, custo_friccao, multiplicador)
topo = fila.head(capacidade)

# --- Indicadores ------------------------------------------------------------
colunas = st.columns(4)
colunas[0].metric("Alertas na fila", f"{len(fila):,}")
colunas[1].metric("Perda esperada total", f"{fila['perda_esperada'].sum():,.0f}")
colunas[2].metric(
    f"Cobertura dos {capacidade} primeiros",
    f"{topo['perda_esperada'].sum() / fila['perda_esperada'].sum():.1%}",
    help="Fração da perda esperada concentrada no topo revisável da fila.",
)
contagem_acoes = fila["acao_sugerida"].value_counts()
colunas[3].metric(
    "Bloquear / revisar / liberar",
    f"{contagem_acoes.get('bloquear', 0)} / {contagem_acoes.get('revisar', 0)} / "
    f"{contagem_acoes.get('liberar', 0)}",
)

# --- Avaliação retrospectiva (quando há desfecho) ---------------------------
# Só aparece quando o CSV traz o desfecho conhecido; em operação real essa
# coluna não existe no momento da decisão, então nada aqui alimenta a fila.
if "fraude" in fila.columns:
    st.subheader("Captura real: fila priorizada × cronológica (FIFO)")
    linhas = []
    for nome in ["priorizada (perda esperada)", "só probabilidade",
                 "cronológica (FIFO)"]:
        ordenados = ordenar_por_estrategia(fila, nome)
        resumo = resumo_capacidade(ordenados, capacidade)
        linhas.append(
            {
                "estratégia": nome,
                f"valor fraudado capturado revisando {capacidade}":
                    f"{resumo['pct_valor_fraude']:.1%}",
                "casos capturados": f"{resumo['pct_fraudes']:.1%}",
                "falsos positivos revisados":
                    resumo["falsos_positivos_revisados"],
                "alertas p/ 80% do valor":
                    alertas_para_capturar(ordenados, 0.8, "valor"),
                "alertas p/ 90% do valor":
                    alertas_para_capturar(ordenados, 0.9, "valor"),
            }
        )
    st.dataframe(pd.DataFrame(linhas), hide_index=True, use_container_width=True)

    curva_pri = curva_captura(ordenar_por_estrategia(fila, "priorizada (perda esperada)"))
    curva_fifo = curva_captura(ordenar_por_estrategia(fila, "cronológica (FIFO)"))
    grafico = pd.DataFrame(
        {
            "alertas revisados": curva_pri["alertas_revisados"],
            "priorizada (% do valor)": 100 * curva_pri["pct_valor_fraude"],
            "FIFO (% do valor)": 100 * curva_fifo["pct_valor_fraude"],
        }
    ).set_index("alertas revisados")
    st.line_chart(grafico)

# --- Fila do dia -------------------------------------------------------------
st.subheader(f"Fila do dia — {capacidade} primeiros alertas")
colunas_exibir = ["posicao_fila", "acao_sugerida", "valor", "p_fraude",
                  "perda_esperada", "justificativa"]
if "sinais_principais" in fila.columns:
    colunas_exibir.append("sinais_principais")
st.dataframe(
    topo[colunas_exibir].style.format(
        {"valor": "{:.2f}", "p_fraude": "{:.1%}", "perda_esperada": "{:.2f}"}
    ),
    hide_index=True,
    use_container_width=True,
)
# Download da fila completa para a operação consumir fora da tela
# (sistema de casos, planilha de acompanhamento do turno).
st.download_button(
    "Baixar fila priorizada completa (CSV)",
    fila.to_csv(index=False).encode("utf-8"),
    file_name="fila_priorizada.csv",
    mime="text/csv",
)
st.caption(
    "Justificativa por alerta: probabilidade, valor em risco e os três custos "
    "esperados comparados. Sinais principais = maiores contribuições ao "
    "log-odds do modelo (componentes V1–V28 da base pública, anonimizados "
    "por PCA na fonte; numa operação real seriam sinais nomeados como "
    "dispositivo novo, distância geográfica e velocidade de transações)."
)
