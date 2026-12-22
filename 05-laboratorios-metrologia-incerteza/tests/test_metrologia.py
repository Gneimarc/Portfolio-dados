"""Testes do Projeto 5 — rode: python3 -m pytest tests/ -q
(ou python3 tests/test_metrologia.py, sem pytest)."""
import os
import sqlite3
import sys

import numpy as np
import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(BASE, "src"))
from analise_metrologia import (carta_e_deriva, en_e_aceitacao, estudo_rr,
                                monte_carlo, orcamento_incerteza)

erros = pd.read_csv(f"{BASE}/dados/leituras_ponto_50c.csv").erro_c.to_numpy(float)


def test_orcamento_fecha():
    orc = orcamento_incerteza(erros)
    # Contribuições somam 100% e uc é a raiz da soma dos quadrados.
    assert abs(sum(t["contribuicao_pct"] for t in orc["tabela"]) - 100) < 0.5
    assert 0.05 < orc["uc_c"] < 0.07
    assert 1.9 < orc["k"] < 2.1           # gl efetivos altos -> k ≈ 2
    assert abs(orc["U_expandida_c"] - orc["k"] * orc["uc_c"]) < 0.001


def test_monte_carlo_confere_com_analitico():
    orc = orcamento_incerteza(erros)
    mc, _ = monte_carlo(erros, orc, n_sim=50_000)
    assert abs(mc["desvio_padrao_c"] - orc["uc_c"]) < 0.003
    assert abs(mc["semi_largura_95_c"] - orc["U_expandida_c"]) < 0.01


def test_en_e_decisoes():
    df = pd.read_csv(f"{BASE}/dados/instrumentos_aceitacao.csv")
    res = {a["instrumento"]: a for a in en_e_aceitacao(df)}
    assert res["T-104"]["En"] > 1 and not res["T-104"]["en_satisfatorio"]
    assert res["T-042"]["decisao_mpe"] == "APROVADO"
    assert "CONDICIONAL" in res["T-103"]["decisao_mpe"]


def test_rr_componentes():
    rr = estudo_rr(pd.read_csv(f"{BASE}/dados/estudo_rr.csv"))
    assert 0 < rr["pct_grr_tolerancia_6sigma"] < 30
    assert rr["sigma_grr_c"] >= rr["sigma_repetibilidade_c"]


def test_deriva_detectada():
    df = pd.read_csv(f"{BASE}/dados/padrao_verificacao.csv")
    deriva, _ = carta_e_deriva(df)
    assert 0.002 < deriva["deriva_c_por_mes"] < 0.006   # plantado: 0,004
    assert deriva["p_valor_deriva"] < 0.01


def test_sql_logica_aceitacao_e_en():
    """Executa a lógica das consultas 2 e 3 em SQLite (mesma aritmética)."""
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE c (id TEXT, erro REAL, U REAL, mpe REAL,"
                " erro_ref REAL, U_ref REAL)")
    df = pd.read_csv(f"{BASE}/dados/instrumentos_aceitacao.csv")
    con.executemany("INSERT INTO c VALUES (?,?,?,?,?,?)",
                    [(r.instrumento, r.erro_lab_c, r.U_lab_c, r.mpe_c,
                      r.erro_ref_c, r.U_ref_c) for r in df.itertuples()])
    linhas = con.execute("""
        SELECT id,
          CASE WHEN ABS(erro)+U <= mpe THEN 'APROVADO'
               WHEN ABS(erro)-U >  mpe THEN 'REPROVADO'
               ELSE 'CONDICIONAL' END,
          ABS(erro-erro_ref)/SQRT(U*U+U_ref*U_ref)
        FROM c ORDER BY id""").fetchall()
    decisoes = {i: d for i, d, _ in linhas}
    assert decisoes["T-042"] == "APROVADO"
    assert decisoes["T-103"] == "CONDICIONAL"
    assert max(en for _, _, en in linhas) > 1   # T-104


if __name__ == "__main__":
    for nome, fn in sorted(globals().items()):
        if nome.startswith("test_"):
            fn(); print("OK", nome)
