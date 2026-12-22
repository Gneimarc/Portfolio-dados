"""Gera o hospital simulado (DECLARADO, reproduzível, sem dado pessoal).

Calibração: mesmos 220 leitos e 6 especialidades do censo sintético do
Projeto 4; permanência média-alvo por especialidade = permanência implícita
daquele censo (ocupação/giro). O processo gerador é um hazard diário: toda
manhã o paciente tem uma probabilidade de alta que sobe com os dias
internado e cai com gravidade, comorbidades, exame/parecer pendente e fim
de semana — exatamente as variáveis que o modelo enxerga de manhã.
A hora da alta é tardia (média ~16h30) e piora com pendência: é a dor que
o painel ataca. Semente fixa (42) => qualquer pessoa reproduz os números.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

SEMENTE = 42
# especialidade: (leitos, permanência média-alvo dias, ocupação-alvo)
PARAMS = {
    "Clínica Médica": (70, 5.2, 0.81), "Cardiologia": (30, 4.9, 0.84),
    "Cirurgia Geral": (45, 4.1, 0.77), "Ortopedia": (30, 3.5, 0.71),
    "Pediatria": (20, 3.1, 0.68), "UTI Adulto": (25, 6.3, 0.89),
}
IDADE_MEDIA = {"Clínica Médica": 62, "Cardiologia": 66, "Cirurgia Geral": 52,
               "Ortopedia": 55, "Pediatria": 7, "UTI Adulto": 63}
P_EMERGENCIA = {"Clínica Médica": .72, "Cardiologia": .68, "Cirurgia Geral": .45,
                "Ortopedia": .55, "Pediatria": .70, "UTI Adulto": .80}


def _sig(z):
    return 1 / (1 + np.exp(-z))


def _intercepto_calibrado(permanencia_alvo: float, esp: str) -> float:
    """Bissecção: acha o intercepto do hazard que gera a permanência-alvo
    para um paciente típico (efeitos médios de pendência/fim de semana)."""
    def permanencia_media(a):
        sobrevivencia, esperado = 1.0, 0.0
        for dias in range(0, 40):
            # pendência média cai com o tempo; fim de semana = 2/7 dos dias
            comorb_media = max(IDADE_MEDIA[esp] - 30, 0) / 22
            grav_media = 3.4 if esp == "UTI Adulto" else 2.8
            efeito = (-0.45 * 0.35 * 0.55 ** dias - 0.45 * 2 / 7
                      - 0.22 * comorb_media - 0.38 * (grav_media - 3)
                      - 0.15 * P_EMERGENCIA[esp]
                      - 0.012 * (IDADE_MEDIA[esp] - 55 if esp != 'Pediatria' else 0))
            h = _sig(a + 0.85 * np.log1p(dias) + efeito)
            esperado += sobrevivencia
            sobrevivencia *= (1 - h)
        return esperado
    lo, hi = -4.0, 2.0
    for _ in range(60):
        meio = (lo + hi) / 2
        if permanencia_media(meio) > permanencia_alvo:
            lo = meio
        else:
            hi = meio
    return (lo + hi) / 2


def gerar(dias: int = 730, inicio: str = "2024-01-01") -> tuple[pd.DataFrame, pd.DataFrame]:
    rng = np.random.default_rng(SEMENTE)
    interceptos = {e: _intercepto_calibrado(p[1], e) for e, p in PARAMS.items()}
    datas = pd.date_range(inicio, periods=dias, freq="D")
    internacoes, manhas = [], []
    id_seq = 0
    for data in datas:
        dow = data.dayofweek
        fator_dow = [1.12, 1.08, 1.05, 1.0, 0.92, 0.72, 0.68][dow]
        inverno = 1.15 if data.month in (6, 7, 8) else 1.0
        for esp, (leitos, perm, ocup) in PARAMS.items():
            lam = leitos * ocup / perm * fator_dow
            if esp in ("Clínica Médica", "UTI Adulto"):
                lam *= inverno
            for _ in range(rng.poisson(lam)):
                id_seq += 1
                idade = int(np.clip(rng.normal(IDADE_MEDIA[esp],
                                               4 if esp == "Pediatria" else 16),
                                    0, 14 if esp == "Pediatria" else 97))
                comorb = int(np.clip(rng.poisson(max(idade - 30, 0) / 22), 0, 6))
                gravidade = int(np.clip(round(rng.normal(3.4 if esp == "UTI Adulto" else 2.8, 1)), 1, 5))
                emergencia = int(rng.random() < P_EMERGENCIA[esp])
                exame = int(rng.random() < 0.38)
                parecer = int(rng.random() < 0.22)
                exame_ini, parecer_ini = exame, parecer
                # hazard diário até a alta (máx. 35 dias)
                for dias_ja in range(35):
                    dia = data + pd.Timedelta(days=dias_ja)
                    logit = (interceptos[esp] + 0.85 * np.log1p(dias_ja)
                             - 0.22 * comorb - 0.38 * (gravidade - 3)
                             - 0.012 * (idade - 55 if esp != "Pediatria" else 0)
                             - 0.55 * exame - 0.65 * parecer
                             - 0.45 * (dia.dayofweek >= 5)
                             - 0.15 * emergencia)
                    alta = rng.random() < _sig(logit) or dias_ja == 34
                    manhas.append({
                        "id_internacao": id_seq, "data": dia, "especialidade": esp,
                        "idade": idade, "comorbidades": comorb, "gravidade": gravidade,
                        "origem_emergencia": emergencia, "dias_ja": dias_ja,
                        "dia_semana": dia.dayofweek, "exame_pendente": exame,
                        "parecer_pendente": parecer, "alta_hoje": int(alta)})
                    if alta:
                        permanencia = dias_ja + 1
                        # alta tardia: pendência e fim de semana empurram a hora
                        hora_alta = float(np.clip(rng.normal(
                            15.8 + 1.6 * exame + 1.2 * parecer
                            + 0.8 * (dia.dayofweek >= 5), 2.1), 8, 22))
                        internacoes.append({
                            "id_internacao": id_seq, "especialidade": esp,
                            "idade": idade, "comorbidades": comorb,
                            "gravidade": gravidade, "origem_emergencia": emergencia,
                            "exame_pendente": exame_ini, "parecer_pendente": parecer_ini,
                            "data_admissao": data, "data_alta": dia,
                            "permanencia_dias": permanencia,
                            "hora_alta": round(hora_alta, 2),
                            "limpeza_min": int(np.clip(rng.normal(90, 25), 35, 240))})
                        break
                    # pendências se resolvem ao longo dos dias (sem painel: devagar)
                    if exame and rng.random() < 0.45:
                        exame = 0
                    if parecer and rng.random() < 0.40:
                        parecer = 0
    return pd.DataFrame(internacoes), pd.DataFrame(manhas)


if __name__ == "__main__":
    inter, man = gerar()
    inter.to_csv("dados/internacoes_simuladas.csv", index=False)
    man.to_csv("dados/manhas_simuladas.csv", index=False)
    print(f"{len(inter)} internações, {len(man)} manhãs-paciente")
    print(inter.groupby("especialidade")["permanencia_dias"].mean().round(2))
    print("hora média da alta:", round(inter["hora_alta"].mean(), 2))
