"""App interativo — Calculadora de incerteza + decisão de conformidade.

Uso: 'streamlit run app_streamlit.py'
O técnico informa leituras repetidas, fontes Tipo B, erro e MPE; a
ferramenta monta o orçamento (GUM), valida por Monte Carlo, decide pelas
três regras da ILAC-G8 e gera o relatório para anexar ao certificado.

Objetivo: interface interativa da calculadora para uso em bancada, com os
valores do exemplo do paquímetro pré-preenchidos para conferência imediata.
Entradas: instrumento, unidade, MPE, leituras repetidas e fontes Tipo B
informados na barra lateral, além da regra de decisão do relatório.
Saídas: indicadores (erro, U, TUR, risco), vereditos das três regras,
alertas, tabela e gráficos do orçamento e de Monte Carlo, e botões de
download do relatório em Markdown e HTML. Nenhum dado é gravado.
"""
import matplotlib.pyplot as plt
import numpy as np
import streamlit as st

# Todo o cálculo vem do núcleo em 'src/': a interface só coleta entradas e
# apresenta resultados, sem duplicar regra metrológica.
from src.incerteza import (Fonte, decidir, fonte_tipo_a, montar_orcamento,
                           monte_carlo, risco_especifico)
from src.relatorio import relatorio_html, relatorio_markdown

st.set_page_config(page_title="Incerteza + Conformidade", layout="wide")
st.title("Calculadora de incerteza + decisão de conformidade")
st.caption("GUM (JCGM 100) · Monte Carlo (JCGM 101) · regras ILAC-G8:09/2019 "
           "· ISO/IEC 17025 §7.8.6")

# Barra lateral = folha de entrada da calibração: especificação, leituras
# repetidas (Tipo A) e fontes Tipo B, na ordem em que o técnico as levanta.
with st.sidebar:
    st.header("Instrumento e especificação")
    instrumento = st.text_input("Instrumento / ponto",
                                "Paquímetro digital 0–150 mm, ponto de 100 mm")
    unidade = st.text_input("Unidade", "mm")
    mpe = st.number_input("MPE (±)", value=0.05, min_value=1e-9, format="%.4f")
    st.header("Leituras repetidas (erros)")
    texto = st.text_area("Uma por linha ou separadas por vírgula",
                         "0.038, 0.041, 0.036, 0.040, 0.039, "
                         "0.037, 0.042, 0.038, 0.040, 0.039")
    st.header("Fontes Tipo B")
    u_cert = st.number_input("Certificado do padrão: U", value=0.008,
                             format="%.4f")
    k_cert = st.number_input("k do certificado", value=2.0, min_value=0.1)
    resolucao = st.number_input("Resolução do mostrador", value=0.01,
                                format="%.4f")
    a_temp = st.number_input("Temperatura ±a (retangular)", value=0.006,
                             format="%.4f")
    a_paral = st.number_input("Paralelismo/alinhamento ±a", value=0.008,
                              format="%.4f")
    a_deriva = st.number_input("Deriva do padrão ±a", value=0.005,
                               format="%.4f")
    a_forca = st.number_input("Força de medição ±a", value=0.007,
                              format="%.4f")
    regra = st.selectbox("Regra do relatório",
                         ["nao_binaria", "binaria", "simples"],
                         format_func=lambda r: {
                             "nao_binaria": "Não-binária w=U (ILAC-G8 §4.2.3)",
                             "binaria": "Binária w=U (ILAC-G8 §4.2.2)",
                             "simples": "Aceitação simples w=0 (§4.2.1)"}[r])

# Leitura tolerante do campo de leituras (vírgula ou ponto e vírgula);
# entrada inválida interrompe com mensagem clara em vez de número errado.
try:
    leituras = [float(x) for x in texto.replace(";", ",").split(",")
                if x.strip()]
    tipo_a, erro_medio, s = fonte_tipo_a(leituras)
except ValueError as exc:
    st.error(f"Leituras inválidas: {exc}")
    st.stop()

