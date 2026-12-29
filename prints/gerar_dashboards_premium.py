#!/usr/bin/env python3
"""Dashboards premium do portfólio: painéis densos estilo corporativo.
Somente números reais documentados nos READMEs dos projetos."""
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch
import numpy as np, os
OUT=os.path.dirname(os.path.abspath(__file__))
NAVY='#0b2a4a'; TEAL='#0e7c86'; CYAN='#22c3d6'; ORANGE='#f97316'; GREEN='#22c55e'; BG='#eef2f6'; CARD='white'; INK='#12324f'; MUT='#5b7186'
plt.rcParams['font.family']='DejaVu Sans'
def base(title,sub,accent=ORANGE):
    fig=plt.figure(figsize=(19.2,10.8),dpi=120); fig.patch.set_facecolor(BG)
    ax=fig.add_axes([0,0,1,1]); ax.axis('off'); ax.set_xlim(0,192); ax.set_ylim(0,108)
    ax.add_patch(FancyBboxPatch((0,96),192,12,boxstyle='square,pad=0',fc=NAVY,ec='none'))
    ax.add_patch(FancyBboxPatch((0,95.2),192,0.8,boxstyle='square,pad=0',fc=accent,ec='none'))
    ax.text(4,102.5,title,color='white',fontsize=25,weight='bold',va='center')
    ax.text(4,98.3,sub,color='#bfe3ea',fontsize=12.5,va='center')
    ax.text(188,102.5,'GLAUBE NEIMAR',color='white',fontsize=13,weight='bold',ha='right',va='center')
    ax.text(188,98.3,'Físico · Analista de Dados · Neuravex',color='#bfe3ea',fontsize=11,ha='right',va='center')
    return fig,ax
def card(ax,x,y,w,h,title=None):
    ax.add_patch(FancyBboxPatch((x,y),w,h,boxstyle='round,pad=0.4,rounding_size=1.2',fc=CARD,ec='#d4dee8',lw=1.2))
    if title: ax.text(x+2,y+h-3.2,title,color=INK,fontsize=12.5,weight='bold',va='center')
def kpis(ax,items,accent=ORANGE):
    w=184/len(items)
    for i,(v,l) in enumerate(items):
        x=4+i*w; card(ax,x,80,w-2,13)
        ax.add_patch(FancyBboxPatch((x,91.6),w-2,1.4,boxstyle='square,pad=0',fc=accent if i%2==0 else TEAL,ec='none'))
        ax.text(x+(w-2)/2,87.5,v,color=NAVY,fontsize=19,weight='bold',ha='center',va='center')
        ax.text(x+(w-2)/2,82.8,l,color=MUT,fontsize=10.5,ha='center',va='center')
def axes(fig,x,y,w,h):
    a=fig.add_axes([x/192,y/108,w/192,h/108]); a.set_facecolor('white')
    for s in ['top','right']: a.spines[s].set_visible(False)
    for s in ['left','bottom']: a.spines[s].set_color('#cbd8e4')
    a.tick_params(colors=MUT,labelsize=10); a.grid(axis='y',color='#e3ebf2',lw=0.8); a.set_axisbelow(True)
    return a
def donut(fig,x,y,s,vals,labels,colors,center):
    a=fig.add_axes([x/192,y/108,s/192,s/108]); a.pie(vals,colors=colors,startangle=90,wedgeprops=dict(width=0.38,edgecolor='white',lw=2))
    a.text(0,0,center,ha='center',va='center',fontsize=15,weight='bold',color=NAVY)
    a.legend(labels,loc='center',bbox_to_anchor=(0.5,-0.18),fontsize=10,frameon=False,ncol=2)
def table(ax,x,y,rows,w=42):
    for i,(a,b) in enumerate(rows):
        yy=y-i*4.6
        if i%2==0: ax.add_patch(FancyBboxPatch((x,yy-1.9),w,4.2,boxstyle='square,pad=0',fc='#eef5f8',ec='none'))
        ax.text(x+1.5,yy,a,color=INK,fontsize=11,va='center'); ax.text(x+w-1.5,yy,b,color=NAVY,fontsize=11,weight='bold',ha='right',va='center')
