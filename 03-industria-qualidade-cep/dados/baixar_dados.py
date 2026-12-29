"""Aquisição da base real Steel Plates Faults (UCI Machine Learning Repository).

Objetivo
    Baixar a base pública de defeitos em chapas de aço e convertê-la para CSV
    com cabeçalho, no formato consumido pela análise de Pareto do projeto.
    A base reúne 1.941 chapas, 27 atributos geométricos e 7 tipos de defeito
    codificados em colunas binárias (uma por tipo).

Entradas
    - Arquivo compactado publicado pelo UCI em
      'https://archive.ics.uci.edu/static/public/198/steel+plates+faults.zip',
      contendo o arquivo tabular 'Faults.NNA' (valores separados por tabulação,
      sem cabeçalho). Página da base:
      'https://archive.ics.uci.edu/dataset/198/steel+plates+faults'.
    - Nenhum parâmetro de linha de comando; a URL e o destino são fixos para
      garantir reprodutibilidade da carga.

Saídas
    - Arquivo 'steel_plates_faults.csv' gravado nesta mesma pasta ('dados/'),
      com as 34 colunas nomeadas em COLUNAS e 1.941 linhas de dados.
    - Mensagens de progresso e de confirmação no terminal.

Uso
    Executar 'python3 dados/baixar_dados.py' a partir da raiz do projeto.
"""
# Dependências restritas à biblioteca padrão: a carga não exige pacotes
# externos, o que mantém o script executável em qualquer ambiente Python 3.
import io, urllib.request, zipfile
from pathlib import Path

# URL oficial do UCI (endereço estável do arquivo compactado da base).
URL = "https://archive.ics.uci.edu/static/public/198/steel+plates+faults.zip"
# Destino ancorado na pasta deste script, e não no diretório de trabalho,
# para o CSV cair sempre em 'dados/' independentemente de onde o comando roda.
DESTINO = Path(__file__).parent

# Nomes das 34 colunas na ordem exata do arquivo 'Faults.NNA', conforme o
# dicionário da base no UCI: 27 atributos do processo/geometria seguidos das
# 7 colunas binárias de defeito, que são as usadas no Pareto.
COLUNAS = ["X_Minimum","X_Maximum","Y_Minimum","Y_Maximum","Pixels_Areas",
 "X_Perimeter","Y_Perimeter","Sum_of_Luminosity","Minimum_of_Luminosity",
 "Maximum_of_Luminosity","Length_of_Conveyer","TypeOfSteel_A300",
 "TypeOfSteel_A400","Steel_Plate_Thickness","Edges_Index","Empty_Index",
 "Square_Index","Outside_X_Index","Edges_X_Index","Edges_Y_Index",
 "Outside_Global_Index","LogOfAreas","Log_X_Index","Log_Y_Index",
 "Orientation_Index","Luminosity_Index","SigmoidOfAreas",
 "Pastry","Z_Scratch","K_Scatch","Stains","Dirtiness","Bumps","Other_Faults"]

def main():
    """Baixa a base do UCI, valida as dimensões e grava o CSV com cabeçalho.

    O download é feito em memória e o arquivo interno é lido diretamente do
    ZIP, sem extração intermediária em disco: menos arquivos temporários e
    nenhuma etapa manual entre a fonte e o CSV final. Antes da gravação, as
    dimensões são conferidas por asserção (1.941 linhas x 34 colunas); se a
    fonte mudar de formato, a carga falha de forma explícita em vez de gerar
    um CSV silenciosamente incorreto para as etapas seguintes.
    """
    print("Baixando", URL)
    # Timeout explícito para a carga não ficar pendurada em rede indisponível.
    bruto = urllib.request.urlopen(URL, timeout=60).read()
    with zipfile.ZipFile(io.BytesIO(bruto)) as z:
        dados = z.read("Faults.NNA").decode()
    # O arquivo original é separado por tabulações e não tem cabeçalho;
    # a conversão para CSV nomeado acontece na gravação, abaixo.
    linhas = [l.split("\t") for l in dados.strip().splitlines()]
    # Validação estrutural da fonte antes de persistir qualquer dado.
    assert len(linhas) == 1941 and len(linhas[0]) == 34, (len(linhas), len(linhas[0]))
    saida = DESTINO / "steel_plates_faults.csv"
    with open(saida, "w") as f:
        f.write(",".join(COLUNAS) + "\n")
        for l in linhas:
            f.write(",".join(l) + "\n")
    print("Salvo:", saida, "| linhas:", len(linhas))

# Execução apenas quando o arquivo é chamado diretamente; importar o módulo
# não dispara download, o que permite reutilizar URL/COLUNAS sem efeito colateral.
if __name__ == "__main__":
    main()
