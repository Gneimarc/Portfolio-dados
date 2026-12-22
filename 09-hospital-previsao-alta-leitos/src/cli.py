"""CLI do painel da manhã.

Exemplos:
  python3 src/cli.py painel --data 2025-10-27
  python3 src/cli.py painel --data 2025-10-27 --limiar 0.35 --saida painel.csv
  python3 src/cli.py avaliar        # roda o pipeline completo de avaliação
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from avaliar_e_painel import treinar_simulado  # noqa: E402
from previsao_alta import montar_painel  # noqa: E402

RAIZ = Path(__file__).resolve().parents[1]


def cmd_painel(args) -> int:
    inter = pd.read_csv(RAIZ / "dados/internacoes_simuladas.csv",
                        parse_dates=["data_admissao", "data_alta"])
    manhas = pd.read_csv(RAIZ / "dados/manhas_simuladas.csv", parse_dates=["data"])
    modelo, *_ = treinar_simulado(manhas)
    pacientes, resumo = montar_painel(inter, modelo, pd.Timestamp(args.data), manhas=manhas)
    print(f"\n=== PAINEL DA MANHÃ — {args.data} (hospital simulado, 220 leitos) ===")
    print(resumo.to_string(index=False))
    sinalizados = pacientes[pacientes["p_alta_hoje"] >= args.limiar]
    print(f"\n=== AÇÕES (p_alta_hoje >= {args.limiar}: {len(sinalizados)} pacientes) ===")
    cols = ["id_internacao", "especialidade", "idade", "dias_ja",
            "exame_pendente", "parecer_pendente", "p_alta_hoje",
            "p_alta_ate_amanha", "dias_restantes_esperados", "acao"]
    print(sinalizados[cols].round(3).to_string(index=False))
    if args.saida:
        pacientes[cols].round(3).to_csv(args.saida, index=False)
        print(f"\nPainel completo salvo em {args.saida}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="comando", required=True)
    p = sub.add_parser("painel", help="monta o painel de uma manhã")
    p.add_argument("--data", required=True, help="AAAA-MM-DD")
    p.add_argument("--limiar", type=float, default=0.35)
    p.add_argument("--saida", help="CSV opcional com todos os internados")
    sub.add_parser("avaliar", help="avaliação completa + gráficos + resultados.json")
    args = parser.parse_args()
    if args.comando == "painel":
        return cmd_painel(args)
    import avaliar_e_painel
    avaliar_e_painel.main()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
