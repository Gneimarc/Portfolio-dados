# Projeto 3 — Indústria: qualidade e controle estatístico de processo (CEP)

**Pergunta de negócio:** o processo está sob controle estatístico? Ele é
capaz de atender à especificação (Cp/Cpk)? Quais defeitos atacar primeiro?
E o sistema de medição é confiável o bastante para responder a isso?

Este projeto junta as duas pontas da experiência do Glaube: estatística
aplicada e metrologia/qualidade (pós em Metrologia e Qualidade e em Gestão
da Qualidade e Auditoria, consultoria técnica na SIVS em 2025).

## Dados — o que é real e o que é simulado (leia antes dos números)

| Parte | Fonte | Natureza |
|---|---|---|
| Pareto de defeitos | **Steel Plates Faults**, UCI Machine Learning Repository — 1.941 chapas de aço, 7 tipos de defeito | **Real**, pública |
| Cartas X-barra/R, Nelson, Cp/Cpk | Script `dados/gerar_processo_sintetico.py` (semente 42): usinagem de eixo Ø25,00 mm, espec. 24,90–25,10, 40 subgrupos de n=5, deslocamento de média de +0,03 mm plantado após o subgrupo 25 | **Simulado**, declarado |
| Gage R&R | Mesmo script: 10 peças × 3 operadores × 3 repetições, variâncias plantadas conhecidas | **Simulado**, declarado |

Por que misturar? Bases públicas de defeitos existem (UCI), mas séries
temporais de processo com subgrupos racionais quase nunca são públicas —
fábrica não publica carta de controle. Simular com causa especial plantada
é a forma honesta de estudar a detecção: sabemos a verdade e conferimos se
o método a encontra. Nenhum número simulado é apresentado como real.

## Resultados

### 1) Pareto de defeitos (real, n=1.941 chapas)
`imagens/01_pareto_defeitos.png`

| Defeito | Chapas | % | % acumulado |
|---|---:|---:|---:|
| Outros defeitos | 673 | 34,7% | 34,7% |
| Protuberâncias (Bumps) | 402 | 20,7% | 55,4% |
| Arranhão K | 391 | 20,1% | 75,5% |
| Arranhão Z | 190 | 9,8% | 85,3% |
| Pastry (massa) | 158 | 8,1% | 93,5% |
| Manchas | 72 | 3,7% | 97,2% |
| Sujeira | 55 | 2,8% | 100% |

Leitura: três categorias concentram 75,5% das chapas defeituosas — mas a
maior é "Outros", o que é um alerta de classificação: antes de atacar,
vale abrir essa categoria, porque Pareto com "outros" gigante esconde a
causa. Protuberâncias + arranhões apontam para manuseio/contato mecânico
na linha (hipótese a confirmar no chão de fábrica, ver Ishikawa em docs/).

### 2) Cartas X-barra e R (simulado)
`imagens/02_cartas_xbarra_r.png` — limites da **Fase I** calculados só com
os 25 primeiros subgrupos (processo estável): linha central 24,9991 mm,
LIC 24,9778, LSC 25,0204 (A2=0,577 para n=5); carta R: R-barra 0,0369 mm,
LSC 0,0781 (D4=2,115). Sigma dentro do subgrupo = R-barra/d2 = 0,0159 mm.

A carta R fica estável o tempo todo (a variabilidade de curto prazo não
mudou); a X-barra denuncia o deslocamento de média a partir do subgrupo 26.

### 3) Regras de Nelson aplicadas
- **Regra 1** (ponto além de 3σ): subgrupos 26, 28, 30, 32–34, 36–40.
- **Regra 2** (9 pontos seguidos do mesmo lado da linha central): dispara
  no subgrupo 32 e segue até o 40.
- **Regra 5** (2 de 3 pontos na zona A, mesmo lado): dispara já no 27.
- **Regra 3** (6 em tendência): não dispara — o problema é degrau, não deriva.

