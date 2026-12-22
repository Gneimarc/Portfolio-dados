"""Gera os dados SIMULADOS do Projeto 5 (laboratórios/metrologia).

Não existe base pública adequada de calibrações com orçamento de incerteza
completo, então os dados são simulados com verdade conhecida e semente fixa.
NENHUM número daqui é medição real — o objetivo é estudar o método (GUM,
R&R, carta de controle, Monte Carlo) com valores conferíveis.

Cenário: laboratório de calibração de temperatura. Instrumento principal:
termômetro digital T-042, resolução 0,01 °C, erro máximo admissível (MPE)
de ±0,50 °C, calibrado no ponto de 50 °C contra termômetro de referência
(PRT) em banho termostático.

Saídas (CSV nesta pasta):
  leituras_ponto_50c.csv      10 repetições do T-042 (avaliação Tipo A)
  estudo_rr.csv               R&R cruzado: 3 operadores x 5 termômetros x 3 réplicas
  padrao_verificacao.csv      padrão de verificação mensal, 24 meses, com deriva
  instrumentos_aceitacao.csv  6 instrumentos: erro, U, En e decisão de aceitação
"""
import csv
import os

import numpy as np

SEMENTE = 42
PASTA = os.path.dirname(os.path.abspath(__file__))


def salvar(nome, cabecalho, linhas):
    caminho = os.path.join(PASTA, nome)
    with open(caminho, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(cabecalho)
        w.writerows(linhas)
    print(f"{nome}: {len(linhas)} linhas")


def main():
    rng = np.random.default_rng(SEMENTE)

    # --- 1) Leituras do T-042 a 50 °C -------------------------------------
    # Verdade plantada: erro sistemático de +0,18 °C, dispersão s ≈ 0,04 °C.
    # Referência (PRT) indica 50,000 °C no banho durante o ensaio.
    leituras = rng.normal(50.18, 0.04, size=10)
    # Resolução do instrumento: 0,01 °C -> arredonda como no mostrador.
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
    efeito_peca = rng.normal(0, 0.15, size=5)
    efeito_operador = rng.normal(0, 0.02, size=3)
    linhas = []
    for op in range(3):
        for peca in range(5):
            for rep in range(3):
                erro = (0.10 + efeito_peca[peca] + efeito_operador[op]
                        + rng.normal(0, 0.01) + rng.normal(0, 0.03))
                linhas.append([f"OP{op+1}", f"T-10{peca+1}", rep + 1,
                               f"{erro:.3f}"])
    salvar("estudo_rr.csv", ["operador", "instrumento", "replica", "erro_c"],
           linhas)

    # --- 3) Padrão de verificação (check standard), 24 meses --------------
    # Verdade plantada: deriva linear de +0,004 °C/mês, ruído s = 0,02 °C.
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
