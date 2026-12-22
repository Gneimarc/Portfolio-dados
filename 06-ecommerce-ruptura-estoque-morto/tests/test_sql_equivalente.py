"""O SQL classifica as ações igual ao Python? (mesma entrada, mesma saída)"""
import sqlite3
import sys
from pathlib import Path

import pandas as pd

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "src"))
from ferramenta import analisar  # noqa: E402


def test_sql_bate_com_python():
    entrada = pd.read_csv(RAIZ / "dados" / "entrada_skus.csv")
    con = sqlite3.connect(":memory:")
    entrada.to_sql("entrada_skus", con, index=False)
    sql = (RAIZ / "sql" / "01_regras_estoque.sql").read_text(encoding="utf-8")
    via_sql = pd.read_sql(sql, con).set_index("sku")["acao"]
    via_python = analisar(entrada).set_index("sku")["acao"]
    divergencias = via_sql[via_sql != via_python.reindex(via_sql.index)]
    assert divergencias.empty, f"SQL x Python divergem em {len(divergencias)} SKUs"
