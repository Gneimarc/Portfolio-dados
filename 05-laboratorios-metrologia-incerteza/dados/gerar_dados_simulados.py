"""Geração dos dados simulados do projeto de laboratórios/metrologia.

Objetivo
--------
Produzir, de forma reproduzível, os conjuntos de dados de entrada da
análise de incerteza de medição. Não há base pública adequada de
calibrações com orçamento de incerteza completo, portanto os dados são
simulados com verdade conhecida e semente fixa: cada efeito plantado
(erro sistemático, dispersão, deriva, componentes de variância) tem valor
declarado, o que permite conferir se o método de análise recupera os
parâmetros corretos. Nenhum número gerado aqui é medição real.

Cenário
-------
Laboratório de calibração de temperatura. Instrumento principal:
termômetro digital T-042, resolução 0,01 °C, erro máximo admissível (MPE)
de ±0,50 °C, calibrado no ponto de 50 °C contra termômetro de referência
(PRT) em banho termostático.

Entradas
--------
Nenhuma entrada externa: os parâmetros do cenário estão declarados no
corpo de 'main' e a semente é fixa (SEMENTE = 42), de modo que execuções
repetidas geram arquivos idênticos, byte a byte.

Saídas (arquivos CSV gravados nesta mesma pasta)
-----------------------------------------------
'leituras_ponto_50c.csv'      10 repetições do T-042 (avaliação Tipo A)
'estudo_rr.csv'               R&R cruzado: 3 operadores x 5 termômetros x 3 réplicas
'padrao_verificacao.csv'      padrão de verificação mensal, 24 meses, com deriva
'instrumentos_aceitacao.csv'  6 instrumentos: erro, U, En e decisão de aceitação

Uso: 'python3 dados/gerar_dados_simulados.py'
"""
import csv
import os

import numpy as np

# Semente fixa: garante reprodutibilidade total dos dados simulados.
# Trocar a semente muda todos os valores gerados e invalida os números
# publicados na documentação do projeto.
SEMENTE = 42
# Pasta do próprio script, para gravar os CSVs ao lado dele
# independentemente do diretório de onde o comando é executado.
PASTA = os.path.dirname(os.path.abspath(__file__))


