#!/usr/bin/env python3
"""Baixa a base pública Statlog German Credit (UCI).

Objetivo:
    Obter o arquivo bruto da base de crédito que alimenta a análise de
    risco executada por 'src/analise_credito.py'.

Entradas:
    O arquivo público servido pela UCI na URL definida em URL, sem
    autenticação. Nenhum parâmetro de linha de comando.

Saídas:
    'dados/german.data', com 1.000 clientes, 20 variáveis e o alvo
    bom/mau pagador, no formato original sem cabeçalho; os nomes das
    colunas são atribuídos na leitura, em 'src/analise_credito.py'.

Fonte oficial: https://archive.ics.uci.edu/dataset/144/statlog+german+credit+data
Uso com citação da fonte, conforme o README do projeto.
Execução: 'python3 dados/baixar_dados.py'.
"""
import urllib.request
from pathlib import Path

# Endereço do arquivo bruto no repositório da UCI: baixar da fonte oficial
# evita cópias intermediárias sem procedência verificável.
URL = "https://archive.ics.uci.edu/ml/machine-learning-databases/statlog/german/german.data"
# Destino ancorado na pasta deste arquivo: o comando funciona de qualquer
# diretório e o arquivo cai sempre em 'dados/german.data'.
destino = Path(__file__).parent / "german.data"
# Biblioteca padrão apenas, sem dependência externa para a obtenção.
# Executar de novo sobrescreve a cópia local com a versão da fonte.
urllib.request.urlretrieve(URL, destino)
# Tamanho impresso como conferência imediata de download completo.
print(f"Baixado: {destino} ({destino.stat().st_size} bytes)")
