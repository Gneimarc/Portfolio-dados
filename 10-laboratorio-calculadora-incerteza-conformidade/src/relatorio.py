"""Relatório pronto para anexar ao certificado (Markdown e HTML).

Atende ao espírito da ISO/IEC 17025:2017 §7.8.6.2: identifica a que
resultado a declaração se aplica, contra qual especificação e qual regra
de decisão foi aplicada — com entradas rastreáveis (origem de cada fonte).

Objetivo: transformar o caso calculado em documento de declaração de
conformidade, em Markdown e em HTML autônomo, pronto para anexar ao
certificado de calibração.
Entradas: dicionário do caso (instrumento, unidade, orçamento, decisão e
Monte Carlo, como montado em 'src/incerteza.py' ou 'app_streamlit.py'),
regra de decisão escolhida e responsável pela declaração.
Saídas: textos completos do relatório; este módulo não grava arquivos —
quem chama decide onde salvar ou oferecer para download.
"""
from __future__ import annotations

import html
from datetime import date


def _fmt(x, casas=4):
    """Formata número com vírgula decimal, padrão dos documentos em pt-BR."""
    return f"{x:.{casas}f}".replace(".", ",")


def relatorio_markdown(caso, regra_escolhida="nao_binaria",
                       responsavel="Glaube Neimar Carneiro"):
    """Monta a declaração de conformidade em Markdown.

    Estrutura fixa: identificação do resultado e da especificação, regra
    aplicada e veredito, risco específico, tabela do orçamento com a origem
    de cada fonte, validação Monte Carlo, comparação das três regras e
    hipóteses. A comparação é mantida mesmo com uma regra escolhida porque
    mostra ao cliente o efeito da escolha sobre o veredito.
    """
    orc, dec, mc = caso["orcamento"], caso["decisao"], caso["monte_carlo"]
    u = caso["unidade"]
    vereditos = {
        "simples": ("Aceitação simples (ILAC-G8 §4.2.1, w=0)",
                    dec.aceitacao_simples),
        "binaria": ("Binária com banda de guarda w=U (ILAC-G8 §4.2.2)",
                    dec.binaria_banda_guarda),
        "nao_binaria": ("Não-binária com banda de guarda w=U "
                        "(ILAC-G8 §4.2.3)", dec.nao_binaria),
    }
    regra_nome, veredito = vereditos[regra_escolhida]
    # Cabeçalho da declaração: resultado, especificação, regra e veredito
    # logo no topo, como pede a ISO/IEC 17025 §7.8.6 para o relato.
    linhas = [
        "# Declaração de conformidade — incerteza e regra de decisão",
        "",
        f"- **Instrumento/ponto:** {caso['instrumento']}",
        f"- **Data:** {date.today().isoformat()} · **Responsável:** {responsavel}",
        f"- **Erro medido:** {_fmt(dec.erro)} {u} ± {_fmt(dec.U)} {u} "
        f"(k={_fmt(orc.k, 2)}, ~95% de abrangência; uc={_fmt(orc.uc)} {u}, "
        f"gl efetivos={orc.gl_efetivos:.0f})",
        f"- **Especificação (MPE):** ±{_fmt(dec.mpe, 3)} {u} · "
        f"**TUR = MPE/U = {_fmt(dec.tur, 2)}**",
        f"- **Regra de decisão aplicada:** {regra_nome}",
        f"- **Veredito:** **{veredito}** "
        f"(limite de aceitação com guarda: ±{_fmt(dec.limite_aceitacao)} {u})",
        f"- **Risco específico do consumidor** (P[erro verdadeiro fora do "
        f"MPE], modelo normal): **{100 * dec.risco_consumidor:.1f}%**"
        .replace(".", ","),
        "",
        "## Orçamento de incerteza (GUM, JCGM 100)",
        "",
        "| Fonte | Tipo | Distribuição | u | c | gl | Contribuição | Origem |",
        "|---|---|---|---|---|---|---|---|",
    ]
    # Tabela do orçamento na ordem de contribuição (maior primeiro), com a
    # origem de cada fonte para rastreabilidade em auditoria.
    for t in orc.tabela():
        gl = "∞" if t["gl"] is None else f"{t['gl']:.0f}"
        linhas.append(
            f"| {t['fonte']} | {t['tipo']} | {t['distribuicao']} | "
            f"{_fmt(t['u'], 5)} | {t['c']:.0f} | {gl} | "
            f"{_fmt(t['contribuicao_pct'], 1)}% | {t['origem']} |")
    linhas += [
        "",
        f"Validação Monte Carlo (JCGM 101, {mc['n_simulacoes']} simulações, "
        f"semente {mc['semente']}): desvio-padrão {_fmt(mc['desvio_padrao'], 5)} "
        f"{u} vs. uc analítico {_fmt(orc.uc, 5)} {u}; intervalo de 95% "
        f"[{_fmt(mc['intervalo_95'][0])}; {_fmt(mc['intervalo_95'][1])}] {u}.",
        "",
        "## Comparação das regras (ILAC-G8:09/2019 §4.2)",
        "",
        f"- Aceitação simples (w=0): **{dec.aceitacao_simples}** — risco "
        "compartilhado, até 50% no limite.",
        f"- Binária com banda de guarda (w=U): **{dec.binaria_banda_guarda}** "
        "— risco do consumidor ≤ ~2,5% no limite de aceitação.",
        f"- Não-binária (w=U): **{dec.nao_binaria}** — zona condicional "
        "explícita entre MPE−U e MPE+U.",
        "",
        "Hipóteses: modelo aditivo, fontes não correlacionadas, risco "
        "específico sob normalidade do erro verdadeiro. A regra deve ser "
        "acordada com o cliente antes da medição (ISO/IEC 17025 §7.1.3).",
    ]
    # Alertas só entram quando existem, para não poluir declarações limpas.
    if dec.alertas:
        linhas += ["", "## Alertas", ""] + [f"- {a}" for a in dec.alertas]
    return "\n".join(linhas) + "\n"


