"""Gráficos do dashboard, gerados a partir dos KPIs já calculados.

Objetivo:
    Produzir as 5 imagens de apresentação do projeto sem recalcular
    nenhuma métrica: a fonte única dos números é o arquivo de resultados
    gravado por 'construir_modelo.py', de modo que gráfico e KPI publicado
    nunca divergem por definições diferentes.

Entradas:
    'dados/processados/resultados.json', com receita mensal, top de
    categorias, receita por UF, notas médias por grupo de atraso e mix de
    pagamento, todos calculados sobre os dados reais da Olist.

Saídas:
    'imagens/01_receita_mensal.png', 'imagens/02_top_categorias.png',
    'imagens/03_receita_uf.png', 'imagens/04_atraso_x_nota.png' e
    'imagens/05_mix_pagamento.png', em estilo claro azul/verde.

Execução: 'python3 dados/gerar_graficos.py', após 'construir_modelo.py'.
"""
import json, pathlib
import matplotlib
# Backend Agg: renderiza em arquivo sem exigir interface gráfica, o que
# permite executar em servidor ou em automação.
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

# Raiz ancorada neste arquivo: os caminhos de entrada e saída não dependem
# da pasta de trabalho de onde o comando é disparado.
RAIZ = pathlib.Path(__file__).resolve().parent.parent
res = json.loads((RAIZ/"dados/processados/resultados.json").read_text(encoding="utf-8"))
# Paleta única do projeto: azul para séries principais, verde para
# destaque positivo e cinza para eixos, sem competir com os dados.
AZUL, VERDE, CINZA = "#1565C0", "#00897B", "#90A4AE"
plt.rcParams.update({"figure.facecolor": "white", "axes.facecolor": "white",
                     "font.family": "DejaVu Sans", "axes.edgecolor": CINZA})

def salvar(fig, nome):
    """Grava a figura em 'imagens/' e libera a memória da figura.

    tight_layout evita corte de rótulos; dpi=150 mantém nitidez em tela
    e em apresentação sem gerar arquivo pesado; fechar a figura impede
    acúmulo de figuras abertas ao gerar os 5 gráficos em sequência.
    """
    fig.tight_layout(); fig.savefig(RAIZ/"imagens"/nome, dpi=150); plt.close(fig); print(nome)

# 1) Receita mensal: o recorte jan/2017 a ago/2018 exclui o início
# esparso de 2016 e a cauda incompleta a partir de set/2018, que
# distorceriam a leitura de tendência. Valores divididos por 1.000 para
# o eixo ficar em R$ mil, com área preenchida leve sob a linha. (corta cauda incompleta 2018-09+ e inicio esparso 2016)
m = {k: v for k, v in res["receita_mensal"].items() if "2017-01" <= k <= "2018-08"}
fig, ax = plt.subplots(figsize=(10, 4.2))
ax.plot(list(m), [v/1000 for v in m.values()], color=AZUL, marker="o", ms=4, lw=2)
ax.fill_between(list(m), [v/1000 for v in m.values()], color=AZUL, alpha=0.12)
ax.set_title("Receita mensal sem frete (R$ mil) — jan/2017 a ago/2018")
ax.set_ylabel("R$ mil"); plt.setp(ax.get_xticklabels(), rotation=45, ha="right"); ax.grid(axis="y", alpha=.3)
salvar(fig, "01_receita_mensal.png")

# 2) Top 10 categorias: barras horizontais acomodam nomes longos de
# categoria; a ordem é invertida porque barh desenha de baixo para cima,
# e assim a maior receita fica no topo.
cat = res["top_categorias"]
fig, ax = plt.subplots(figsize=(9, 4.6))
ax.barh(list(cat)[::-1], [v/1000 for v in list(cat.values())[::-1]], color=VERDE)
ax.set_title("Top 10 categorias por receita (R$ mil)"); ax.set_xlabel("R$ mil"); ax.grid(axis="x", alpha=.3)
salvar(fig, "02_top_categorias.png")

# 3) Receita por UF: valores divididos por 1e6 para o eixo ficar em
# R$ milhões, escala em que a concentração geográfica é legível.
uf = res["receita_por_uf_top10"]
fig, ax = plt.subplots(figsize=(9, 4.4))
ax.bar(list(uf), [v/1e6 for v in uf.values()], color=AZUL)
ax.set_title("Receita por UF do cliente — top 10 (R$ milhoes)"); ax.set_ylabel("R$ milhoes"); ax.grid(axis="y", alpha=.3)
salvar(fig, "03_receita_uf.png")

# 4) Atraso x nota: eixo fixo de 0 a 5, a escala completa da avaliação,
# para a diferença entre grupos não parecer maior do que é. Vermelho
# reservado ao grupo atrasado, o único ponto de atenção do painel.
fig, ax = plt.subplots(figsize=(6.5, 4.2))
grupos = ["No prazo", "Atrasado"]; notas = [res["nota_media_no_prazo"], res["nota_media_atrasados"]]
ax.bar(grupos, notas, color=[VERDE, "#C62828"], width=.55)
# Rótulo com arredondamento comercial (ROUND_HALF_UP sobre Decimal): o
# número exibido bate com o arredondamento esperado em relatório, sem o
# efeito do arredondamento bancário nem de ponto flutuante binário.
from decimal import Decimal, ROUND_HALF_UP
for i, n in enumerate(notas):
    rotulo = str(Decimal(str(n)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)).replace(".", ",")
    ax.text(i, n + .08, rotulo, ha="center", fontsize=13, fontweight="bold")
ax.set_ylim(0, 5); ax.set_title("Nota media da avaliacao (1 a 5)"); ax.grid(axis="y", alpha=.3)
salvar(fig, "04_atraso_x_nota.png")

# 5) Mix de pagamento: rótulos traduzidos para leitura executiva, com
# retorno ao código original se surgir um tipo não mapeado; ordem
# invertida pelo mesmo motivo do gráfico de categorias.
pag = res["pagamento_mix_pct"]
# Tradução apenas de exibição: os códigos da fonte permanecem nos dados
# e nas consultas SQL, sem tradução destrutiva na base.
rotulos = {"credit_card": "Cartao de credito", "boleto": "Boleto", "voucher": "Voucher", "debit_card": "Cartao de debito"}
fig, ax = plt.subplots(figsize=(7, 4.2))
ax.barh([rotulos.get(k, k) for k in pag][::-1], list(pag.values())[::-1], color=AZUL)
ax.set_title("Pedidos por tipo de pagamento principal (%)"); ax.set_xlabel("% dos pedidos validos"); ax.grid(axis="x", alpha=.3)
salvar(fig, "05_mix_pagamento.png")
