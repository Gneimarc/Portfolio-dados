# Projeto 6 — BI/e-commerce: ruptura de estoque e estoque morto

**Autor:** Glaube Neimar Carneiro — físico e analista de dados, Curitiba/PR
(ex-PUCPR; metrologia na SIVS, 2025).

**Pergunta central:** o que o lojista precisa fazer *esta semana* — repor,
promover, liquidar ou parar de comprar — antes de descobrir a ruptura pelo
anúncio pausado e o estoque morto pelo caixa vazio?

Ferramenta funcional em Python (CLI + app Streamlit + SQL equivalente) que,
a partir de vendas e estoque por SKU, calcula giro, cobertura em dias, ponto
de reposição, risco de ruptura, estoque morto e capital imobilizado, e
entrega uma **lista de ações priorizadas com impacto estimado em R$**, mais
um relatório de alertas em HTML (simulação do e-mail de segunda de manhã).

> **Resultado principal na loja-modelo** (vendedor real anonimizado da Olist,
> fotografia de 31/08/2018; estoque/custo simulados e declarados, ver abaixo):
> capital imobilizado de **R$ 19.163,29**, dos quais **R$ 5.195,97 (27,1%) em
> 24 SKUs mortos** (180+ dias sem venda) e **34,4% mortos/parados** somados.
> Liquidar o morto a 40% de desconto recuperaria até **R$ 5.342,16** de caixa.
> No outro extremo, **37 SKUs estão abaixo do ponto de reposição** (7 com
> severidade alta), com **R$ 518,06 de margem esperada em risco** se a compra
> não sair agora. Os dois problemas coexistem na mesma loja: é a assinatura
> clássica de compra sem regra — sobra onde não gira, falta onde gira.

![Cobertura x demanda por SKU](imagens/01_cobertura_x_demanda.png)

## 1) A dor, com fontes

Quem opera loja virtual conhece as duas cenas. **Cena 1:** o produto que mais
vende zera no sábado; o anúncio pausa (ou pior, continua vendendo o que não
existe e gera cancelamento), a posição no marketplace cai e a reposição leva
semanas. **Cena 2:** o painel mostra faturamento bom, o depósito está cheio —
e falta dinheiro para a próxima compra, porque parte do caixa virou mercadoria
que não gira há meses. Nos dois casos, o lojista descobre tarde: a ruptura
quando já acabou, o estoque morto quando o dinheiro já ficou preso.

Não é impressão: é o maior vazamento medido do varejo.

- A **IHL Group** chama a soma de ruptura + excesso de estoque de *inventory
  distortion* e estima o custo global em **US$ 1,73 trilhão/ano, 6,5% das
  vendas do varejo** (edição 2025), com prateleiras vazias como maior causa
  isolada (US$ 690,9 bilhões). A edição 2026 projeta US$ 1,7 trilhão (6,2%),
  com a ruptura respondendo por 65,6% do total.
  Fontes: https://www.board.com/resources/fixing-inventory-distortion e
  https://www.ihlservices.com/news/ihl-research-findings/
- O estudo clássico de **Gruen, Corsten & Bharadwaj (2002)**, com 71 mil
  consumidores em 29 países, achou taxa média de ruptura de **8,3%** e perda
  de cerca de **4% das vendas**; boa parte dos clientes compra em outra loja
  ou troca de marca. É dado de prateleira física de 2002 — vale como ordem de
  grandeza histórica, não como meta para catálogo online.
  Fonte: https://www.connectbooks.com/blog-posts/the-true-cost-of-stockouts
- No Brasil, o material do **Sebrae** sobre gestão de estoque para pequenas
  empresas cita ruptura de **8% a 10% no varejo**, mesmo com recursos de
  gestão, e aponta as causas de sempre: demora na reposição, compra que
  ignora o prazo do fornecedor e fornecedor que descumpre o prazo.
  Fonte: https://ecomsmart.com.br/controle-de-estoque/
- Um estudo da **Katana com 375 marcas** (EUA, 2025–2026, valores *modelados*
  a partir da velocidade de venda pré-ruptura, não contábeis) estimou perda
  anual mediana de **~US$ 21 mil por marca** com falta de estoque — e os 10%
  mais afetados perdendo mais de US$ 268 mil. Detalhe incômodo: todas já
  usavam software de gestão de estoque. Ter sistema não basta; falta a regra
  de decisão e o alerta a tempo.
  Fonte: https://ecommercefastlane.com/pt/katana-375-brand-study/