def save(fig,name):
    fig.savefig(os.path.join(OUT,name),facecolor=BG); plt.close(fig); print(name)

# 1 Olist
fig,ax=base('E-COMMERCE · MARKETPLACE','Projeto 01 — Olist · dados reais públicos · SQL + Power BI + DAX')
kpis(ax,[('97.901','pedidos válidos'),('R$ 13.433.961,52','receita sem frete'),('R$ 137,22','ticket médio'),('8,11%','taxa de atraso'),('4,29 × 2,57','nota no prazo × atrasado'),('94.699','clientes únicos')])
card(ax,4,42,72,35,'Nota média por entrega'); a=axes(fig,10,47,58,24); a.bar(['No prazo','Atrasado'],[4.29,2.57],color=[GREEN,ORANGE],width=.5); a.set_ylim(0,5)
for i,v in enumerate([4.29,2.57]): a.text(i,v+0.12,f'{v:.2f}'.replace('.',','),ha='center',weight='bold',color=NAVY)
card(ax,80,42,52,35,'Pagamento e concentração'); donut(fig,92,49,26,[75.48,24.52],['Cartão 75,48%','Outros 24,52%'],[TEAL,ORANGE],'75,48%')
card(ax,136,42,52,35,'Resumo executivo'); table(ax,137,70,[('Maior UF','SP · 38,23%'),('Maior categoria','beleza_saude'),('Receita categoria','R$ 1.253.883,64'),('Frete / receita','16,62%'),('Cancelamento','0,63%'),('Entrega mediana','10,22 dias')])
card(ax,4,4,184,35,'Leitura de negócio'); ax.text(8,30,'Atraso derruba a nota: 4,29 no prazo contra 2,57 atrasado.',fontsize=15,color=INK,weight='bold')
ax.text(8,23,'Receita concentrada em SP (38,23%) e cartão de crédito (75,48%, média de 3,55 parcelas).',fontsize=13,color=MUT)
ax.text(8,16,'Modelo estrela com 15 medidas DAX documentadas e valores esperados para conferência do painel.',fontsize=13,color=MUT)
ax.text(8,9,'Fonte: Brazilian E-Commerce Public Dataset by Olist (CC BY-NC-SA 4.0).',fontsize=11,color=MUT)
save(fig,'dashboard-olist-premium.png')

# 2 Fraude
fig,ax=base('BANCOS · TRIAGEM DE FRAUDE','Projeto 07 — priorização de alertas por valor em risco',TEAL)
kpis(ax,[('27','alertas p/ 80% do valor'),('1.552','na fila cronológica'),('80%','do valor fraudado'),('90,8%','com 50 revisões'),('11,0%','cronológica c/ 50'),('0,9703','AUC-ROC teste')],TEAL)
card(ax,4,42,88,35,'Alertas revisados para capturar o valor'); a=axes(fig,12,47,72,24); a.bar(['Priorizada','Cronológica'],[27,1552],color=[GREEN,ORANGE],width=.45)
for i,v in enumerate([27,1552]): a.text(i,v+45,f'{v:,}').replace(',','.') if False else a.text(i,v+45,str(v),ha='center',weight='bold',color=NAVY)
card(ax,96,42,44,35,'Captura com 50 revisões'); donut(fig,106,49,26,[90.8,9.2],['Capturado 90,8%','Restante 9,2%'],[GREEN,NAVY],'90,8%')
card(ax,144,42,44,35,'Comparativo'); table(ax,145,70,[('Priorizada','90,8%'),('Cronológica','11,0%'),('AUC-PR','0,7049'),('Meta','80% do valor'),('Fila priorizada','27 alertas'),('Fila cronológica','1.552')])
card(ax,4,4,184,35,'Decisão operacional'); ax.text(8,30,'Revisar 27 alertas na ordem certa captura 80% do valor fraudado.',fontsize=15,color=INK,weight='bold')
ax.text(8,22,'Na fila cronológica seriam 1.552 revisões para o mesmo resultado — o ganho é de capacidade do analista.',fontsize=13,color=MUT)
ax.text(8,14,'Modelo validado no período de teste: AUC-ROC 0,9703 e AUC-PR 0,7049.',fontsize=13,color=MUT)
save(fig,'dashboard-bancos-triagem-fraude-premium.png')