# Montagem do orçamento e da decisão com as entradas da tela; Monte Carlo
# roda a cada alteração para validar o resultado analítico em tempo real.
fontes = [tipo_a,
          Fonte.certificado("Padrão (certificado)", u_cert, k_cert, gl=50),
          Fonte.resolucao(resolucao),
          Fonte.retangular("Temperatura", a_temp),
          Fonte.retangular("Paralelismo/alinhamento", a_paral),
          Fonte.retangular("Deriva do padrão", a_deriva),
          Fonte.retangular("Força de medição", a_forca)]
orc = montar_orcamento(fontes)
dec = decidir(erro_medio, mpe, orc)
mc, amostras = monte_carlo(fontes, erro_medio)

# Indicadores do topo: resultado com U, qualidade do método (TUR) e risco
# do consumidor — o resumo que decide se a declaração é defensável.
c1, c2, c3, c4 = st.columns(4)
c1.metric(f"Erro médio ({unidade})", f"{erro_medio:+.4f}",
          f"s={s:.4f}, n={len(leituras)}")
c2.metric(f"U expandida ({unidade})", f"{orc.U:.4f}",
          f"k={orc.k:.2f}, uc={orc.uc:.4f}")
c3.metric("TUR = MPE/U", f"{dec.tur:.2f}",
          "≥4 desejável" if dec.tur >= 4 else "<4: atenção")
c4.metric("Risco do consumidor", f"{100 * dec.risco_consumidor:.1f}%")

# Os três vereditos lado a lado: divergência entre regras fica visível
# antes de o relatório ser emitido com a regra escolhida.
st.subheader("Vereditos pelas três regras (ILAC-G8 §4.2)")
st.table([{"Regra": "Aceitação simples (w=0)", "Veredito": dec.aceitacao_simples},
          {"Regra": "Binária com banda de guarda (w=U)",
           "Veredito": dec.binaria_banda_guarda},
          {"Regra": "Não-binária com banda de guarda (w=U)",
           "Veredito": dec.nao_binaria}])
for alerta in dec.alertas:
    st.warning(alerta)

# Tabela completa do orçamento, ordenada por contribuição, com origem de
# cada fonte para rastreabilidade.
st.subheader("Orçamento de incerteza")
st.dataframe([{**t, "gl": "∞" if t["gl"] is None else t["gl"]}
              for t in orc.tabela()], use_container_width=True)

# Gráficos complementares: onde a incerteza se concentra e a distribuição
# simulada do erro frente ao MPE.
col_a, col_b = st.columns(2)
with col_a:
    tab = orc.tabela()[::-1]
    fig, ax = plt.subplots(figsize=(6, 3.6))
    ax.barh([t["fonte"] for t in tab],
            [t["contribuicao_pct"] for t in tab], color="#0e7c7b")
    ax.set_xlabel("Contribuição para uc² (%)")
    st.pyplot(fig)
with col_b:
    fig, ax = plt.subplots(figsize=(6, 3.6))
    ax.hist(amostras, bins=60, color="#0e7c7b", alpha=0.75)
    ax.axvline(mpe, color="black", ls="--", label="MPE")
    ax.axvline(-mpe, color="black", ls="--")
    ax.set_xlabel(f"Erro ({unidade}) — Monte Carlo")
    ax.legend()
    st.pyplot(fig)
st.caption(f"Monte Carlo: desvio-padrão {mc['desvio_padrao']:.5f} vs. uc "
           f"{orc.uc:.5f}; intervalo 95% [{mc['intervalo_95'][0]:.4f}; "
           f"{mc['intervalo_95'][1]:.4f}]. Risco no limite de aceitação "
           f"(MPE−U): {100 * risco_especifico(mpe - orc.U, orc.uc, mpe):.2f}%.")

# Pacote do caso no mesmo formato do exemplo: o relatório gerado aqui é
# idêntico ao produzido pela linha de comando para as mesmas entradas.
caso = {"instrumento": instrumento, "unidade": unidade, "mpe": mpe,
        "orcamento": orc, "decisao": dec, "monte_carlo": mc}
st.download_button("Baixar relatório (Markdown)",
                   relatorio_markdown(caso, regra),
                   file_name="declaracao_conformidade.md")
st.download_button("Baixar relatório (HTML)",
                   relatorio_html(caso, regra),
                   file_name="declaracao_conformidade.html")