def relatorio_html(caso, **kw):
    """HTML autônomo simples (sem dependências) a partir do Markdown.

    Converte linha a linha (títulos, tabela, itens e parágrafos) com escape
    de HTML em todo o conteúdo, para nomes de instrumento ou fontes com
    caracteres especiais não quebrarem nem injetarem marcação no documento.
    Aceita os mesmos argumentos de 'relatorio_markdown'.
    """
    md = relatorio_markdown(caso, **kw)
    corpo = []
    # Conversão deliberadamente mínima: o relatório é documento de registro,
    # não página interativa; CSS embutido dispensa arquivos externos.
    for linha in md.splitlines():
        esc = html.escape(linha)
        if linha.startswith("# "):
            corpo.append(f"<h1>{html.escape(linha[2:])}</h1>")
        elif linha.startswith("## "):
            corpo.append(f"<h2>{html.escape(linha[3:])}</h2>")
        elif linha.startswith("|"):
            celulas = [c.strip() for c in linha.strip("|").split("|")]
            if all(set(c) <= set("-: ") for c in celulas):
                continue
            corpo.append("<tr>" + "".join(
                f"<td>{html.escape(c)}</td>" for c in celulas) + "</tr>")
        elif linha.startswith("- "):
            corpo.append(f"<p>• {esc[2:]}</p>")
        elif linha.strip():
            corpo.append(f"<p>{esc}</p>")
    return ("<!DOCTYPE html><html lang='pt-BR'><meta charset='utf-8'>"
            "<title>Declaração de conformidade</title>"
            "<style>body{font-family:sans-serif;max-width:900px;margin:2em "
            "auto;line-height:1.5}table{border-collapse:collapse}"
            "td{border:1px solid #ccc;padding:4px 8px}</style>"
            + "\n".join(corpo) + "</html>\n")
