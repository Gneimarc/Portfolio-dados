"""CLI da triagem: o que revisar hoje, com a capacidade que você tem.

Exemplos:
    # Fila padrão (alertas do período de teste já pontuados pelo pipeline)
    python src/cli.py --capacidade 200

    # Premissas de custo da sua operação + exportar a fila do dia
    python src/cli.py --capacidade 150 --custo-revisao 20 --custo-friccao 80 \
        --multiplicador 3 --exportar fila_do_dia.csv

    # Alertas próprios (CSV com colunas valor,p_fraude e, opcional, tempo)
    python src/cli.py --alertas meus_alertas.csv --capacidade 100

A saída mostra: quantos alertas existem, como a ação sugerida reparte a fila,
o que os N primeiros concentram de perda esperada e os 10 primeiros alertas
com justificativa. Se o CSV tiver a coluna ``fraude`` (desfecho conhecido,
só para avaliação retrospectiva), mostra também a captura real vs. FIFO.
"""

from __future__ import annotations

import argparse
import pathlib
import sys

import pandas as pd

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from triagem import (  # noqa: E402
    CUSTO_FRICCAO_PADRAO,
    CUSTO_REVISAO_PADRAO,
    MULTIPLICADOR_PERDA_PADRAO,
    alertas_para_capturar,
    ordenar_por_estrategia,
    priorizar,
    resumo_capacidade,
)

RAIZ = pathlib.Path(__file__).resolve().parent.parent
PADRAO = RAIZ / "dados" / "alertas_priorizados.csv"


def main() -> None:
    parser = argparse.ArgumentParser(description="Triagem e priorização de alertas de fraude")
    parser.add_argument("--alertas", default=str(PADRAO),
                        help="CSV de alertas com colunas valor,p_fraude[,tempo,fraude]")
    parser.add_argument("--capacidade", type=int, default=200,
                        help="quantos alertas o time revisa no período (padrão: 200)")
    parser.add_argument("--custo-revisao", type=float, default=CUSTO_REVISAO_PADRAO,
                        help="custo de revisar um alerta (tempo do analista)")
    parser.add_argument("--custo-friccao", type=float, default=CUSTO_FRICCAO_PADRAO,
                        help="custo de bloquear um cliente legítimo")
    parser.add_argument("--multiplicador", type=float,
                        default=MULTIPLICADOR_PERDA_PADRAO,
                        help="custo total por unidade perdida com fraude (1 = conservador)")
    parser.add_argument("--exportar", default=None,
                        help="salvar a fila priorizada completa neste CSV")
    args = parser.parse_args()

    caminho = pathlib.Path(args.alertas)
    if not caminho.exists():
        print(f"Arquivo não encontrado: {caminho}\n"
              "Rode antes: python dados/baixar_dados.py && python src/analise.py",
              file=sys.stderr)
        sys.exit(1)
    alertas = pd.read_csv(caminho)
    faltando = {"valor", "p_fraude"} - set(alertas.columns)
    if faltando:
        print(f"CSV sem as colunas obrigatórias: {sorted(faltando)}", file=sys.stderr)
        sys.exit(1)
    if "tempo" not in alertas.columns:
        alertas["tempo"] = range(len(alertas))

    fila = priorizar(alertas, args.custo_revisao, args.custo_friccao, args.multiplicador)
    capacidade = min(args.capacidade, len(fila))
    topo = fila.head(capacidade)

    print(f"Alertas na fila: {len(fila):,} | capacidade de revisão: {capacidade}")
    print("Ação sugerida (menor custo esperado):")
    for acao, qtd in fila["acao_sugerida"].value_counts().items():
        print(f"  {acao:>9}: {qtd:>6,} ({qtd / len(fila):.1%})")
    print(f"Perda esperada total da fila: {fila['perda_esperada'].sum():,.2f}")
    print(f"Os {capacidade} primeiros concentram "
          f"{topo['perda_esperada'].sum() / fila['perda_esperada'].sum():.1%} "
          f"da perda esperada ({topo['perda_esperada'].sum():,.2f}).")

    if "fraude" in fila.columns:  # avaliação retrospectiva (desfecho conhecido)
        for nome in ["priorizada (perda esperada)", "cronológica (FIFO)"]:
            ordenados = ordenar_por_estrategia(fila, nome)
            resumo = resumo_capacidade(ordenados, capacidade)
            print(f"[{nome}] revisando {capacidade}: captura "
                  f"{resumo['pct_valor_fraude']:.1%} do valor fraudado e "
                  f"{resumo['pct_fraudes']:.1%} dos casos; "
                  f"falsos positivos revisados: {resumo['falsos_positivos_revisados']}; "
                  f"alertas p/ 80% do valor: "
                  f"{alertas_para_capturar(ordenados, 0.8, 'valor')}")

    print("\nTop 10 da fila:")
    for _, alerta in fila.head(10).iterrows():
        print(f"  #{int(alerta['posicao_fila']):>3} [{alerta['acao_sugerida']:>8}] "
              f"{alerta['justificativa']}")

    if args.exportar:
        fila.to_csv(args.exportar, index=False)
        print(f"\nFila priorizada salva em {args.exportar}")


if __name__ == "__main__":
    main()