def salvar(nome, cabecalho, linhas):
    """Grava um arquivo CSV na pasta do script e reporta a contagem.

    Parâmetros
    ----------
    nome : str
        Nome do arquivo de saída, sem caminho (ex.: 'estudo_rr.csv').
    cabecalho : list[str]
        Nomes das colunas, na ordem em que aparecem no arquivo.
    linhas : list[list]
        Registros já formatados; a formatação numérica é responsabilidade
        de quem chama, para que cada conjunto declare sua própria precisão.

    Retorno
    -------
    None. Imprime '<nome>: <n> linhas' como confirmação de escrita.
    """
    caminho = os.path.join(PASTA, nome)
    # newline='' é o modo recomendado pelo módulo csv: evita linhas em
    # branco extras em plataformas que traduzem quebras de linha.
    with open(caminho, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(cabecalho)
        w.writerows(linhas)
    print(f"{nome}: {len(linhas)} linhas")


def main():
    """Gera os quatro conjuntos de dados simulados, na ordem de uso.

    A ordem das chamadas ao gerador aleatório é parte do contrato de
    reprodutibilidade: reordenar os blocos muda os valores sorteados de
    todos os conjuntos seguintes, mesmo com a mesma semente.
    """
    rng = np.random.default_rng(SEMENTE)

    # --- 1) Leituras do T-042 a 50 °C -------------------------------------
    # Verdade plantada: erro sistemático de +0,18 °C, dispersão s ≈ 0,04 °C.
    # Referência (PRT) indica 50,000 °C no banho durante o ensaio.
    # Dez repetições é o tamanho usual de uma avaliação Tipo A: suficiente
    # para estimar média e desvio-padrão com 9 graus de liberdade, sem
    # inflar artificialmente a precisão do orçamento de incerteza.
    leituras = rng.normal(50.18, 0.04, size=10)
    # Resolução do instrumento: 0,01 °C -> arredonda como no mostrador.
    # Sem esse arredondamento, a simulação entregaria leituras com mais
    # dígitos do que o instrumento real exibe, e a fonte de incerteza por
    # resolução do orçamento perderia o sentido.
    leituras = np.round(leituras, 2)
    salvar(
        "leituras_ponto_50c.csv",
        ["repeticao", "referencia_c", "indicacao_c", "erro_c"],
        [[i + 1, "50.000", f"{v:.2f}", f"{v - 50.0:.2f}"]
         for i, v in enumerate(leituras)],
    )

    # --- 2) Estudo R&R cruzado --------------------------------------------
    # 3 operadores, 5 termômetros (peças), 3 réplicas, erro a 50 °C.
    # Verdades plantadas (desvios-padrão): peça 0,15; operador 0,02;
    # interação 0,01; repetibilidade 0,03 °C.
    # O desenho cruzado (todo operador mede toda peça) é o que permite
    # separar, por ANOVA, o efeito de operador do efeito de peça e da
    # interação entre ambos; num desenho aninhado isso não seria possível.
    # A variação entre peças (0,15) é propositalmente maior que a do
    # sistema de medição, como num parque de instrumentos real.
    efeito_peca = rng.normal(0, 0.15, size=5)
    efeito_operador = rng.normal(0, 0.02, size=3)
    linhas = []
    for op in range(3):
        for peca in range(5):
            for rep in range(3):
                # Modelo aditivo de efeitos aleatórios: média geral de
                # 0,10 °C + efeito da peça + efeito do operador +
                # interação (0,01) + repetibilidade (0,03). É exatamente
                # o modelo que a ANOVA do R&R pressupõe ao estimar os
                # componentes de variância.
                erro = (0.10 + efeito_peca[peca] + efeito_operador[op]
                        + rng.normal(0, 0.01) + rng.normal(0, 0.03))
                linhas.append([f"OP{op+1}", f"T-10{peca+1}", rep + 1,
                               f"{erro:.3f}"])
    salvar("estudo_rr.csv", ["operador", "instrumento", "replica", "erro_c"],
           linhas)

    # --- 3) Padrão de verificação (check standard), 24 meses --------------
    # Verdade plantada: deriva linear de +0,004 °C/mês, ruído s = 0,02 °C.
    # Vinte e quatro meses dão dois ciclos anuais completos: a carta de
    # controle usa os 12 primeiros como linha de base e os 12 seguintes
    # para evidenciar a deriva acumulada (cerca de 0,09 °C no período).
    meses = np.arange(1, 25)
    valor = 50.00 + 0.004 * (meses - 1) + rng.normal(0, 0.02, size=24)
    salvar(
        "padrao_verificacao.csv",
        ["mes", "valor_c"],
        [[int(m), f"{v:.3f}"] for m, v in zip(meses, valor)],
    )

    # --- 4) Aceitação de 6 instrumentos ------------------------------------
    # Erro médio e incerteza expandida U (k=2) de cada calibração; valor de
    # referência de comparação (interlaboratorial) para o erro normalizado En.
    # Os seis casos foram escolhidos para cobrir as decisões possíveis:
    # aprovação folgada, aprovação próxima do limite, zona condicional da
    # banda de guarda, reprovação por erro acima do MPE e divergência
    # interlaboratorial (En alto) mesmo com erro dentro do MPE. Valores
    # fixos, sem sorteio: são casos de decisão, não amostra estatística.
    instrumentos = [
        # id, erro_lab, U_lab, erro_ref, U_ref
        ("T-042", 0.18, 0.12, 0.15, 0.05),
        ("T-101", -0.07, 0.10, -0.05, 0.05),
        ("T-102", 0.31, 0.14, 0.29, 0.06),
        ("T-103", -0.44, 0.16, -0.40, 0.06),
        ("T-104", 0.12, 0.11, 0.28, 0.05),   # En alto: divergência do laboratório
        ("T-105", 0.58, 0.15, 0.55, 0.06),   # erro acima do MPE de 0,50
    ]
    salvar(
        "instrumentos_aceitacao.csv",
        ["instrumento", "erro_lab_c", "U_lab_c", "erro_ref_c", "U_ref_c",
         "mpe_c"],
        [[i, e, u, er, ur, 0.50] for i, e, u, er, ur in instrumentos],
    )


if __name__ == "__main__":
    main()
