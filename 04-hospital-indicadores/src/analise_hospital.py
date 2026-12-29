"""Análise de indicadores hospitalares assistenciais e operacionais (projeto 04).

Objetivo
    Calcular, em uma única passagem reproduzível, os indicadores do painel
    hospitalar em três frentes: (1) indicadores assistenciais sobre a base
    real de internações por diabetes do UCI — permanência, reinternação em
    30 dias por especialidade e faixa etária e mortalidade; (2) modelo
    interpretável de risco de reinternação por regressão logística, com
    discriminação (AUC), calibração por decil e odds ratios por desvio-padrão;
    (3) indicadores operacionais sobre o censo sintético declarado — ocupação,
    giro de leito, permanência implícita, espera e cancelamentos cirúrgicos,
    incluindo a relação não linear entre ocupação, espera e cancelamento.

Entradas
    - Arquivo 'dados/diabetes_internacoes.csv': base real do UCI baixada por
      'dados/baixar_dados.py' (101.766 internações, 21 colunas selecionadas).
    - Arquivo 'dados/censo_operacional_sintetico.csv': censo diário sintético
      gerado por 'dados/gerar_operacional_sintetico.py' (365 dias x
      6 especialidades, hospital fictício de 220 leitos).

Saídas
    - Quatro figuras em 'imagens/': '01_reinternacao_especialidade_idade.png',
      '02_modelo_roc_calibracao.png',
      '03_operacional_ocupacao_giro_espera_cancel.png' e
      '04_ocupacao_x_espera_cancelamento.png'.
    - Arquivo 'docs/resultados.json' com todos os indicadores numéricos,
      para consumo pelo relatório do projeto.
    - Resumos das três frentes impressos no terminal durante a execução.

Uso
    Executar 'python3 src/analise_hospital.py' a partir da raiz do projeto.
"""
import json, pathlib
import numpy as np, pandas as pd
import matplotlib
# Backend sem interface gráfica: as figuras são gravadas em arquivo, sem
# depender de display, o que permite rodar em servidor ou em automação.
matplotlib.use("Agg")
import matplotlib.pyplot as plt
# Caminhos derivados da posição deste arquivo, e não do diretório de
# trabalho, para a análise encontrar dados e gravar saídas sempre nos
# mesmos lugares.
RAIZ = pathlib.Path(__file__).resolve().parent.parent
IMG, DOCS = RAIZ/"imagens", RAIZ/"docs"
# Padrão visual único das figuras: resolução de publicação e remoção das
# bordas superior/direita, que não carregam informação.
plt.rcParams.update({"figure.dpi":130,"axes.spines.top":False,"axes.spines.right":False})
AZUL, VERDE, LARANJA, CINZA = "#1f6f8b","#2a9d8f","#e76f51","#8d99ae"
# Dicionário acumulador de resultados; cada frente grava a sua seção e o
# conjunto é serializado em 'docs/resultados.json' ao final.
R = {}

# ---------- 1) BASE REAL: internações diabetes (UCI) ----------
d = pd.read_csv(RAIZ/"dados/diabetes_internacoes.csv")
# Exclui óbitos/hospice do denominador de reinternação (quem morreu não reinterna)
# Códigos de disposição de alta da base: 11, 19, 20 e 21 são óbito; 13 e 14
# são transferência para hospice. Manter esses casos no denominador
# subestimaria a taxa de reinternação e misturaria desfechos concorrentes,
# por isso a população elegível é definida antes de qualquer taxa.
OBITO = [11,19,20,21]; HOSPICE = [13,14]
d["obito"] = d.discharge_disposition_id.isin(OBITO)
eleg = d[~d.discharge_disposition_id.isin(OBITO+HOSPICE)].copy()
# Desfecho binário: reinternação em menos de 30 dias, janela padrão de
# qualidade assistencial e de programas de penalidade por reinternação.
eleg["reint30"] = (eleg.readmitted=="<30").astype(int)
# Indicadores gerais: permanência sobre todas as internações, reinternação
# sobre os elegíveis e mortalidade sobre o total. Média e mediana de
# permanência são reportadas juntas porque a distribuição é assimétrica.
R["real"] = dict(
  internacoes=len(d), elegiveis_reinternacao=len(eleg),
  permanencia_media=round(d.time_in_hospital.mean(),2),
  permanencia_mediana=int(d.time_in_hospital.median()),
  reinternacao_30d_pct=round(100*eleg.reint30.mean(),2),
  mortalidade_pct=round(100*d.obito.mean(),2))
