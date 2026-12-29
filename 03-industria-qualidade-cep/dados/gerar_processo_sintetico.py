"""Geração dos dados sintéticos de processo para cartas de controle, Cp/Cpk e Gage R&R.

Objetivo
    Produzir, de forma reproduzível, as séries de medições usadas nas cartas
    X-barra/R, no cálculo de capacidade e no estudo de sistema de medição.
    Como não há base pública aberta de medições dimensionais com subgrupos
    racionais e causa especial conhecida, os dados são simulados com
    parâmetros declarados e verdade conhecida, o que permite validar se cada
    técnica detecta o efeito plantado. Nenhum número gerado aqui corresponde
    a medição de uma planta industrial real; o Pareto de defeitos do projeto
    usa a base real Steel Plates Faults (UCI), baixada por 'baixar_dados.py'.

Entradas
    - Nenhum arquivo de entrada e nenhum parâmetro externo. Todos os
      parâmetros do cenário estão declarados no código: usinagem de um eixo
      com diâmetro nominal de 25,00 mm e especificação de 24,90 a 25,10 mm,
      40 subgrupos de n=5 peças (um por hora), 3 turnos e 2 linhas.
    - Semente fixa (42) do gerador aleatório, para que qualquer execução
      reproduza exatamente os mesmos arquivos.

Saídas
    - Arquivo 'processo_sintetico.csv' nesta pasta ('dados/'): 200 medições
      (40 subgrupos x 5 peças) com turno, linha e diâmetro em mm. A partir do
      subgrupo 26 a média do processo desloca +0,03 mm (desgaste de
      ferramenta), causa especial plantada para as regras de Nelson.
    - Arquivo 'gage_rr_sintetico.csv' nesta pasta: 90 medições do estudo de
      Gage R&R (10 peças x 3 operadores x 3 repetições), com componentes de
      variância conhecidos.
    - Mensagens de confirmação no terminal, identificando os dados como
      simulados.

Uso
    Executar 'python3 dados/gerar_processo_sintetico.py' a partir da raiz
    do projeto.
"""
import numpy as np, pandas as pd
from pathlib import Path

# Gerador com semente fixa: reprodutibilidade total das séries geradas.
# O mesmo gerador alimenta processo e Gage R&R em sequência, portanto a
# ordem de chamada das funções faz parte da definição dos dados.
rng = np.random.default_rng(42)
# Saídas ancoradas na pasta deste script ('dados/'), independentemente do
# diretório de trabalho de quem executa o comando.
DESTINO = Path(__file__).parent

def processo():
    """Gera as medições do processo e grava 'processo_sintetico.csv'.

    Desenho do cenário: subgrupos racionais de 5 peças consecutivas, como na
    prática de CEP em usinagem, com turno e linha registrados para permitir
    estratificação posterior. O desvio-padrão dentro do subgrupo é de
    0,02 mm. Até o subgrupo 25 o processo opera centrado no nominal
    (25,00 mm) e serve de Fase I para estimar os limites de controle; do
    subgrupo 26 em diante a média passa a 25,03 mm, simulando desgaste de
    ferramenta sem ajuste. Esse deslocamento de 1,5 desvio-padrão é o efeito
    que as cartas e as regras de Nelson devem sinalizar.

    Retorna o DataFrame gerado, além de gravar o CSV.
    """
    linhas = []
    for sub in range(1, 41):
        media = 25.00 if sub <= 25 else 25.03   # deslocamento plantado
        # Turnos em rodízio e linhas alternadas: fatores de estratificação
        # balanceados ao longo do tempo, sem confundir com o deslocamento.
        turno = ["A", "B", "C"][(sub - 1) % 3]
        linha = "L1" if sub % 2 else "L2"
        for peca in range(1, 6):
            # Medições normais em torno da média vigente, arredondadas a
            # 4 casas decimais (resolução típica de micrômetro digital).
            linhas.append(dict(subgrupo=sub, peca=peca, turno=turno, linha=linha,
                               diametro_mm=round(rng.normal(media, 0.02), 4)))
    df = pd.DataFrame(linhas)
    df.to_csv(DESTINO / "processo_sintetico.csv", index=False)
    print("processo_sintetico.csv:", len(df), "medições (SIMULADAS)")
    return df

def gage_rr():
    """Gera o estudo de Gage R&R e grava 'gage_rr_sintetico.csv'.

    Desenho cruzado clássico: 10 peças medidas por 3 operadores, com
    3 repetições por combinação, totalizando 90 medições. Os componentes de
    variância são plantados e conhecidos (peça com sigma de 0,030 mm,
    operador com sigma de 0,008 mm e repetição com sigma de 0,010 mm), de
    modo que a decomposição por ANOVA na análise pode ser conferida contra
    a verdade do cenário. O viés de cada operador é sorteado uma única vez
    e aplicado a todas as suas medições, como ocorre com diferença
    sistemática de técnica entre operadores.

    Retorna o DataFrame gerado, além de gravar o CSV.
    """
    # variâncias plantadas: peça sigma=0.030, operador sigma=0.008, repetição sigma=0.010
    linhas = []
    # Valores verdadeiros das peças, espalhados em torno do nominal.
    pecas = rng.normal(25.00, 0.030, 10)
    # Viés sistemático por operador (reprodutibilidade), fixo no estudo.
    vies_operador = rng.normal(0, 0.008, 3)
    for i, peca in enumerate(pecas, 1):
        for op in range(1, 4):
            for rep in range(1, 4):
                # Medida = valor da peça + viés do operador + erro de
                # repetição; arredondamento de 4 casas como no processo.
                linhas.append(dict(peca=i, operador=op, repeticao=rep,
                    medida_mm=round(peca + vies_operador[op-1] + rng.normal(0, 0.010), 4)))
    df = pd.DataFrame(linhas)
    df.to_csv(DESTINO / "gage_rr_sintetico.csv", index=False)
    print("gage_rr_sintetico.csv:", len(df), "medições (SIMULADAS)")
    return df

# Geração dos dois conjuntos em sequência fixa; a ordem importa para a
# reprodutibilidade, pois ambos consomem o mesmo gerador aleatório.
if __name__ == "__main__":
    processo(); gage_rr()
