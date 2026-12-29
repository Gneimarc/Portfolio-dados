"""CLI da ferramenta de alerta precoce de não conformidade.

Exemplos:
  # pontuar os lotes da linha (CSV com medições em processo) e listar alertas
  'python3 src/cli.py lotes --csv dados/linha_simulada.csv'
  'python3 src/cli.py lotes --csv dados/linha_simulada.csv --saida alertas.csv'

  # um lote avulso, como o operador/inspetor digitaria no turno
  'python3 src/cli.py lote --media 25.024 --desvio 0.015 --temperatura 70
      --vibracao 3.1 --desgaste 72'

  # treinar/avaliar o modelo de sensores na base real SECOM
  'python3 src/cli.py secom'

Objetivo
--------
Expor o núcleo de alerta no terminal, nos três usos do turno e da
engenharia de qualidade: pontuar a série de lotes, consultar um lote
avulso e treinar/avaliar o modelo de sensores.

Entradas
--------
Subcomando 'lotes': CSV de medições em processo. Subcomando 'lote':
medições digitadas como argumentos. Subcomando 'secom':
'dados/secom.csv.gz' e o orçamento de inspeção.

Saídas
--------
Escores, semáforo e ação recomendada no terminal; avaliação e custo
quando o CSV traz o desfecho; CSV pontuado opcional ('--saida') e
métricas do modelo em JSON no subcomando 'secom'.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from alerta import avaliar_alertas, custo_evitado, pontuar_lotes, treinar_secom

RAIZ = Path(__file__).resolve().parents[1]
# Contrato mínimo de entrada do subcomando 'lotes': só medições em
# processo, nenhuma coluna da inspeção final — é o que torna o alerta precoce.
COLUNAS_PROCESSO = ["media_amostra_mm", "desvio_amostra_mm", "temperatura_c",
                    "vibracao_mm_s", "desgaste_ferramenta_pct"]


def cmd_lotes(args: argparse.Namespace) -> None:
    """Pontua a série de lotes do CSV e lista os alertados.

    Falha cedo se faltar coluna de processo. Se o CSV trouxer o desfecho
    da inspeção final, imprime também avaliação e custo evitado; sem
    desfecho, apenas pontua, como em produção.
    """
    df = pd.read_csv(args.csv)
    faltando = [c for c in COLUNAS_PROCESSO if c not in df.columns]
    if faltando:
        raise SystemExit(f"CSV sem as colunas de processo: {faltando}")
    p = pontuar_lotes(df)
    alertas = p[p["semaforo"] != "verde"]
    print(f"{len(p)} lotes pontuados | verde {(p['semaforo'] == 'verde').sum()} | "
          f"amarelo {(p['semaforo'] == 'amarelo').sum()} | "
          f"vermelho {(p['semaforo'] == 'vermelho').sum()}")
    cols = [c for c in ["lote", "turno", "escore_risco", "semaforo",
                        "frac_defeituosa_esperada", "custo_se_nc_final_rs",
                        "acao_recomendada"] if c in p.columns]
    print(alertas[cols].to_string(index=False))
    # Avaliação retrospectiva só quando há desfecho e ciclo: em produção
    # essas colunas ainda não existem no momento do alerta.
    if "lote_nao_conforme" in p.columns and "ciclo_ferramenta" in p.columns:
        print("\nAvaliação vs. inspeção final:")
        print(json.dumps(avaliar_alertas(p), indent=2, ensure_ascii=False))
        print(json.dumps(custo_evitado(p), indent=2, ensure_ascii=False))
    if args.saida:
        p.to_csv(args.saida, index=False)
        print(f"\nAlertas salvos em {args.saida}")


def cmd_lote(args: argparse.Namespace) -> None:
    """Consulta rápida de um lote avulso a partir das medições digitadas.

    Sem histórico, EWMA e tendência partem do próprio lote e subestimam a
    deriva; a saída avisa isso e aponta o subcomando de série.
    """
    # histórico mínimo p/ EWMA/tendência: repete o lote atual como contexto
    # (na prática, passe o CSV da linha; aqui é a consulta rápida do turno)
    linha = {"lote": 1, "turno": "?", "ciclo_ferramenta": 1,
             "media_amostra_mm": args.media, "desvio_amostra_mm": args.desvio,
             "temperatura_c": args.temperatura, "vibracao_mm_s": args.vibracao,
             "desgaste_ferramenta_pct": args.desgaste}
    p = pontuar_lotes(pd.DataFrame([linha])).iloc[0]
    print(f"Escore de risco: {p['escore_risco']:.0f}/100  ->  {p['semaforo'].upper()}")
    print(f"  subescores: margem {p['sub_margem']:.0f} | EWMA {p['sub_ewma']:.0f} | "
          f"tendência {p['sub_tendencia']:.0f} | sensores {p['sub_sensores']:.0f}")
    print(f"  fração defeituosa esperada sem ação: {p['frac_defeituosa_esperada']:.2%}")
    print(f"  custo se reprovar só na inspeção final: R$ {p['custo_se_nc_final_rs']:,.2f}")
    print(f"  ação recomendada: {p['acao_recomendada']}")
    print("  (EWMA/tendência sem histórico subestimam a deriva; "
          "para o turno real use `lotes --csv` com a série da linha.)")


def cmd_secom(args: argparse.Namespace) -> None:
    """Treina e avalia o modelo de sensores na base real SECOM.

    Imprime as métricas em JSON, sem os vetores internos de avaliação.
    """
    df = pd.read_csv(RAIZ / "dados/secom.csv.gz", parse_dates=["timestamp"])
    _, met = treinar_secom(df, orcamento_alerta=args.orcamento)
    print(json.dumps({k: v for k, v in met.items() if not k.startswith("_")},
                     indent=2, ensure_ascii=False))


def main() -> None:
    """Define os subcomandos e despacha para a função correspondente."""
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="comando", required=True)

    p_lotes = sub.add_parser("lotes", help="pontua lotes de um CSV de medições em processo")
    p_lotes.add_argument("--csv", required=True)
    p_lotes.add_argument("--saida", help="CSV de saída com escores e ações")
    p_lotes.set_defaults(func=cmd_lotes)

    p_lote = sub.add_parser("lote", help="consulta rápida de um lote avulso")
    p_lote.add_argument("--media", type=float, required=True, help="média da amostra (mm)")
    p_lote.add_argument("--desvio", type=float, default=0.014, help="desvio da amostra (mm)")
    p_lote.add_argument("--temperatura", type=float, default=62.0)
    p_lote.add_argument("--vibracao", type=float, default=1.8)
    p_lote.add_argument("--desgaste", type=float, default=0.0, help="%% da vida útil")
    p_lote.set_defaults(func=cmd_lote)

    p_secom = sub.add_parser("secom", help="treina/avalia o modelo na base real SECOM")
    p_secom.add_argument("--orcamento", type=float, default=0.15,
                         help="fração de unidades a segregar (padrão 0,15)")
    p_secom.set_defaults(func=cmd_secom)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