# 3 Hospital
fig,ax=base('HOSPITAL · INDICADORES','Projeto 04 — dados reais UCI + censo operacional simulado declarado',CYAN)
kpis(ax,[('101.766','internações'),('4,4 dias','permanência média'),('11,39%','reinternação 30d'),('1,62%','mortalidade'),('0,633','AUC risco'),('89,4%','ocupação UTI*')],CYAN)
card(ax,4,42,88,35,'Reinternação por permanência'); a=axes(fig,12,47,72,24); a.bar(['≤2d','3–4d','5–6d','7–9d'],[9.3,11.3,12.5,13.9],color=[TEAL,TEAL,ORANGE,ORANGE])
for i,v in enumerate([9.3,11.3,12.5,13.9]): a.text(i,v+0.4,f'{v:.1f}%'.replace('.',','),ha='center',weight='bold',color=NAVY)
card(ax,96,42,44,35,'Reinternação 30 dias'); donut(fig,106,49,26,[11.39,88.61],['Reinternou 11,39%','Não 88,61%'],[ORANGE,TEAL],'11,39%')
card(ax,144,42,44,35,'Operacional*'); table(ax,145,70,[('UTI ocupação','89,4%'),('Cardiologia','84,5%'),('Pediatria','68,0%'),('Giro UTI','4,29/mês'),('Giro Pediatria','6,62/mês'),('Espera Clín. Méd.','96 min')])
card(ax,4,4,184,35,'Leitura executiva'); ax.text(8,30,'Histórico de internações pesa mais que idade no risco de reinternação (OR 1,42).',fontsize=15,color=INK,weight='bold')
ax.text(8,22,'Nefrologia lidera a reinternação com 16,1% (n=1.539) — case-mix, não ranking de qualidade.',fontsize=13,color=MUT)
ax.text(8,14,'*Ocupação, giro e espera: censo simulado declarado. Assistencial: base real Diabetes 130-US Hospitals (UCI).',fontsize=11,color=MUT)
save(fig,'dashboard-hospital-premium.png')

# 4 Ruptura
fig,ax=base('E-COMMERCE · RUPTURA E ESTOQUE MORTO','Projeto 06 — ações priorizadas em reais',GREEN)
kpis(ax,[('37','SKUs em risco'),('7','severidade alta'),('R$ 5.195,97','capital morto'),('27,1%','do capital'),('R$ 19.163,29','capital imobilizado'),('24','SKUs 180d+ sem venda')],GREEN)
card(ax,4,42,88,35,'Capital imobilizado'); a=axes(fig,12,47,72,24); a.bar(['Capital morto','Demais'],[5195.97,19163.29-5195.97],color=[ORANGE,TEAL],width=.5)
a.text(0,5600,'R$ 5.195,97',ha='center',weight='bold',color=NAVY); a.text(1,14500,'R$ 13.967,32',ha='center',weight='bold',color=NAVY)
card(ax,96,42,44,35,'Capital morto'); donut(fig,106,49,26,[27.1,72.9],['Morto 27,1%','Girando 72,9%'],[ORANGE,GREEN],'27,1%')
card(ax,144,42,44,35,'Ações'); table(ax,145,70,[('REPOR_JA','37 SKUs'),('Severidade alta','7 SKUs'),('Margem em risco','R$ 518,06'),('Estoque morto','24 SKUs'),('Sem venda','180+ dias'),('Capital total','R$ 19.163,29')])
card(ax,4,4,184,35,'Decisão'); ax.text(8,30,'37 SKUs abaixo do ponto de reposição e R$ 5.195,97 presos em estoque morto.',fontsize=15,color=INK,weight='bold')
ax.text(8,22,'A ferramenta prioriza reposição e liquidação pelo valor em reais, não por intuição.',fontsize=13,color=MUT)
save(fig,'dashboard-ecommerce-ruptura-premium.png')

