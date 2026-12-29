"""Aquisição da base real Diabetes 130-US Hospitals (UCI, id 296).

Objetivo
    Baixar a base pública de internações de pacientes com diabetes e gravar
    apenas as colunas utilizadas na análise de indicadores assistenciais
    (permanência, reinternação em 30 dias, mortalidade e modelo de risco).
    A base reúne 101.766 internações em 130 hospitais dos Estados Unidos,
    de 1999 a 2008, sem dados pessoais identificáveis (identificadores
    anonimizados na fonte).

Entradas
    - Arquivo compactado publicado pelo UCI em
      'https://archive.ics.uci.edu/static/public/296/diabetes+130-us+hospitals+for+years+1999-2008.zip',
      contendo o arquivo 'diabetic_data.csv'. Página da base:
      'https://archive.ics.uci.edu/dataset/296/diabetes+130-us+hospitals+for+years+1999-2008'.
    - Nenhum parâmetro de linha de comando; URL, colunas e destino são fixos
      para garantir reprodutibilidade da carga.

Saídas
    - Arquivo 'diabetes_internacoes.csv' gravado nesta mesma pasta
      ('dados/'), com as 21 colunas selecionadas e todas as internações.
    - Mensagem de confirmação no terminal com o total de linhas salvas.

Uso
    Executar 'python3 dados/baixar_dados.py' a partir da raiz do projeto.
"""
import io, zipfile, urllib.request, pathlib
import pandas as pd
# URL oficial do UCI (endereço estável do arquivo compactado da base).
URL = "https://archive.ics.uci.edu/static/public/296/diabetes+130-us+hospitals+for+years+1999-2008.zip"
# Destino ancorado na pasta deste script, e não no diretório de trabalho,
# para o CSV cair sempre em 'dados/' independentemente de onde o comando roda.
AQUI = pathlib.Path(__file__).parent
# Download em memória, sem extração intermediária em disco: o CSV interno é
# lido direto do ZIP. O timeout evita espera indefinida em rede indisponível.
with urllib.request.urlopen(URL, timeout=120) as r:
    z = zipfile.ZipFile(io.BytesIO(r.read()))
d = pd.read_csv(z.open("diabetic_data.csv"))
# Guarda só as colunas usadas (arquivo menor, sem ids de paciente)
# A seleção cobre demografia, tipo e origem da admissão, permanência,
# especialidade, intensidade de procedimentos e medicações, histórico de
# utilização prévia, exames de glicemia/HbA1c, conduta medicamentosa e o
# desfecho de reinternação. Descartar o restante na carga reduz o arquivo,
# elimina identificadores de paciente/encounter e deixa explícito o
# recorte de dados sobre o qual a análise foi construída.
cols = ["race","gender","age","admission_type_id","discharge_disposition_id",
        "admission_source_id","time_in_hospital","medical_specialty",
        "num_lab_procedures","num_procedures","num_medications",
        "number_outpatient","number_emergency","number_inpatient",
        "number_diagnoses","max_glu_serum","A1Cresult","insulin",
        "change","diabetesMed","readmitted"]
d[cols].to_csv(AQUI/"diabetes_internacoes.csv", index=False)
print(f"{len(d)} internações salvas em diabetes_internacoes.csv")