print("REAL:", R["real"])

# por especialidade (só n>=1000 e especialidade conhecida)
# O corte de volume mínimo evita ranquear especialidades por taxas instáveis
# de amostras pequenas; o código '?' da base indica especialidade ausente e
# fica fora da comparação, sem ser tratado como especialidade real.
esp = (eleg[eleg.medical_specialty!="?"].groupby("medical_specialty")
       .agg(n=("reint30","size"), reint=("reint30","mean"),
            los=("time_in_hospital","mean")).query("n>=1000")
       .sort_values("reint",ascending=False))
R["reint_por_especialidade"] = {k:dict(n=int(v.n),pct=round(100*v.reint,1),
    los=round(v.los,1)) for k,v in esp.iterrows()}
# por faixa etária
# Estratificação etária como leitura de case-mix: parte da diferença entre
# especialidades reflete a idade dos pacientes atendidos, e não desempenho.
idade = eleg.groupby("age").agg(n=("reint30","size"),reint=("reint30","mean"),
        los=("time_in_hospital","mean"))
R["reint_por_idade"] = {k:dict(n=int(v.n),pct=round(100*v.reint,1)) for k,v in idade.iterrows()}

# Painel com as duas estratificações lado a lado. No gráfico de
# especialidades, as oito maiores taxas em ordem crescente para leitura de
# barras horizontais, com a média geral como linha de referência.
fig,ax = plt.subplots(1,2,figsize=(11,4.2))
e = esp.head(8).iloc[::-1]
ax[0].barh(e.index,100*e.reint,color=AZUL)
ax[0].axvline(R["real"]["reinternacao_30d_pct"],color=LARANJA,ls="--",
              label=f"média {R['real']['reinternacao_30d_pct']}%")
ax[0].set_xlabel("Reinternação em 30 dias (%)"); ax[0].legend()
ax[0].set_title("Reinternação 30d por especialidade (real, UCI)")
ax[1].bar(idade.index,100*idade.reint,color=VERDE)
ax[1].set_ylabel("%"); ax[1].tick_params(axis="x",rotation=45)
ax[1].set_title("Reinternação 30d por faixa etária (real)")
plt.tight_layout(); plt.savefig(IMG/"01_reinternacao_especialidade_idade.png"); plt.close()

# permanência x reinternação: quem fica mais, reinterna mais? (confusão por gravidade)
# Associação descritiva por faixas de permanência. A leitura exige cautela:
# permanência longa concentra pacientes mais graves, portanto a associação
# não deve ser interpretada como efeito causal da permanência.
los = eleg.groupby(pd.cut(eleg.time_in_hospital,[0,2,4,6,9,14]))
R["reint_por_permanencia"] = {str(k):round(100*v,1) for k,v in los.reint30.mean().items()}

# ---------- 2) MODELO interpretável de risco (logística, IRLS próprio) ----------
# Regressão logística implementada diretamente (Newton/IRLS), sem depender
# de biblioteca de machine learning: os coeficientes, a penalização e a
# convergência ficam explícitos e auditáveis, e o modelo resultante é
# interpretável por odds ratios, requisito comum em contexto assistencial.
def logistica_irls(X,y,lam=1.0,iters=50):
    """Ajusta regressão logística com penalização L2 leve via Newton/IRLS.

    Parâmetros: matriz de desenho X já padronizada e com coluna de
    intercepto, vetor binário y, força de penalização lam e teto de
    iterações. A penalização L2 estabiliza os coeficientes diante de
    preditores correlacionados (por exemplo, contagens de utilização
    prévia) e não incide sobre o intercepto, para não enviesar o nível
    médio de risco. Cada iteração resolve o sistema de Newton com os pesos
    p(1-p) do IRLS, truncados inferiormente para evitar singularidade
    quando a probabilidade prevista satura. A parada ocorre quando o maior
    passo fica abaixo de 1e-8. Retorna o vetor de coeficientes.
    """
    beta = np.zeros(X.shape[1])
    for _ in range(iters):
        p = 1/(1+np.exp(-X@beta)); W = np.clip(p*(1-p),1e-6,None)
        g = X.T@(y-p) - lam*np.r_[0,beta[1:]]
        H = (X.T*W)@X + lam*np.diag(np.r_[0,np.ones(len(beta)-1)])
        passo = np.linalg.solve(H,g); beta += passo
        if np.max(np.abs(passo))<1e-8: break
    return beta