- Do lado do excesso: estoque parado é **capital imobilizado** que ainda gera
  custo de armazenagem, risco de obsolescência e desconto forçado no futuro —
  e o custo real vai além do preço de compra (capital, espaço, seguro, perdas
  e horas da equipe). A recomendação prática é separar o estoque por idade
  (dias sem giro) e multiplicar pelo **custo**, não pelo preço de venda.
  Fontes: https://www.loggi.com/conteudos/e-commerce/estoque-parado/ ,
  https://www.bagy.com.br/blog/estoque-inativo/ e
  https://yasaf.com.br/blog/estoque-parado-consome-caixa/
- E a conta da ruptura por dia é simples de montar e fácil de errar: demanda
  diária × dias zerado × **margem** (não preço). Medir a demanda *durante* a
  ruptura subestima a perda, porque com saldo zero a venda é zero.
  Fonte: https://ryzoseller.com.br/guias/custo-ruptura-estoque-por-dia-calcular-vendas-perdidas-vendedor-marketplace

**Tradução para a PME brasileira:** o ERP/plataforma mostra saldo e
faturamento; quase nenhum entrega, por SKU, "reponha 11 unidades disto,
liquide aquilo, pare de comprar aquilo outro — nesta ordem, por este valor".
É essa camada de decisão que este projeto implementa.

## 2) Dados — o que é real, o que é simulado (leia antes dos números)

**Real (Olist Brazilian E-Commerce Public Dataset, reaproveitado do
Projeto 01):** a loja-modelo é um vendedor real anonimizado de
móveis/decoração, com **154 SKUs** no catálogo, **1.428 itens vendidos** até
31/08/2018 e **884 itens / R$ 93.625,16 de receita nos 180 dias** anteriores
à fotografia. Por SKU são reais: vendas em 30/90/180 dias, data da última
venda, preço médio praticado, categoria e o desvio-padrão da demanda diária.

**Simulado e declarado (semente 42, reproduzível):** a Olist não publica
estoque, custo nem prazo de fornecedor do vendedor. Essas quatro colunas —
`estoque_atual`, `estoque_em_transito`, `custo_unitario` (margem bruta
sorteada entre 35% e 50%) e `lead_time_dias` (móveis: 14–28 dias) — são
geradas por `dados/gerar_entrada.py` com um modelo simples e sem ajuste fino:
cobertura-alvo lognormal (mediana 35 dias) para SKU ativo e sobra residual
Poisson(4) para quem não vende há 180+ dias. **Nenhum número de estoque é
apresentado como real.** Num cliente de verdade, essas colunas vêm da
exportação do ERP e o restante do pipeline não muda — o app Streamlit aceita
o CSV do lojista no mesmo formato.

Consequência honesta: os valores em R$ são da escala desta loja (uma PME de
~R$ 15 mil/mês de receita no período) e do snapshot simulado. O que se
demonstra é o **método** e a **ordem de grandeza relativa** (27% do capital
morto, por exemplo), não uma auditoria daquele vendedor.

## 3) Como funciona

Por SKU (`src/ferramenta.py`, comentado):

| Métrica | Fórmula | Para quê |
|---|---|---|
| Demanda/dia | vendas_180d / 180 | velocidade de giro (ver validação: recência piorou) |
| Cobertura (dias) | estoque / demanda_dia | em quantos dias acaba, no ritmo atual |
| Giro anual | demanda_dia × 365 / estoque | quantas vezes o estoque se renova/ano |
| Estoque de segurança | z × σ_demanda × √lead_time | colchão p/ variação da demanda no prazo |
| Ponto de reposição | demanda × lead_time + estoque de segurança | saldo que dispara a compra |
| Risco de ruptura | P(demanda no lead time > estoque + trânsito), aprox. Normal | probabilidade de faltar antes de chegar |
| Capital imobilizado | estoque × custo unitário | dinheiro preso, a custo |
| Classe | morto ≥180d sem venda · parado 90–179d · excesso cobertura >180d | idade do estoque |
| Curva ABC | receita 180d acumulada (A até 80%, B até 95%) | onde proteger e onde não gastar atenção |

Decisões de método que importam:

- **Nível de serviço por curva:** A protege 95%, B 90%, C 85%. Proteger tudo
  a 99% é como o capital morre; proteger o curva A a 85% é como a ruptura
  acontece justamente no que paga a loja.
- **Cauda longa não entra na regra de cobertura:** SKU curva C (76 dos 154,
  somando só 76 dos 884 itens) é monitorado por dias sem venda, não por
  cobertura — cobertura de quem vende 1 unidade por semestre é ruído, e
  repor cauda sem giro recente é exatamente como o estoque morto nasce.
  REPOR exige ainda ≥2 vendas em 90 dias.
- **Aceleração vira flag, não média:** `tendencia_alta` marca quem vendeu
  nos últimos 30 dias a mais que o dobro do ritmo de 180 dias (2 SKUs na
  fotografia), sem contaminar a estimativa de demanda.

### Ações priorizadas e impacto estimado

