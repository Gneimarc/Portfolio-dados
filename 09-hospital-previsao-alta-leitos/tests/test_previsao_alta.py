"""Testes do núcleo de previsão de alta e do painel da manhã.

Objetivo: travar o comportamento das peças críticas — expansão em manhãs,
AUC, coerência das probabilidades em horizonte, regra de ação e soma das
probabilidades no resumo — com casos pequenos conferíveis à mão.
Entradas: dados sintéticos mínimos construídos nos próprios testes; nenhum
arquivo externo é lido, para a suíte rodar em qualquer ambiente.
Saídas: aprovação/falha de cada teste. Rodar com
'python3 -m pytest tests/ -q' ou diretamente
'python3 tests/test_previsao_alta.py' (imprime 'OK' por teste).
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

# Import do núcleo em 'src/' sem exigir instalação do projeto.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from previsao_alta import (LogisticaIRLS, acao_recomendada, auc,  # noqa: E402
                           expandir_manhas, features_sim, montar_painel,
                           prever_horizonte)


def test_expandir_manhas():
    """Permanências 1 e 3 viram 4 manhãs, com alta só no último dia."""
    df = pd.DataFrame({"permanencia": [1, 3]})
    m = expandir_manhas(df, "permanencia")
    assert len(m) == 4
    assert m["alta_hoje"].tolist() == [1, 0, 0, 1]
    assert m["dias_ja"].tolist() == [0, 0, 1, 2]
    assert m["restante_real"].tolist() == [0, 2, 1, 0]


def test_auc_perfeita_e_aleatoria():
    """AUC 1 com separação perfeita e 0,5 quando há empate total."""
    assert auc(np.array([0, 0, 1, 1]), np.array([.1, .2, .8, .9])) == 1.0
    assert abs(auc(np.array([0, 1]), np.array([.5, .5])) - 0.5) < 1e-9


def _manhas_exemplo(n=400):
    """Manhãs sintéticas mínimas para treinar o modelo nos testes.

    Semente fixa para o resultado não oscilar entre execuções; as colunas
    são exatamente as que 'features_sim' consome.
    """
    rng = np.random.default_rng(0)
    return pd.DataFrame({
        "especialidade": rng.choice(["Clínica Médica", "Ortopedia"], n),
        "idade": rng.integers(20, 90, n), "comorbidades": rng.integers(0, 4, n),
        "gravidade": rng.integers(1, 5, n), "exame_pendente": rng.integers(0, 2, n),
        "parecer_pendente": rng.integers(0, 2, n),
        "origem_emergencia": rng.integers(0, 2, n),
        "dias_ja": rng.integers(0, 10, n), "dia_semana": rng.integers(0, 7, n)})


def test_modelo_e_horizonte_coerentes():
    """Probabilidades em [0,1], monotônicas no horizonte e espera >= 0."""
    m = _manhas_exemplo()
    X, _ = features_sim(m)
    y = (m["dias_ja"] >= 5).astype(float).to_numpy()  # sinal aprendível
    modelo = LogisticaIRLS().fit(X, y)
    prev = prever_horizonte(modelo, m, features_sim)
    assert prev["p_alta_hoje"].between(0, 1).all()
    assert (prev["p_alta_ate_amanha"] >= prev["p_alta_hoje"] - 1e-9).all()
    assert (prev["dias_restantes_esperados"] >= 0).all()


def test_acao_recomendada():
    """Pendência com alta provável prioriza; probabilidade baixa não age."""
    assert "PRIORIZAR exame" in acao_recomendada(0.6, 1, 0)
    assert "Preparar alta" in acao_recomendada(0.6, 0, 0)
    assert "Revisar pendência" in acao_recomendada(0.30, 1, 0)
    assert "Reavaliar" in acao_recomendada(0.30, 0, 0)
    assert "Sem ação" in acao_recomendada(0.05, 1, 1)


def test_painel_soma_probabilidades():
    """Resumo do painel: ocupados e altas esperadas batem com os pacientes."""
    inter = pd.DataFrame({
        "id_internacao": [1, 2], "especialidade": ["Clínica Médica"] * 2,
        "idade": [60, 70], "comorbidades": [1, 2], "gravidade": [2, 3],
        "origem_emergencia": [1, 0], "exame_pendente": [1, 0],
        "parecer_pendente": [0, 0],
        "data_admissao": pd.to_datetime(["2025-01-01", "2025-01-03"]),
        "data_alta": pd.to_datetime(["2025-01-10", "2025-01-09"])})
    m = _manhas_exemplo()
    X, _ = features_sim(m)
    modelo = LogisticaIRLS().fit(X, (m["dias_ja"] >= 5).astype(float).to_numpy())
    pacientes, resumo = montar_painel(inter, modelo, pd.Timestamp("2025-01-06"))
    assert len(pacientes) == 2
    cm = resumo[resumo["especialidade"] == "Clínica Médica"].iloc[0]
    assert cm["ocupados_7h"] == 2
    assert abs(cm["altas_esperadas_hoje"]
               - round(pacientes["p_alta_hoje"].sum(), 1)) < 0.11


if __name__ == "__main__":
    # Execução sem pytest: roda cada função 'test_*' e imprime o resultado,
    # útil em ambientes mínimos de conferência.
    for nome, fn in sorted(dict(globals()).items()):
        if nome.startswith("test_"):
            fn(); print(f"OK {nome}")
