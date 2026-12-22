#!/usr/bin/env python3
"""Baixa a base pública Statlog German Credit (UCI) para dados/german.data.

Fonte oficial: https://archive.ics.uci.edu/dataset/144/statlog+german+credit+data
1.000 clientes, 20 variáveis, alvo bom/mau pagador. Uso livre para estudo
com citação da fonte (ver README).
"""
import urllib.request
from pathlib import Path

URL = "https://archive.ics.uci.edu/ml/machine-learning-databases/statlog/german/german.data"
destino = Path(__file__).parent / "german.data"
urllib.request.urlretrieve(URL, destino)
print(f"Baixado: {destino} ({destino.stat().st_size} bytes)")
