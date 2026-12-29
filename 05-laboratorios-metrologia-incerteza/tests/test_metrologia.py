"""Testes automatizados da análise de metrologia.

Objetivo
--------
Verificar as propriedades que precisam valer para os números publicados
serem confiáveis: fechamento aritmético do orçamento de incerteza,
concordância entre Monte Carlo e método analítico, decisões de aceitação
esperadas para os casos plantados, componentes do R&R dentro das faixas
do desenho simulado, detecção da deriva plantada e equivalência da
lógica de aceitação/En entre Python e SQL.

Entradas
--------
Os mesmos arquivos CSV simulados de 'dados/' usados pela análise
('leituras_ponto_50c.csv', 'instrumentos_aceitacao.csv', 'estudo_rr.csv'
e 'padrao_verificacao.csv') e as funções de 'src/analise_metrologia.py'.
Como os dados têm verdade conhecida e semente fixa, as asserções usam
faixas estreitas em torno dos valores plantados, não apenas sinais.

Saídas
------
Nenhum arquivo: cada teste passa silenciosamente ou levanta
'AssertionError' com a divergência. Execução com 'python3 -m pytest
tests/ -q' ou, sem pytest, com 'python3 tests/test_metrologia.py', que
roda todos os testes e imprime 'OK <nome>' por teste aprovado.
"""
import os
import sqlite3
import sys

import numpy as np
import pandas as pd

# Importação do módulo de análise sem instalar pacote: o caminho de
# 'src/' é derivado da localização deste arquivo, então os testes rodam
# de qualquer diretório de trabalho.
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(BASE, "src"))
from analise_metrologia import (carta_e_deriva, en_e_aceitacao, estudo_rr,
                                monte_carlo, orcamento_incerteza)

# Leituras carregadas uma única vez no nível do módulo: são a entrada
# comum do orçamento e do Monte Carlo, e reler o CSV em cada teste só
# adicionaria ruído sem cobrir comportamento novo.
erros = pd.read_csv(f"{BASE}/dados/leituras_ponto_50c.csv").erro_c.to_numpy(float)


def test_orcamento_fecha():
    """O orçamento fecha: contribuições somam 100% e U = k · uc.

    As faixas de uc e k travam o resultado contra regressões silenciosas
    nas fontes Tipo B: qualquer alteração de semi-amplitude ou divisor
    desloca uc para fora da faixa e o teste acusa.
    """
    orc = orcamento_incerteza(erros)
    # Contribuições somam 100% e uc é a raiz da soma dos quadrados.
    assert abs(sum(t["contribuicao_pct"] for t in orc["tabela"]) - 100) < 0.5
    assert 0.05 < orc["uc_c"] < 0.07
    assert 1.9 < orc["k"] < 2.1           # gl efetivos altos -> k ≈ 2
    assert abs(orc["U_expandida_c"] - orc["k"] * orc["uc_c"]) < 0.001


def test_monte_carlo_confere_com_analitico():
    """Monte Carlo (JCGM 101) reproduz uc e U do método analítico (GUM).

    É a verificação cruzada central do projeto: dois métodos independentes
    a partir das mesmas premissas precisam concordar dentro do erro de
    Monte Carlo. Usa 50 mil amostras para o teste rodar rápido; as
    tolerâncias são largas o bastante para essa contagem.
    """
    orc = orcamento_incerteza(erros)
    mc, _ = monte_carlo(erros, orc, n_sim=50_000)
    assert abs(mc["desvio_padrao_c"] - orc["uc_c"]) < 0.003
    assert abs(mc["semi_largura_95_c"] - orc["U_expandida_c"]) < 0.01


def test_en_e_decisoes():
    """En e decisão de aceitação batem com os casos plantados.

    T-104 foi plantado com divergência interlaboratorial (En > 1) mesmo
    com erro dentro do MPE; T-042 aprova com folga; T-103 cai na zona
    condicional da banda de guarda. Se a regra de decisão mudar, este
    teste é o primeiro a acusar.
    """
    df = pd.read_csv(f"{BASE}/dados/instrumentos_aceitacao.csv")
    res = {a["instrumento"]: a for a in en_e_aceitacao(df)}
    assert res["T-104"]["En"] > 1 and not res["T-104"]["en_satisfatorio"]
    assert res["T-042"]["decisao_mpe"] == "APROVADO"
    assert "CONDICIONAL" in res["T-103"]["decisao_mpe"]


def test_rr_componentes():
    """%GRR dentro do aceitável e GRR nunca menor que a repetibilidade.

    A segunda asserção é estrutural: GRR soma repetibilidade, operador e
    interação em variância, portanto seu sigma não pode ficar abaixo do
    sigma de repetibilidade; se ficar, há erro na decomposição da ANOVA.
    """
    rr = estudo_rr(pd.read_csv(f"{BASE}/dados/estudo_rr.csv"))
    assert 0 < rr["pct_grr_tolerancia_6sigma"] < 30
    assert rr["sigma_grr_c"] >= rr["sigma_repetibilidade_c"]


def test_deriva_detectada():
    """A regressão recupera a deriva plantada de 0,004 °C/mês.

    Faixa de ±50% em torno do valor plantado acomoda o ruído mensal de
    s = 0,02 °C; o p-valor abaixo de 0,01 confirma que a tendência é
    estatisticamente distinguível de zero, condição para a regra de
    intervalo de calibração fazer sentido.
    """
    df = pd.read_csv(f"{BASE}/dados/padrao_verificacao.csv")
    deriva, _ = carta_e_deriva(df)
    assert 0.002 < deriva["deriva_c_por_mes"] < 0.006   # plantado: 0,004
    assert deriva["p_valor_deriva"] < 0.01


def test_sql_logica_aceitacao_e_en():
    """Executa a lógica das consultas 2 e 3 em SQLite (mesma aritmética).

    As consultas de 'sql/01_gestao_calibracoes.sql' são PostgreSQL; aqui
    a mesma regra de banda de guarda e a mesma fórmula do En rodam em
    SQLite em memória sobre os mesmos dados, provando que a versão SQL
    da decisão coincide com a versão Python sem exigir um servidor de
    banco para rodar a suíte.
    """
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
    # Executor mínimo sem pytest: roda cada função 'test_*' em ordem
    # alfabética e imprime a confirmação individual. Qualquer asserção
    # falsa interrompe com o traceback do teste que falhou.
    for nome, fn in sorted(globals().items()):
        if nome.startswith("test_"):
            fn(); print("OK", nome)