# 5 Industria
fig,ax=base('INDÚSTRIA · ALERTA PRECOCE','Projeto 08 — CEP + sensores SECOM real · linha simulada declarada',ORANGE)
kpis(ax,[('100%','recall linha simulada'),('24/24','lotes alertados'),('3 lotes','antecedência mediana'),('81,6%','precisão 3 lotes'),('42,3%','falhas SECOM'),('0,626','AUC futuro SECOM')])
card(ax,4,42,88,35,'SECOM real: falhas capturadas'); a=axes(fig,12,47,72,24); a.bar(['Capturadas','Total falhas'],[11,26],color=[GREEN,NAVY],width=.5)
for i,v in enumerate([11,26]): a.text(i,v+0.7,str(v),ha='center',weight='bold',color=NAVY)
card(ax,96,42,44,35,'Unidades alertadas'); donut(fig,106,49,26,[14.2,85.8],['Alertadas 14,2%','Demais 85,8%'],[ORANGE,TEAL],'14,2%')
card(ax,144,42,44,35,'Resultados'); table(ax,145,70,[('Precisão alerta','16,4%'),('Taxa base','5,52%'),('Ganho','3,0×'),('Custo evitado*','R$ 18.457'),('Redução*','51,2%'),('Ciclos com NC','15 de 15')])
card(ax,4,4,184,35,'Leitura honesta'); ax.text(8,30,'Na linha simulada, nenhum lote não conforme passou sem alerta prévio.',fontsize=15,color=INK,weight='bold')
ax.text(8,22,'Na base real SECOM, alertar 14,2% das unidades captura 42,3% das falhas.',fontsize=13,color=MUT)
ax.text(8,14,'*Custo evitado: estimativa contrafactual sobre série simulada, premissas explícitas.',fontsize=11,color=MUT)
save(fig,'dashboard-industria-alerta-premium.png')

# 6 Laboratorio / credito combinado metrologia
fig,ax=base('LABORATÓRIO · INCERTEZA E CONFORMIDADE','Projetos 05 e 10 — GUM, Monte Carlo e ILAC-G8',TEAL)
kpis(ax,[('+0,17 °C','erro calibração'),('±0,11 °C','incerteza expandida'),('k=1,96','fator abrangência'),('42,2%','%GRR'),('200 mil','Monte Carlo'),('21','testes automatizados')],TEAL)
card(ax,4,42,88,35,'Erro e incerteza'); a=axes(fig,12,47,72,24); a.bar(['Erro'],[0.17],color=[TEAL],width=.35); a.errorbar([0],[0.17],yerr=[0.11],color=ORANGE,capsize=8,lw=3); a.set_ylim(0,0.35); a.text(0,0.30,'+0,17 ± 0,11 °C',ha='center',weight='bold',color=NAVY)
card(ax,96,42,44,35,'%GRR'); donut(fig,106,49,26,[42.2,57.8],['Medição 42,2%','Processo 57,8%'],[ORANGE,TEAL],'42,2%')
card(ax,144,42,44,35,'Método'); table(ax,145,70,[('Orçamento','GUM'),('Validação','Monte Carlo'),('Decisão','ILAC-G8'),('Risco consumidor','calculado'),('TUR','MPE/U'),('Registro','SQL auditável')])
card(ax,4,4,184,35,'Decisão de conformidade'); ax.text(8,30,'Veredito com banda de guarda e risco do consumidor, não só passa/não passa.',fontsize=15,color=INK,weight='bold')
ax.text(8,22,'Dados de calibração simulados e declarados; método e testes são o produto.',fontsize=13,color=MUT)
save(fig,'dashboard-laboratorio-premium.png')
