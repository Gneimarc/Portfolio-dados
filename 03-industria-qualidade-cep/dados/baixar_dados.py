"""Baixa a base REAL Steel Plates Faults (UCI Machine Learning Repository).

Fonte: https://archive.ics.uci.edu/dataset/198/steel+plates+faults
1.941 chapas de aço, 27 atributos geométricos e 7 tipos de defeito
(uma coluna binária por tipo). Usada aqui para o Pareto de defeitos.
"""
import io, urllib.request, zipfile
from pathlib import Path

URL = "https://archive.ics.uci.edu/static/public/198/steel+plates+faults.zip"
DESTINO = Path(__file__).parent

COLUNAS = ["X_Minimum","X_Maximum","Y_Minimum","Y_Maximum","Pixels_Areas",
 "X_Perimeter","Y_Perimeter","Sum_of_Luminosity","Minimum_of_Luminosity",
 "Maximum_of_Luminosity","Length_of_Conveyer","TypeOfSteel_A300",
 "TypeOfSteel_A400","Steel_Plate_Thickness","Edges_Index","Empty_Index",
 "Square_Index","Outside_X_Index","Edges_X_Index","Edges_Y_Index",
 "Outside_Global_Index","LogOfAreas","Log_X_Index","Log_Y_Index",
 "Orientation_Index","Luminosity_Index","SigmoidOfAreas",
 "Pastry","Z_Scratch","K_Scatch","Stains","Dirtiness","Bumps","Other_Faults"]

def main():
    print("Baixando", URL)
    bruto = urllib.request.urlopen(URL, timeout=60).read()
    with zipfile.ZipFile(io.BytesIO(bruto)) as z:
        dados = z.read("Faults.NNA").decode()
    linhas = [l.split("\t") for l in dados.strip().splitlines()]
    assert len(linhas) == 1941 and len(linhas[0]) == 34, (len(linhas), len(linhas[0]))
    saida = DESTINO / "steel_plates_faults.csv"
    with open(saida, "w") as f:
        f.write(",".join(COLUNAS) + "\n")
        for l in linhas:
            f.write(",".join(l) + "\n")
    print("Salvo:", saida, "| linhas:", len(linhas))

if __name__ == "__main__":
    main()
