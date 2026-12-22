#!/usr/bin/env python3
"""
App Streamlit — painel do lojista (mesmo motor do CLI, sem regra duplicada).

    streamlit run app_streamlit.py

O lojista mexe nos parâmetros (nível de serviço, custo de carregamento,
desconto de liquidação), pode subir o CSV do próprio ERP no formato de
dados/entrada_skus.csv e baixa a lista de ações priorizadas.
"""
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

RAIZ = Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ / "src"))
from ferramenta import Parametros, analisar, resumir  # noqa: E402

st.set_page_config(page_title="Ruptura e estoque morto", layout="wide")
st.title("Ruptura e estoque morto — ações priorizadas por SKU")
st.caption(
    "Loja-modelo: vendedor real anonimizado da Olist (demanda/preço reais; "
    "estoque/custo simulados e declarados — ver README). Suba o CSV do seu "
    "ERP no mesmo formato para usar com os seus dados."
)

with st.sidebar:
    st.header("Parâmetros")
    nivel = st.selectbox("Nível de serviço (curva A)", [0.90, 0.95, 0.975, 0.98, 0.99], index=1)
    taxa = st.slider("Custo de carregamento (% ao ano)", 0, 60, 24) / 100
    desconto = st.slider("Desconto de liquidação (%)", 0, 80, 40) / 100
    arquivo = st.file_uploader("CSV de entrada (opcional)", type="csv")

entrada = pd.read_csv(arquivo) if arquivo else pd.read_csv(RAIZ / "dados" / "entrada_skus.csv")
p = Parametros(nivel_servico=nivel, taxa_carregamento_anual=taxa, desconto_liquidacao=desconto)
d = analisar(entrada, p)
r = resumir(d, p)

c1, c2, c3, c4 = st.columns(4)
c1.metric("Capital imobilizado", f"R$ {r['capital_imobilizado_total_rs']:,.2f}")
c2.metric("Capital morto", f"R$ {r['capital_morto_rs']:,.2f}", f"{r['skus_mortos']} SKUs")
c3.metric("Repor já (severidade alta)", f"{r['skus_repor_severidade_alta']} SKUs",
          f"margem em risco R$ {r['margem_em_risco_repor_rs']:,.2f}")
c4.metric("Liquidação potencial", f"R$ {r['receita_liquidacao_potencial_rs']:,.2f}")

acao = st.multiselect("Filtrar ação", sorted(d["acao"].unique()),
                      default=[a for a in sorted(d["acao"].unique()) if a != "MONITORAR"])
tabela = d[d["acao"].isin(acao)][
    ["sku", "categoria", "curva_abc", "acao", "severidade", "impacto_estimado_rs",
     "estoque_atual", "cobertura_dias", "risco_ruptura", "dias_sem_venda",
     "capital_imobilizado", "qtd_sugerida_repor"]
].copy()
tabela["cobertura_dias"] = tabela["cobertura_dias"].replace(float("inf"), 999).round(0)
st.dataframe(tabela, use_container_width=True, hide_index=True)
st.download_button("Baixar ações priorizadas (CSV)",
                   tabela.to_csv(index=False).encode("utf-8"),
                   "acoes_priorizadas.csv", "text/csv")
st.caption("Impacto estimado pelas regras do README — estimativa para priorizar, não valor contábil.")
