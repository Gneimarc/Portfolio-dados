"""Baixa a base pública real de fraude em cartão (ULB/Worldline).

Fonte original: Machine Learning Group da Université Libre de Bruxelles
(ULB), em colaboração com a Worldline — transações de cartão de crédito de
portadores europeus em setembro de 2013, 2 dias, 284.807 transações e 492
fraudes (0,172%). Página canônica (exige conta Kaggle):
https://www.kaggle.com/datasets/mlg-ulb/creditcardfraud

Para o download ser reproduzível sem conta, tentamos dois espelhos públicos
da mesma base, nesta ordem:
  1. Hugging Face (creditcard.csv, 150.828.752 bytes — mesmo arquivo do Kaggle)
  2. OpenML, dataset 1597 "creditcard" (creditcard.arff)
     https://www.openml.org/d/1597

Uso:
    'python dados/baixar_dados.py'

O arquivo bruto (~144 MB) fica em 'dados/brutos/' e está no '.gitignore':
não deve ser versionado. O pipeline ('src/analise.py') lê CSV ou ARFF.

Objetivo
--------
Obter a base pública real de forma reproduzível e sem conta, com
verificação de integridade mínima antes de o pipeline consumir o arquivo.

Entradas
--------
Nenhuma: as URLs dos espelhos públicos estão declaradas em 'ESPELHOS'.

Saídas
------
'dados/brutos/creditcard.csv' ou 'dados/brutos/creditcard.arff' e o
caminho do arquivo obtido; erro claro se nenhum espelho responder.
"""

from __future__ import annotations

import pathlib
import sys
import urllib.request

# Espelhos da mesma base, em ordem de preferência: primeiro o CSV idêntico
# ao do Kaggle; o ARFF do OpenML é a alternativa se o primeiro falhar.
ESPELHOS = [
    (
        "https://huggingface.co/datasets/David-Egea/Creditcard-fraud-detection"
        "/resolve/main/creditcard.csv",
        "creditcard.csv",
    ),
    (
        "https://www.openml.org/data/v1/download/1673544/creditcard.arff",
        "creditcard.arff",
    ),
]
BRUTOS = pathlib.Path(__file__).parent / "brutos"
TAMANHO_ESPERADO_MIN = 100_000_000  # abaixo disso, download truncado


def baixar() -> pathlib.Path:
    """Baixa a base do primeiro espelho que responder íntegro.

    Se um arquivo válido já existe em 'dados/brutos/', devolve o caminho
    sem baixar de novo (execução idempotente). O download vai para arquivo
    parcial e só é renomeado após passar na checagem de tamanho, para uma
    interrupção no meio não deixar um arquivo truncado com nome final.
    """
    BRUTOS.mkdir(parents=True, exist_ok=True)
    # Reaproveita download anterior válido, de qualquer um dos espelhos.
    for _, nome in ESPELHOS:
        existente = BRUTOS / nome
        if existente.exists() and existente.stat().st_size >= TAMANHO_ESPERADO_MIN:
            print(f"Já existe: {existente} ({existente.stat().st_size / 1e6:.1f} MB)")
            return existente
    ultimo_erro: Exception | None = None
    for url, nome in ESPELHOS:
        destino = BRUTOS / nome
        parcial = destino.with_suffix(destino.suffix + ".parcial")
        try:
            print(f"Baixando {url} ...")
            urllib.request.urlretrieve(url, parcial)
            tamanho = parcial.stat().st_size
            # Tamanho mínimo como checagem de integridade: página de erro ou
            # download interrompido são ordens de grandeza menores que a base.
            if tamanho < TAMANHO_ESPERADO_MIN:
                raise RuntimeError(f"download truncado ({tamanho / 1e6:.1f} MB)")
            parcial.rename(destino)
            print(f"OK: {destino} ({tamanho / 1e6:.1f} MB)")
            return destino
        except Exception as erro:  # tenta o próximo espelho
            print(f"  falhou ({erro}); tentando próximo espelho...")
            parcial.unlink(missing_ok=True)
            ultimo_erro = erro
    raise RuntimeError(
        f"Não foi possível baixar a base ({ultimo_erro}). Baixe manualmente do "
        "Kaggle e salve como dados/brutos/creditcard.csv."
    )


# Execução direta: baixa e reporta; importado como módulo, nada roda.
if __name__ == "__main__":
    try:
        baixar()
    except Exception as erro:  # mensagem clara, sem traceback para o usuário
        print(f"Falha no download: {erro}", file=sys.stderr)
        sys.exit(1)
