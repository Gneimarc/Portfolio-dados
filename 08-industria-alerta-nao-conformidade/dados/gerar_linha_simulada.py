"""Gera a linha de usinagem SIMULADA (declarada) usada para medir antecedência.

Por que simular esta parte? A base real (SECOM) prova que sinais de processo
antecipam a falha do teste final, mas não traz especificação de engenharia,
lote, turno nem custo — e fábrica real não publica isso. Para demonstrar a
ferramenta completa (regra de CEP + ação recomendada + custo evitado em R$)
é preciso uma linha com verdade conhecida. Todos os parâmetros abaixo são
premissas declaradas, não medições de uma fábrica real.

Cenário plantado (semente 42):
- Peça: eixo Ø25,00 mm, especificação 24,94–25,06 mm (±0,06).
- Processo capaz mas sem folga: sigma verdadeiro ≈ 0,014 mm (Cpk inicial ≈ 1,43).
- Lotes sequenciais de 400 peças; em cada lote medem-se, DURANTE a produção
  (antes da inspeção final), uma amostra de n=25 peças + temperatura,
  vibração e desgaste acumulado da ferramenta.
- A ferramenta desgasta e a média deriva para cima ~0,0035 mm/lote; quando a
  deriva passa de ~0,036 mm a manutenção troca a ferramenta e a média volta
  ao alvo (ciclo de desgaste). É a deriva clássica que a inspeção final só
  enxerga quando o lote já reprovou.
- Em alguns lotes uma causa especial (temperatura alta) infla o sigma.
- Inspeção final: conta as peças fora da especificação no lote de 400;
  lote é NÃO CONFORME se > 2% das peças estão fora (critério declarado).
- A série é gerada SEM intervenção dos alertas (observacional), para que a
  antecedência do alerta possa ser medida contra a primeira reprovação.
  O custo evitado é, portanto, uma estimativa contrafactual (ver README).

Uso:  'python3 dados/gerar_linha_simulada.py'
Saída: 'dados/linha_simulada.csv'

Objetivo
--------
Gerar, com semente fixa, a linha de usinagem simulada declarada que
permite medir antecedência do alerta e custo evitado contra uma verdade
conhecida, sem apresentar simulação como dado de fábrica.

Entradas
--------
Nenhuma externa: parâmetros do cenário são as constantes do módulo.

Saídas
------
'dados/linha_simulada.csv' com medições em processo, desfecho da
inspeção final e colunas de verdade plantada (prefixo '_', só para
validação; a ferramenta de alerta não as usa).
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

# Parâmetros do cenário plantado. A semente fixa torna a série idêntica a
# cada geração, condição para os números citados serem reproduzíveis.
SEMENTE = 42
N_LOTES = 180
PECAS_POR_LOTE = 400
AMOSTRA_EM_PROCESSO = 25
ALVO, LIE, LSE = 25.00, 24.94, 25.06   # mm
SIGMA_BASE = 0.014                     # mm (Cpk inicial ≈ 1,43)
DERIVA_POR_LOTE = 0.0035               # mm/lote (desgaste da ferramenta)
DERIVA_TROCA_FERRAMENTA = 0.036        # mm: manutenção intervém (tarde)
LIMITE_NC = 0.02                       # >2% fora da espec. => lote não conforme
DESTINO = Path(__file__).resolve().parent / "linha_simulada.csv"


def gerar(semente: int = SEMENTE, n_lotes: int = N_LOTES) -> pd.DataFrame:
    """Gera a série de lotes com deriva por desgaste e inspeção final.

    Cada lote sorteia, nesta ordem, causa especial, média verdadeira,
    amostra em processo, sensores e defeituosas da inspeção final; a ordem
    fixa dos sorteios faz parte da reprodutibilidade da semente. A série é
    observacional: nenhum alerta intervém na geração.
    """
    rng = np.random.default_rng(semente)
    linhas = []
    deriva = 0.0
    ciclo = 1
    for lote in range(1, n_lotes + 1):
        turno = ["A", "B", "C"][(lote - 1) % 3]
        # causa especial ocasional: temperatura alta infla a dispersão
        causa_especial = rng.random() < 0.06
        sigma_true = SIGMA_BASE * (1.45 if causa_especial else 1.0)
        media_true = ALVO + deriva + rng.normal(0, 0.0015)

        # --- o que se mede DURANTE a produção (antes da inspeção final) ---
        amostra = rng.normal(media_true, sigma_true, AMOSTRA_EM_PROCESSO)
        # Sensores acompanham a deriva (causa física comum: desgaste), com
        # ruído próprio; a causa especial também eleva a temperatura.
        temperatura = 62 + 90 * deriva + (9 if causa_especial else 0) + rng.normal(0, 1.6)
        vibracao = 1.8 + 55 * deriva + rng.normal(0, 0.25)          # mm/s RMS
        desgaste = deriva / DERIVA_TROCA_FERRAMENTA * 100           # % da vida útil

        # --- inspeção final (só aqui a não conformidade "aparece") ---
        p_fora = float(stats.norm.cdf(LIE, media_true, sigma_true)
                       + 1 - stats.norm.cdf(LSE, media_true, sigma_true))
        # Contagem binomial das defeituosas do lote: a inspeção final vê a
        # realização, não a probabilidade — por isso lote limítrofe pode
        # passar ou reprovar por acaso de amostragem das 400 peças.
        defeituosas = int(rng.binomial(PECAS_POR_LOTE, p_fora))

        linhas.append({
            "lote": lote, "turno": turno, "linha": "L1", "ciclo_ferramenta": ciclo,
            "media_amostra_mm": round(float(amostra.mean()), 4),
            "desvio_amostra_mm": round(float(amostra.std(ddof=1)), 4),
            "temperatura_c": round(float(temperatura), 1),
            "vibracao_mm_s": round(float(vibracao), 2),
            "desgaste_ferramenta_pct": round(float(desgaste), 1),
            "pecas_lote": PECAS_POR_LOTE,
            "defeituosas_inspecao_final": defeituosas,
            "frac_fora_espec_final": round(defeituosas / PECAS_POR_LOTE, 4),
            "lote_nao_conforme": int(defeituosas / PECAS_POR_LOTE > LIMITE_NC),
            # verdade plantada (só para validação; a ferramenta NÃO usa)
            "_media_verdadeira_mm": round(float(media_true), 4),
            "_sigma_verdadeiro_mm": round(float(sigma_true), 4),
        })

        # desgaste avança; troca de ferramenta só quando a deriva já é grande
        deriva += DERIVA_POR_LOTE * rng.uniform(0.8, 1.25)
        if deriva >= DERIVA_TROCA_FERRAMENTA:
            deriva = 0.0
            ciclo += 1
    return pd.DataFrame(linhas)


if __name__ == "__main__":
    df = gerar()
    df.to_csv(DESTINO, index=False)
    nc = int(df["lote_nao_conforme"].sum())
    print(f"Salvo {DESTINO}: {len(df)} lotes de {PECAS_POR_LOTE} peças, "
          f"{nc} lotes não conformes na inspeção final ({nc / len(df):.1%}), "
          f"{int(df['defeituosas_inspecao_final'].sum())} peças defeituosas no total.")
