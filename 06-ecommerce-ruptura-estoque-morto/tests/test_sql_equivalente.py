"""Teste de equivalência entre as regras em SQL e em Python.

Objetivo
--------
Provar que 'sql/01_regras_estoque.sql' classifica a ação de cada SKU
exatamente como o motor de 'src/ferramenta.py' sobre a mesma entrada.
Sem essa prova, a versão SQL — feita para rodar direto no banco do
ERP/BI — poderia divergir da versão Python a cada ajuste de regra, e a
loja receberia decisões diferentes conforme o caminho de execução.

Entradas
--------
'dados/entrada_skus.csv' (a fotografia completa da loja-modelo, não um
recorte) e o arquivo 'sql/01_regras_estoque.sql', executado em SQLite
em memória sobre a tabela 'entrada_skus' criada a partir do CSV.

Saídas
------
Nenhum arquivo: o teste passa se as ações coincidirem SKU a SKU, ou
falha informando em quantos SKUs SQL e Python divergem. Execução com
'python -m pytest tests/ -q'.
"""
import sqlite3
import sys
from pathlib import Path

import pandas as pd

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "src"))
from ferramenta import analisar  # noqa: E402


def test_sql_bate_com_python():
    """A ação por SKU do SQL é idêntica à do Python, na entrada completa.

    A comparação é sobre a classificação (a decisão), não sobre todos os
    campos: risco de ruptura e impacto de REPOR_JA dependem da função de
    perda da Normal e ficam no Python por desenho declarado no SQL.
    """
    entrada = pd.read_csv(RAIZ / "dados" / "entrada_skus.csv")
    # SQLite em memória: o dialeto do arquivo SQL é SQLite justamente
    # para a equivalência ser testável sem servidor de banco.
    con = sqlite3.connect(":memory:")
    entrada.to_sql("entrada_skus", con, index=False)
    sql = (RAIZ / "sql" / "01_regras_estoque.sql").read_text(encoding="utf-8")
    via_sql = pd.read_sql(sql, con).set_index("sku")["acao"]
    via_python = analisar(entrada).set_index("sku")["acao"]
    # Alinhamento pelo índice (SKU) antes de comparar: a ordem das linhas
    # difere entre SQL (capital imobilizado) e Python (score), e ordem
    # não é divergência de regra.
    divergencias = via_sql[via_sql != via_python.reindex(via_sql.index)]
    assert divergencias.empty, f"SQL x Python divergem em {len(divergencias)} SKUs"
