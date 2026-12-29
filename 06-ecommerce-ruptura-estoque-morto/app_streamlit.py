#!/usr/bin/env python3
"""
Painel Streamlit do lojista: ruptura e estoque morto por SKU.

Objetivo
--------
Expor o motor de regras de 'src/ferramenta.py' numa interface interativa,
sem duplicar nenhuma regra: painel e linha de comando chamam as mesmas
funções 'analisar' e 'resumir', portanto produzem os mesmos números para
os mesmos parâmetros. O lojista ajusta a política (nível de serviço,
custo de carregamento, desconto de liquidação), pode subir o CSV do
próprio ERP e baixa a lista de ações priorizadas.

Entradas
--------
Parâmetros da barra lateral e, opcionalmente, um CSV enviado pelo
usuário no formato de 'dados/entrada_skus.csv'. Sem envio, usa a
loja-modelo do projeto (vendedor real anonimizado da Olist, com
estoque/custo simulados e declarados).

Saídas
--------
Quatro indicadores no topo (capital imobilizado, capital morto, SKUs a
repor com severidade alta e liquidação potencial), a tabela de ações
filtrável por tipo de ação e o download da lista filtrada em
'acoes_priorizadas.csv'. Nenhum arquivo é gravado no servidor: a saída
é a tela e o download do usuário.

Uso: 'streamlit run app_streamlit.py'
"""
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

# Importação do motor sem instalar pacote: 'src/' entra no caminho a
# partir da localização deste arquivo, como nos testes e no CLI.
RAIZ = Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ / "src"))
from ferramenta import Parametros, analisar, resumir  # noqa: E402

st.set_page_config(page_title="Ruptura e estoque morto", layout="wide")
st.title("Ruptura e estoque morto — ações priorizadas por SKU")
# Declaração de proveniência visível na tela: quem abre o painel precisa
# saber, sem ler a documentação, o que é dado real e o que é simulado.
st.caption(
    "Loja-modelo: vendedor real anonimizado da Olist (demanda/preço reais; "
    "estoque/custo simulados e declarados — ver README). Suba o CSV do seu "
    "ERP no mesmo formato para usar com os seus dados."
)

# Parâmetros de política na barra lateral. Os padrões repetem os de
# 'Parametros' (95% de nível de serviço, 24% de carregamento, 40% de
# desconto) para o painel abrir exatamente na fotografia publicada.
with st.sidebar:
    st.header("Parâmetros")
    nivel = st.selectbox("Nível de serviço (curva A)", [0.90, 0.95, 0.975, 0.98, 0.99], index=1)
    taxa = st.slider("Custo de carregamento (% ao ano)", 0, 60, 24) / 100
    desconto = st.slider("Desconto de liquidação (%)", 0, 80, 40) / 100
    arquivo = st.file_uploader("CSV de entrada (opcional)", type="csv")

# CSV do usuário tem precedência; sem envio, a loja-modelo. A análise é
# refeita a cada interação — o Streamlit reexecuta o script inteiro — o
# que é barato neste tamanho de catálogo e dispensa cache.
entrada = pd.read_csv(arquivo) if arquivo else pd.read_csv(RAIZ / "dados" / "entrada_skus.csv")
p = Parametros(nivel_servico=nivel, taxa_carregamento_anual=taxa, desconto_liquidacao=desconto)
d = analisar(entrada, p)
r = resumir(d, p)

# Indicadores de manchete vindos de 'resumir': os mesmos KPIs do
# 'dados/resultados.json' e do relatório HTML, sem recálculo na tela.
c1, c2, c3, c4 = st.columns(4)
c1.metric("Capital imobilizado", f"R$ {r['capital_imobilizado_total_rs']:,.2f}")
c2.metric("Capital morto", f"R$ {r['capital_morto_rs']:,.2f}", f"{r['skus_mortos']} SKUs")
c3.metric("Repor já (severidade alta)", f"{r['skus_repor_severidade_alta']} SKUs",
          f"margem em risco R$ {r['margem_em_risco_repor_rs']:,.2f}")
c4.metric("Liquidação potencial", f"R$ {r['receita_liquidacao_potencial_rs']:,.2f}")

# Filtro de ação com padrão operacional: tudo que exige decisão aparece;
# MONITORAR fica fora por padrão para a tabela abrir como lista de
# trabalho, não como catálogo completo.
acao = st.multiselect("Filtrar ação", sorted(d["acao"].unique()),
                      default=[a for a in sorted(d["acao"].unique()) if a != "MONITORAR"])
tabela = d[d["acao"].isin(acao)][
    ["sku", "categoria", "curva_abc", "acao", "severidade", "impacto_estimado_rs",
     "estoque_atual", "cobertura_dias", "risco_ruptura", "dias_sem_venda",
     "capital_imobilizado", "qtd_sugerida_repor"]
].copy()
# Cobertura infinita (demanda zero) exibida como 999, mesmo critério do
# CSV do CLI: infinito quebra ordenação e leitura na grade.
tabela["cobertura_dias"] = tabela["cobertura_dias"].replace(float("inf"), 999).round(0)
st.dataframe(tabela, use_container_width=True, hide_index=True)
# Download da tabela exatamente como filtrada na tela: o que o lojista
# vê é o que ele leva para a rotina de compra/promoção.
st.download_button("Baixar ações priorizadas (CSV)",
                   tabela.to_csv(index=False).encode("utf-8"),
                   "acoes_priorizadas.csv", "text/csv")
st.caption("Impacto estimado pelas regras do README — estimativa para priorizar, não valor contábil.")
