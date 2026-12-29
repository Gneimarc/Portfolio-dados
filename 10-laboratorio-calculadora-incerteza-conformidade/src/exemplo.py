"""Roda o exemplo completo: orçamento, decisão, Monte Carlo, gráficos,
relatório (MD/HTML), JSON de resultados e registro em SQLite.

Uso: 'python -m src.exemplo'        (a partir da raiz do projeto)

Objetivo: executar o caso completo do paquímetro de ponta a ponta e gerar
todos os artefatos do projeto — gráficos, relatório, resultados e registro
auditável da decisão.
Entradas: nenhuma externa; o caso declarado vem de 'exemplo_paquimetro' em
'src/incerteza.py' e o esquema do banco de 'sql/01_registro_decisoes.sql'.
Saídas: três gráficos em 'imagens/', 'docs/exemplo_relatorio.md',
'docs/exemplo_relatorio.html', 'docs/resultados.json', uma linha nova em
'dados/decisoes.db' e o resumo impresso no terminal.
"""
from __future__ import annotations

import json
import os
import sqlite3

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from .incerteza import exemplo_paquimetro, risco_especifico
from .relatorio import relatorio_html, relatorio_markdown

# Raiz do projeto derivada deste arquivo: os artefatos caem no lugar certo
# independentemente do diretório de onde o comando é executado.
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def graficos(caso):
    """Gera os três gráficos do caso em 'imagens/' (PNG).

    Entrada: dicionário do caso completo. Os gráficos contam a história na
    ordem da análise: de onde vem a incerteza (contribuições), o que ela faz
    com a decisão (zonas e risco) e a validação por Monte Carlo.
    """
    orc, dec = caso["orcamento"], caso["decisao"]
    os.makedirs(os.path.join(BASE, "imagens"), exist_ok=True)

    # 1) Contribuições do orçamento (Pareto)
    tab = orc.tabela()[::-1]
    fig, ax = plt.subplots(figsize=(9, 4.6))
    ax.barh([t["fonte"] for t in tab],
            [t["contribuicao_pct"] for t in tab], color="#0e7c7b")
    for i, t in enumerate(tab):
        ax.text(t["contribuicao_pct"] + 0.4, i,
                f"{t['contribuicao_pct']:.1f}%", va="center", fontsize=9)
    ax.set_xlabel("Contribuição para uc² (%)")
    ax.set_title("Orçamento de incerteza — paquímetro, ponto de 100 mm")
    fig.tight_layout()
    fig.savefig(os.path.join(BASE, "imagens/01_orcamento_contribuicoes.png"),
                dpi=150)
    plt.close(fig)

    # 2) Zonas de decisão + risco específico ao longo do erro medido
    erros = np.linspace(0, 0.09, 400)
    riscos = [100 * risco_especifico(e, orc.uc, dec.mpe) for e in erros]
    fig, ax = plt.subplots(figsize=(9, 4.8))
    ax.axvspan(0, dec.mpe - dec.U, color="#2e9e5b", alpha=0.15,
               label="Aprovado (com guarda)")
    ax.axvspan(dec.mpe - dec.U, dec.mpe, color="#e8a33d", alpha=0.25,
               label="Aprovado condicional")
    ax.axvspan(dec.mpe, dec.mpe + dec.U, color="#d96c33", alpha=0.25,
               label="Reprovado condicional")
    ax.axvspan(dec.mpe + dec.U, 0.09, color="#c0392b", alpha=0.15,
               label="Reprovado")
    ax.plot(erros, riscos, color="#123a5f", lw=2,
            label="Risco do consumidor (%)")
    ax.axvline(abs(dec.erro), color="black", ls="--",
               label=f"Erro medido = {dec.erro:.3f} mm")
    ax.axhline(50, color="gray", ls=":", lw=1)
    ax.set_xlabel("Erro medido (mm)"); ax.set_ylabel("Risco específico (%)")
    ax.set_title("Regra de decisão ILAC-G8 e risco do consumidor "
                 f"(MPE=±{dec.mpe:.2f} mm, U={dec.U:.4f} mm, TUR={dec.tur:.2f})")
    ax.legend(fontsize=8, loc="upper left"); ax.set_xlim(0, 0.09)
    fig.tight_layout()
    fig.savefig(os.path.join(BASE, "imagens/02_decisao_e_risco.png"), dpi=150)
    plt.close(fig)

    # 3) Monte Carlo x intervalo analítico
    amostras = caso["amostras_mc"]
    fig, ax = plt.subplots(figsize=(9, 4.6))
    ax.hist(amostras, bins=80, color="#0e7c7b", alpha=0.75,
            label="Monte Carlo (JCGM 101)")
    for x, rotulo, cor in [(dec.erro - dec.U, "erro − U", "#c0392b"),
                           (dec.erro + dec.U, "erro + U", "#c0392b"),
                           (dec.mpe, "MPE", "black")]:
        ax.axvline(x, color=cor, ls="--", label=rotulo)
    ax.set_xlabel("Erro (mm)"); ax.set_ylabel("Frequência")
    ax.set_title("Validação Monte Carlo do orçamento (200 mil simulações)")
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(os.path.join(BASE, "imagens/03_monte_carlo.png"), dpi=150)
    plt.close(fig)