def auc(y,s):
    """Calcula a AUC da curva ROC pela estatística de Mann-Whitney.

    A AUC equivale à probabilidade de um caso positivo sorteado receber
    escore maior que um negativo sorteado, calculada aqui por postos com
    média nos empates, sem depender de biblioteca externa. Retorna valor
    entre 0 e 1, em que 0,5 corresponde a discriminação nula.
    """
    ordem=np.argsort(s); ranks=np.empty(len(s)); ranks[ordem]=np.arange(1,len(s)+1)
    # empates: média dos postos
    s_ord=s[ordem]
    i=0
    while i<len(s):
        j=i
        while j+1<len(s) and s_ord[j+1]==s_ord[i]: j+=1
        if j>i: ranks[ordem[i:j+1]]=ranks[ordem[i:j+1]].mean()
        i=j+1
    n1=y.sum(); n0=len(y)-n1
    return (ranks[y==1].sum()-n1*(n1+1)/2)/(n1*n0)

# Engenharia de variáveis a partir dos campos da base: idade aproximada pelo
# ponto médio da faixa, admissão de emergência, uso de insulina e mudança de
# medicação durante a internação. São preditores disponíveis no momento da
# alta, condição necessária para o escore ser utilizável na decisão de
# acompanhamento pós-alta.
m = eleg.copy()
m["idade_mid"] = m.age.str.extract(r"\[(\d+)-")[0].astype(float)+5
m["emergencia"] = (m.admission_type_id==1).astype(int)
m["insulina"] = (m.insulin!="No").astype(int)
m["mudou_medicacao"] = (m.change=="Ch").astype(int)
# Conjunto enxuto de preditores clínicos e de utilização prévia; o histórico
# de internações e emergências anteriores costuma ser o sinal mais forte de
# reinternação, e variáveis em excesso reduziriam a interpretabilidade.
feats = ["idade_mid","time_in_hospital","num_medications","number_diagnoses",
         "number_inpatient","number_emergency","emergencia","insulina","mudou_medicacao"]
# Partição treino/teste aleatória com semente fixa (70 mil casos de treino,
# restante para teste). Todas as métricas reportadas são do teste, fora da
# amostra de ajuste.
rng = np.random.default_rng(42); idx = rng.permutation(len(m))
treino, teste = m.iloc[idx[:70000]], m.iloc[idx[70000:]]
# Padronização com média e desvio do treino apenas, aplicada também ao
# teste: evita vazamento de informação e faz cada coeficiente representar o
# efeito de um desvio-padrão do preditor, comparável entre variáveis.
mu, sd = treino[feats].mean(), treino[feats].std()
def matriz(df):
    """Monta a matriz de desenho: intercepto + preditores padronizados.

    Usa média e desvio calculados no treino (mu, sd do escopo externo),
    de modo que treino e teste passem pela mesma transformação.
    """
    return np.c_[np.ones(len(df)),(df[feats]-mu)/sd]
beta = logistica_irls(matriz(treino),treino.reint30.values.astype(float))
score = 1/(1+np.exp(-matriz(teste)@beta)); y = teste.reint30.values
# ponto de corte: maior F1 no teste (documentado; em produção, fixar no treino)
# Varredura de limiares entre os percentis 50 e 98 do escore, faixa em que
# um programa de acompanhamento pós-alta operaria. Registrar a regra de
# escolha é parte do resultado: em operação, o corte deve ser fixado antes
# da avaliação, e não otimizado sobre o próprio conjunto avaliado.
cortes = np.quantile(score,np.linspace(.5,.98,49))
f1s = []
for c in cortes:
    pred = score>=c; tp=((pred==1)&(y==1)).sum(); fp=((pred==1)&(y==0)).sum(); fn=((pred==0)&(y==1)).sum()
    f1s.append(2*tp/max(2*tp+fp+fn,1))