Ação primária exclusiva, nesta ordem: **REPOR_JA → LIQUIDAR → PROMOVER →
PAUSAR_COMPRA → MONITORAR**, ordenada por impacto × urgência.

- **REPOR_JA** (estoque + trânsito ≤ ponto de reposição): impacto = falta
  esperada no lead time (função de perda da Normal,
  E[max(0, demanda − estoque)]) × margem unitária — a margem que se espera
  perder se a compra não sair agora. Vem com quantidade sugerida para voltar
  a (lead_time + 30) dias de cobertura e severidade (alta = risco ≥30% ou
  cobertura < lead time).
- **LIQUIDAR** (morto): impacto = estoque × preço × 0,60 — caixa que volta
  vendendo tudo a 40% de desconto (parâmetro ajustável).
- **PROMOVER** (cobertura >90 dias girando, ou parado): impacto = capital
  excedente acima de 60 dias de cobertura, a custo — o caixa preso que a
  promoção precisa liberar.
- **PAUSAR_COMPRA** (cobertura >60 dias): impacto = custo de carregamento
  anual do excedente (taxa padrão 24% a.a.: capital + armazenagem +
  obsolescência) — o que se economiza não comprando.

Impacto é **estimativa para priorizar**, não valor contábil — cada ação usa
uma definição declarada acima, e misturar as definições numa soma única seria
desonesto; por isso os totais são reportados por ação.

![Top 15 ações](imagens/03_top_acoes_impacto.png)
![Capital por classe](imagens/02_capital_por_classe.png)
![Curva ABC](imagens/04_curva_abc.png)

## 4) Resultados medidos na loja-modelo

Fotografia de 31/08/2018 (`dados/resultados.json`, gerado pelo CLI):

| Indicador | Valor |
|---|---|
| SKUs no catálogo / ativos em 180d | 154 / 129 |
| Capital imobilizado total (a custo) | R$ 19.163,29 |
| Capital morto (24 SKUs, 180+d sem venda) | R$ 5.195,97 (27,1% do total) |
| Capital morto + parado/excesso | 34,4% do total |
| Custo de carregamento (24% a.a.) | R$ 4.599,19/ano |
| LIQUIDAR: 24 SKUs | até R$ 5.342,16 de caixa a 40% off |
| REPOR_JA: 37 SKUs (7 severidade alta) | R$ 518,06 de margem esperada em risco |
| PROMOVER: 5 SKUs | R$ 706,53 de capital excedente |
| PAUSAR_COMPRA: 12 SKUs | R$ 202,98/ano de carregamento evitável |
| MONITORAR | 76 SKUs (a cauda longa, de propósito) |

Leitura de negócio: o maior dinheiro não está na ruptura desta loja — está
no morto. Um quarto do capital está em 24 SKUs que não vendem há mais de
seis meses; liquidar tudo, mesmo a 40% de desconto, devolve mais caixa do
que o custo de aquisição desse estoque (R$ 5.342,16 contra R$ 5.195,97 a
custo), porque a margem original absorve o desconto. Ao mesmo tempo, o SKU
de maior risco (estoque 2, cobertura de 10 dias, lead time maior que a
cobertura, risco de ruptura de 70%) é justamente um item de R$ 238,26 da
curva A: a sugestão é repor 11 unidades agora, com R$ 152,96 de margem
esperada em risco só nele. Sobra e falta ao mesmo tempo, nos lugares
errados — o diagnóstico que nenhum relatório de saldo mostra.

**Sensibilidade** (mesma entrada, parâmetros variados): nível de serviço de
90% → 28 SKUs em REPOR_JA; 98% → 39 (a margem em risco quase não muda:
R$ 498,04 → R$ 519,15 — o risco está concentrado em poucos SKUs, e é neles
que a severidade alta aponta). Liquidação a 60% off ainda recupera
R$ 3.561,44. Carregamento a 36% a.a. eleva o custo de segurar o estoque
para R$ 6.898,78/ano — quase metade do valor do estoque morto, todo ano.

### Validação em dados reais (holdout temporal)

`src/validacao.py` testa as duas premissas que sustentam as regras, só com
vendas reais da loja (corte em 02/06/2018, previsão dos 90 dias seguintes):

1. **A estimativa de demanda prevê?** Média de 180 dias previu 319,0
   unidades contra 352 reais (MAE 2,67/SKU, viés −0,28). A alternativa
   "ponderar recência" (0,5/0,3/0,2) previu 492,2 — viés de +40% no total,
   MAE 3,00. **Foi rejeitada pelos dados** e a ferramenta usa a média de
   180 dias. (Numa loja com sazonalidade forte, isso deve ser retestado —
   ver limitações.)
