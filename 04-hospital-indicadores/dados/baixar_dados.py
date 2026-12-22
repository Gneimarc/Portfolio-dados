"""Baixa a base REAL Diabetes 130-US Hospitals (UCI, id 296).
101.766 internações de pacientes com diabetes, 130 hospitais dos EUA,
1999-2008. Sem dados pessoais identificáveis (ids anonimizados).
Fonte: https://archive.ics.uci.edu/dataset/296/diabetes+130-us+hospitals+for+years+1999-2008
Uso: python3 dados/baixar_dados.py
"""
import io, zipfile, urllib.request, pathlib
import pandas as pd
URL = "https://archive.ics.uci.edu/static/public/296/diabetes+130-us+hospitals+for+years+1999-2008.zip"
AQUI = pathlib.Path(__file__).parent
with urllib.request.urlopen(URL, timeout=120) as r:
    z = zipfile.ZipFile(io.BytesIO(r.read()))
d = pd.read_csv(z.open("diabetic_data.csv"))
# Guarda só as colunas usadas (arquivo menor, sem ids de paciente)
cols = ["race","gender","age","admission_type_id","discharge_disposition_id",
        "admission_source_id","time_in_hospital","medical_specialty",
        "num_lab_procedures","num_procedures","num_medications",
        "number_outpatient","number_emergency","number_inpatient",
        "number_diagnoses","max_glu_serum","A1Cresult","insulin",
        "change","diabetesMed","readmitted"]
d[cols].to_csv(AQUI/"diabetes_internacoes.csv", index=False)
print(f"{len(d)} internações salvas em diabetes_internacoes.csv")
