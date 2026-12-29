"""Baixa a base real SECOM (UCI) e salva uma versão tabular compacta.

SECOM: processo real de fabricação de semicondutores. Cada linha é uma
unidade produzida, descrita por 590 sinais de sensores/medições de processo
(anonimizados) e pelo resultado do teste final de qualidade (pass/fail),
com carimbo de tempo. É exatamente o cenário da dor deste projeto: a falha
só é conhecida no teste final, mas os sinais de processo existiam antes.

Fonte: McCann & Johnston (2008), UCI Machine Learning Repository,
https://archive.ics.uci.edu/dataset/179/secom  (CC BY 4.0)

Uso:  'python3 dados/baixar_secom.py'
Saída: 'dados/secom.csv.gz'  (colunas: timestamp, fail, s001..s590)

Objetivo
--------
Obter a base real de sensores e convertê-la, uma única vez, para uma
tabela compacta e ordenada no tempo, pronta para treino e avaliação
cronológicos.

Entradas
--------
Nenhuma: o endereço do arquivo público da UCI está declarado em 'URL'.

Saídas
------
'dados/secom.csv.gz' com carimbo de tempo, rótulo de falha e um sensor
por coluna; resumo da base no terminal.
"""
from __future__ import annotations

import io
import urllib.request
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

URL = "https://archive.ics.uci.edu/static/public/179/secom.zip"
DESTINO = Path(__file__).resolve().parent / "secom.csv.gz"


def baixar() -> pd.DataFrame:
    """Baixa o pacote da UCI e devolve a base tabular ordenada no tempo.

    O pacote é aberto em memória, sem arquivo temporário. Sensores e
    rótulos vêm em arquivos separados e são unidos por posição de linha,
    como a fonte os publica; a ordenação por 'timestamp' é pré-condição
    da divisão cronológica do modelo.
    """
    print(f"Baixando {URL} ...")
    with urllib.request.urlopen(URL, timeout=120) as resp:  # noqa: S310 (URL fixa da UCI)
        blob = resp.read()
    with zipfile.ZipFile(io.BytesIO(blob)) as zf:
        nomes = {Path(n).name: n for n in zf.namelist()}
        dados = zf.read(nomes["secom.data"]).decode("utf-8", "replace")
        rotulos = zf.read(nomes["secom_labels.data"]).decode("utf-8", "replace")

    # 'secom.data': 1.567 linhas x 590 colunas separadas por espaço;
    # NaN é leitura ausente do sensor e é preservado para o preparo do
    # modelo decidir a imputação com estatística só do treino.
    matriz = np.array(
        [[float(v) for v in linha.split()] for linha in dados.strip().splitlines()],
        dtype=float,
    )
    # secom_labels.data: '-1 "19/07/2008 11:55:00"'  (-1 = pass, 1 = fail)
    y, tempos = [], []
    for linha in rotulos.strip().splitlines():
        rotulo, _, resto = linha.partition(" ")
        y.append(1 if rotulo.strip() == "1" else 0)
        tempos.append(resto.strip().strip('"'))

    # Nomes estáveis s001..s590: os sensores são anonimizados na fonte, e
    # o nome posicional é a identidade que os coeficientes vão referenciar.
    df = pd.DataFrame(matriz, columns=[f"s{i:03d}" for i in range(1, matriz.shape[1] + 1)])
    df.insert(0, "fail", y)
    df.insert(0, "timestamp", pd.to_datetime(tempos, format="%d/%m/%Y %H:%M:%S"))
    df = df.sort_values("timestamp").reset_index(drop=True)
    return df


if __name__ == "__main__":
    df = baixar()
    df.to_csv(DESTINO, index=False, compression="gzip")
    print(f"Salvo {DESTINO}: {len(df)} unidades, {df.shape[1] - 2} sensores, "
          f"{int(df['fail'].sum())} falhas no teste final "
          f"({df['fail'].mean():.2%}), de {df['timestamp'].min()} a {df['timestamp'].max()}.")