c = cortes[int(np.argmax(f1s))]; pred = score>=c
# Matriz de confusão no corte escolhido, base de sensibilidade,
# especificidade e precisão reportadas.
tp,fp,fn,tn = [int(((pred==a)&(y==b)).sum()) for a,b in [(1,1),(1,0),(0,1),(0,0)]]
# calibração por decil
# Discriminação (AUC) não garante que a probabilidade prevista corresponda
# à frequência observada; a calibração por decil de risco confere essa
# correspondência, essencial se o escore for usado como probabilidade.
dec = pd.qcut(score,10,duplicates="drop")
calib = pd.DataFrame({"score":score,"y":y}).groupby(dec,observed=True).mean()
# Coeficientes e odds ratios por desvio-padrão: a leitura clínica do modelo,
# indicando quais fatores mais elevam ou reduzem o risco de reinternação.
R["modelo"] = dict(auc=round(float(auc(y,score)),3), corte=round(float(c),3),
  sensibilidade=round(tp/(tp+fn),3), especificidade=round(tn/(tn+fp),3),
  precisao=round(tp/max(tp+fp,1),3), matriz=dict(tp=tp,fp=fp,fn=fn,tn=tn),
  coeficientes={f:round(float(b),3) for f,b in zip(feats,beta[1:])},
  odds_ratio_por_dp={f:round(float(np.exp(b)),2) for f,b in zip(feats,beta[1:])})
print("MODELO:", {k:v for k,v in R["modelo"].items() if k!="coeficientes"})

# Painel de avaliação: curva ROC com a diagonal de referência e gráfico de
# calibração contra a reta de igualdade entre risco previsto e observado.
fig,ax = plt.subplots(1,2,figsize=(11,4.2))
# ROC
ths = np.quantile(score,np.linspace(0,1,200))
sens=[((score>=t)&(y==1)).sum()/max((y==1).sum(),1) for t in ths]
espc=[((score<t)&(y==0)).sum()/max((y==0).sum(),1) for t in ths]
ax[0].plot(1-np.array(espc),sens,color=AZUL,label=f"AUC={R['modelo']['auc']}")
ax[0].plot([0,1],[0,1],"--",color=CINZA); ax[0].legend()
ax[0].set_xlabel("1 - especificidade"); ax[0].set_ylabel("Sensibilidade")
ax[0].set_title("ROC — risco de reinternação (teste)")
ax[1].plot(100*calib.score,100*calib.y,"o-",color=VERDE)
ax[1].plot([0,25],[0,25],"--",color=CINZA)
ax[1].set_xlabel("Risco previsto médio no decil (%)")
ax[1].set_ylabel("Reinternação observada (%)")
ax[1].set_title("Calibração por decil de risco")
plt.tight_layout(); plt.savefig(IMG/"02_modelo_roc_calibracao.png"); plt.close()

# ---------- 3) OPERACIONAL SINTÉTICO: ocupação, giro, espera, cancelamentos ----------
# Indicadores clássicos de gestão de leitos sobre o censo diário sintético,
# agregados por especialidade e por mês com a mesma função, para garantir
# definição única dos indicadores nas duas visões.
censo = pd.read_csv(RAIZ/"dados/censo_operacional_sintetico.csv",parse_dates=["data"])
censo["mes"] = censo.data.dt.to_period("M").astype(str)
def indicadores(g):
    """Calcula os indicadores operacionais de um recorte do censo diário.

    Definições: ocupação como paciente-dia sobre leito-dia do período;
    giro como saídas por leito normalizadas para um mês de 30,44 dias;
    permanência implícita como paciente-dia por saída; espera média
    ponderada pelo volume de entradas (dias com mais demanda pesam mais);
    e cancelamento como percentual das cirurgias agendadas. A função
    atende tanto ao recorte de uma especialidade quanto ao hospital
    inteiro, ajustando o denominador de leitos conforme o recorte.
    """
    dias = g.data.nunique()
    return pd.Series(dict(
      ocupacao_pct=100*g.paciente_dia.sum()/(g.leitos.iloc[0]*dias) if g.especialidade.nunique()==1
                   else 100*g.paciente_dia.sum()/g.groupby("data").leitos.sum().sum(),
      giro_leito_mes=g.saidas.sum()/(g.leitos.iloc[0] if g.especialidade.nunique()==1 else 220)/(dias/30.44),
      permanencia_implicita=g.paciente_dia.sum()/max(g.saidas.sum(),1),
      espera_min=np.average(g.espera_media_min,weights=g.entradas+1),
      cancelamento_pct=100*g.cirurgias_canceladas.sum()/max(g.cirurgias_agendadas.sum(),1)))