2. **SKU parado volta a vender sozinho?** Dos 30 SKUs há 90+ dias sem venda
   no corte, **83,3% não venderam nada nos 90 dias seguintes**; dos 19 há
   180+ dias, **89,5% não voltaram**. Esperar é a decisão errada na imensa
   maioria dos casos: promover/liquidar cedo é o que libera o caixa.

## 5) Como rodar

```bash
pip install -r requirements.txt

# 1) (opcional) regenerar a entrada a partir da Olist do Projeto 01
python dados/gerar_entrada.py

# 2) CLI: gera dados/acoes_priorizadas.csv, dados/alertas.csv,
#    dados/resultados.json e relatorio_alertas.html
python src/ferramenta.py
python src/ferramenta.py --nivel-servico 0.98 --taxa-carregamento 0.30

# 3) validação em holdout + gráficos
python src/validacao.py
python src/gerar_graficos.py

# 4) painel do lojista (aceita CSV do próprio ERP)
streamlit run app_streamlit.py

# 5) testes (regras + equivalência SQL x Python)
python -m pytest tests/ -q
```

O **alerta simulado** é `relatorio_alertas.html`: HTML standalone, sem
assets externos, com KPIs e o top 25 de ações — pronto para anexar num
e-mail. Em produção, ele iria toda segunda de manhã (agendador + SMTP ou
API de mensageria), idealmente só com o que mudou desde a semana anterior.

O **SQL equivalente** está em `sql/01_regras_estoque.sql` (CTEs + CASE,
dialeto SQLite testado; porta para PostgreSQL/MySQL com ajustes mínimos).
`tests/test_sql_equivalente.py` prova que SQL e Python classificam os 154
SKUs da mesma forma. A única parte que fica no Python é o impacto de
REPOR_JA e o risco de ruptura, que exigiriam uma UDF de CDF Normal no banco.

### Estrutura

```
06-ecommerce-ruptura-estoque-morto/
├── README.md                  <- este arquivo
├── app_streamlit.py           <- painel do lojista
├── relatorio_alertas.html     <- alerta simulado (gerado)
├── requirements.txt
├── dados/
│   ├── gerar_entrada.py       <- real (Olist) + simulado declarado, semente 42
│   ├── entrada_skus.csv       <- tabela de entrada por SKU
│   ├── acoes_priorizadas.csv  <- saída completa, ordenada por prioridade
│   ├── alertas.csv            <- só quem exige ação
│   ├── resultados.json        <- KPIs da fotografia
│   └── validacao.json         <- holdout temporal
├── src/
│   ├── ferramenta.py          <- motor de regras + CLI + HTML de alertas
│   ├── validacao.py           <- previsão de demanda e flag de parado/morto
│   └── gerar_graficos.py      <- imagens/01..04
├── sql/01_regras_estoque.sql   <- mesmas regras em SQL
├── tests/                     <- regras e equivalência SQL x Python (7 testes)
├── imagens/                   <- gráficos gerados por código
└── docs/github_linkedin_entrevista.md
```

## 6) Limitações (o que isto não faz)

- **Estoque/custo/lead time são simulados** nesta demonstração (a Olist não
  os publica). Os R$ absolutos dependem do snapshot sorteado; com dados do
  ERP, os mesmos cálculos viram números do cliente. A validação de demanda e
  do flag de morto, porém, é 100% em vendas reais.
- **Demanda = média de 180 dias, sem sazonalidade nem tendência.** Validado
  nesta loja e neste período; categoria sazonal (presentes no Natal, por
  exemplo) pede fator sazonal ou janela equivalente do ano anterior, e SKU
  novo (sem histórico) pede regra própria (curva de adoção / produto análogo).
- **Aproximação Normal para demanda intermitente** é uma simplificação: para
  SKU de giro muito baixo, Poisson/negativa binomial ou Croston seriam mais
  fiéis. Mitigação atual: cauda longa fora da regra de cobertura e piso
  Poisson no desvio. O risco reportado deve ser lido como ordenação de
  prioridade, não como probabilidade calibrada ao ponto percentual.
- **Impacto não inclui** perda de posição/ranking no marketplace, custo de
  mídia desperdiçada, cancelamentos por saldo fantasma nem devoluções — a
  literatura citada mostra que o custo total da ruptura é maior que a margem
  perdida; aqui ele é deliberadamente conservador.
- **Sem restrições de compra reais:** lote mínimo do fornecedor, desconto por
  volume, capital de giro disponível e espaço físico não entram na quantidade
  sugerida. Numa implantação, a lista de reposição passaria por essas
  restrições antes de virar pedido.
- **Uma loja, um período.** Os limiares (90/180 dias, cobertura 60/90) são
  parâmetros com padrão razoável para móveis/decoração; giro rápido
  (cosmético, alimento) pede limiares bem menores. Tudo é parâmetro, nada é
  constante escondida.