Lição: a regra 5 avisa primeiro (subgrupo 27), a regra 1 confirma, a
regra 2 consolida. Quem olha só "ponto fora do limite" detecta tarde.

### 4) Capacidade Cp/Cpk (simulado)
`imagens/03_capacidade_cp_cpk.png`, especificação 24,90–25,10 mm.

| Fase | Média | Cp | Cpk | ppm esperado |
|---|---:|---:|---:|---:|
| Estável (sub. 1–25) | 24,9991 | 2,10 | 2,08 | ≈0 |
| Após deslocamento (sub. 26–40) | 25,0299 | 2,10 | 1,47 | 5,1 |

O Cp não muda (a dispersão é a mesma); o **Cpk cai de 2,08 para 1,47**
porque o processo descentralizou. É a diferença clássica: Cp mede
potencial, Cpk mede o que o cliente recebe. Mesmo deslocado, Cpk 1,47
ainda passa no critério usual de 1,33 — capacidade boa não dispensa
controle: sem a carta, o deslocamento continuaria crescendo.

### 5) Gage R&R — o sistema de medição (simulado)
`imagens/04_gage_rr.png`, método ANOVA (10×3×3).

- σ repetibilidade = 0,0103 mm; σ reprodutibilidade = 0,0094 mm;
  σ GRR = 0,0139 mm; σ peça a peça = 0,0299 mm.
- **%GRR = 42,2%** da variação total e **41,8% da tolerância**; **ndc = 3,0**.

Pelo critério AIAG (%GRR <10% aceitável, 10–30% condicional, >30%
inaceitável; ndc ≥5), **este sistema de medição não é aceitável**: quase
metade do que vemos é ruído do instrumento/operador. Antes de confiar em
Cp/Cpk fino, é preciso melhorar a medição (fixação, resolução, treinamento).
É exatamente o tipo de conclusão que um físico/metrologista agrega numa
equipe de qualidade — e que analista só de dashboard não costuma trazer.

## Método em uma página
1. Pareto para priorizar defeitos (dados reais UCI).
2. Subgrupos racionais n=5, Fase I com processo estável, limites por
   constantes A2/D3/D4/d2 (Montgomery).
3. Regras de Nelson 1, 2, 3 e 5 sobre a carta X-barra.
4. Cp/Cpk com sigma dentro do subgrupo (R-barra/d2), ppm pela normal.
5. Gage R&R por ANOVA, componentes de variância, %GRR, %tolerância, ndc.
6. SQL de monitoramento por turno/linha/produto em `sql/`.

## Limitações
- Cartas/Cp/Cpk/GRR usam dados simulados com parâmetros plantados; servem
  para validar método, não descrevem fábrica real.
- Cp/Cpk supõem normalidade e processo sob controle; fora de controle,
  Cpk é fotografia, não previsão.
- A base UCI não traz causa-raiz nem ordem temporal; o Ishikawa é hipótese
  estruturada, não conclusão.
- Gage R&R ANOVA sem interação significativa tratada à parte; estudo real
  exige peças que representem a variação do processo.

## Como reproduzir
```bash
cd 03-industria-qualidade-cep
python3 dados/baixar_dados.py            # base real UCI (1.941 linhas)
python3 dados/gerar_processo_sintetico.py # processo + Gage R&R simulados
python3 src/analise_cep.py                # gráficos + docs/resultados.json
```
Dependências: pandas, numpy, scipy, matplotlib.

## Estrutura
```
03-industria-qualidade-cep/
├── README.md
├── dados/   baixar_dados.py, gerar_processo_sintetico.py, CSVs
├── src/     analise_cep.py (comentado)
├── sql/     01_monitoramento_qualidade.sql
├── imagens/ 01_pareto, 02_cartas, 03_capacidade, 04_gage_rr
└── docs/    resultados.json, glossario_e_erros.md,
             ishikawa_e_roteiro.md, github_linkedin_entrevista.md
```