def registrar_sqlite(caso):
    """Registro auditável da decisão (schema em 'sql/01_registro_decisoes.sql').

    Grava entradas e veredito em 'dados/decisoes.db' para a decisão poder
    ser reproduzida em auditoria. Só a parte de criação de tabela do arquivo
    SQL é executada; as consultas de acompanhamento ficam para uso manual.
    Saída: caminho do banco atualizado.
    """
    dec, orc = caso["decisao"], caso["orcamento"]
    caminho = os.path.join(BASE, "dados", "decisoes.db")
    with open(os.path.join(BASE, "sql/01_registro_decisoes.sql"),
              encoding="utf-8") as fh:
        schema = fh.read().split("-- consultas")[0]
    # Inserção parametrizada: valores nunca são interpolados no SQL.
    con = sqlite3.connect(caminho)
    con.executescript(schema)
    con.execute(
        "INSERT INTO decisoes (instrumento, erro, unidade, uc, U, k, mpe,"
        " tur, regra, veredito, risco_consumidor) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        (caso["instrumento"], dec.erro, caso["unidade"], orc.uc, orc.U,
         orc.k, dec.mpe, dec.tur, "nao_binaria_w_U", dec.nao_binaria,
         dec.risco_consumidor))
    con.commit(); con.close()
    return caminho


def main():
    """Roda o exemplo completo e grava gráficos, relatórios e resultados.

    Sem argumentos. O JSON consolida os números citados fora do código; o
    resumo impresso omite a tabela do orçamento para caber no terminal.
    """
    caso = exemplo_paquimetro()
    orc, dec, mc = caso["orcamento"], caso["decisao"], caso["monte_carlo"]
    graficos(caso)
    os.makedirs(os.path.join(BASE, "docs"), exist_ok=True)
    with open(os.path.join(BASE, "docs/exemplo_relatorio.md"), "w",
              encoding="utf-8") as fh:
        fh.write(relatorio_markdown(caso))
    with open(os.path.join(BASE, "docs/exemplo_relatorio.html"), "w",
              encoding="utf-8") as fh:
        fh.write(relatorio_html(caso))
    # Números consolidados com arredondamento de apresentação; o cálculo
    # interno mantém precisão total e o relatório usa os valores completos.
    resultados = {
        "instrumento": caso["instrumento"], "leituras_mm": caso["leituras"],
        "erro_medio_mm": round(caso["erro_medio"], 5),
        "s_mm": round(caso["s"], 5), "uc_mm": round(orc.uc, 5),
        "gl_efetivos": round(orc.gl_efetivos, 1), "k": round(orc.k, 3),
        "U_mm": round(orc.U, 5), "mpe_mm": dec.mpe,
        "tur": round(dec.tur, 2),
        "limite_aceitacao_com_guarda_mm": round(dec.limite_aceitacao, 5),
        "aceitacao_simples": dec.aceitacao_simples,
        "binaria_banda_guarda": dec.binaria_banda_guarda,
        "nao_binaria": dec.nao_binaria,
        "risco_consumidor_pct": round(100 * dec.risco_consumidor, 2),
        "monte_carlo": {k: (round(v, 5) if isinstance(v, float) else v)
                        for k, v in mc.items() if k != "intervalo_95"},
        "monte_carlo_intervalo_95_mm": [round(x, 5)
                                        for x in mc["intervalo_95"]],
        "orcamento": orc.tabela(), "alertas": dec.alertas,
    }
    with open(os.path.join(BASE, "docs/resultados.json"), "w",
              encoding="utf-8") as fh:
        json.dump(resultados, fh, ensure_ascii=False, indent=2)
    registrar_sqlite(caso)
    print(json.dumps({k: v for k, v in resultados.items()
                      if k != "orcamento"}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