por_esp = censo.groupby("especialidade").apply(indicadores)
por_mes = censo.groupby("mes").apply(indicadores)
# Além da tabela por especialidade, registram-se os meses de pico de
# ocupação e de cancelamento: é neles que o gargalo plantado (inverno)
# deve aparecer, servindo de conferência do cenário.
R["operacional_sintetico"] = {
  "por_especialidade":{k:{kk:round(float(vv),2) for kk,vv in v.items()} for k,v in por_esp.iterrows()},
  "ocupacao_pico_mes":por_mes.ocupacao_pct.idxmax(),
  "ocupacao_pico_pct":round(float(por_mes.ocupacao_pct.max()),1),
  "cancelamento_pico_mes":por_mes.cancelamento_pct.idxmax(),
  "cancelamento_pico_pct":round(float(por_mes.cancelamento_pct.max()),1)}
print(por_esp.round(2)); print(por_mes.round(2))

# Painel operacional em quatro leituras: trajetória da ocupação por
# especialidade (média móvel de 14 dias para reduzir o ruído diário, com a
# linha de alerta de 85%), giro mensal por especialidade e séries mensais
# de espera e cancelamento do hospital.
fig,ax = plt.subplots(2,2,figsize=(12,8))
for esp_nome,g in censo.groupby("especialidade"):
    s = g.set_index("data").leitos_ocupados/g.leitos.iloc[0]*100
    ax[0,0].plot(s.rolling(14).mean(),label=esp_nome,lw=1.4)
ax[0,0].axhline(85,color=LARANJA,ls="--",label="85% (alerta)")
ax[0,0].set_ylabel("Ocupação % (média 14d)"); ax[0,0].legend(fontsize=7,ncol=2)
ax[0,0].set_title("Ocupação por especialidade (sintético)")
ax[0,1].bar(por_esp.index,por_esp.giro_leito_mes,color=AZUL)
ax[0,1].set_ylabel("Saídas/leito/mês"); ax[0,1].tick_params(axis="x",rotation=30)
ax[0,1].set_title("Giro de leito mensal (sintético)")
ax[1,0].plot(por_mes.index,por_mes.espera_min,"o-",color=LARANJA,label="Espera média (min)")
ax[1,0].tick_params(axis="x",rotation=45); ax[1,0].legend()
ax[1,0].set_title("Tempo de espera mensal (sintético)")
ax[1,1].bar(por_mes.index,por_mes.cancelamento_pct,color=VERDE)
ax[1,1].tick_params(axis="x",rotation=45); ax[1,1].set_ylabel("% cirurgias canceladas")
ax[1,1].set_title("Cancelamentos cirúrgicos (sintético)")
plt.tight_layout(); plt.savefig(IMG/"03_operacional_ocupacao_giro_espera_cancel.png"); plt.close()

# dispersão ocupação x espera: a relação é não linear, com aceleração da
# espera e dos cancelamentos quando a ocupação ultrapassa a faixa de 85%,
# comportamento típico de sistema de filas próximo da saturação. Cada ponto
# é um dia do hospital inteiro.
dia = censo.groupby("data").agg(occ=("paciente_dia","sum"),leitos=("leitos","sum"),
        espera=("espera_media_min","mean"),canc=("cirurgias_canceladas","sum"),
        agend=("cirurgias_agendadas","sum"))
dia["occ_pct"]=100*dia.occ/dia.leitos; dia["canc_pct"]=100*dia.canc/dia.agend
fig,ax = plt.subplots(1,2,figsize=(11,4.2))
ax[0].scatter(dia.occ_pct,dia.espera,s=8,alpha=.5,color=AZUL)
ax[0].axvline(85,color=LARANJA,ls="--"); ax[0].set_xlabel("Ocupação do hospital (%)")
ax[0].set_ylabel("Espera média (min)"); ax[0].set_title("Espera explode após ~85% (sintético)")
ax[1].scatter(dia.occ_pct,dia.canc_pct,s=8,alpha=.5,color=VERDE)
ax[1].axvline(85,color=LARANJA,ls="--"); ax[1].set_xlabel("Ocupação (%)")
ax[1].set_ylabel("Cancelamentos (%)"); ax[1].set_title("Cancelamento x ocupação (sintético)")
plt.tight_layout(); plt.savefig(IMG/"04_ocupacao_x_espera_cancelamento.png"); plt.close()
# Correlação diária entre ocupação e espera como resumo numérico da
# associação exibida na dispersão.
R["correlacao_ocupacao_espera"] = round(float(dia.occ_pct.corr(dia.espera)),3)

# Persistência dos indicadores em JSON legível (sem escapar acentos).
json.dump(R,open(DOCS/"resultados.json","w"),ensure_ascii=False,indent=1)
print("OK -> imagens/ + docs/resultados.json")
