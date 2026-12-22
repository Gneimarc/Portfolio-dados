# Projeto 10 — Laboratórios/metrologia: calculadora de incerteza + decisão de conformidade

**Autor:** Glaube Neimar Carneiro — físico, pós-graduação em Metrologia e
Qualidade, Consultor Técnico na SIVS (2025), Curitiba/PR. Este é o projeto
do diferencial dele: a ferramenta que um técnico/analista de laboratório de
calibração usaria na bancada, não só um estudo sobre dados passados (esse é
o Projeto 5, do qual este reaproveita o método GUM/Monte Carlo/banda de
guarda e o transforma em instrumento de trabalho interativo).

## A dor (com fontes)

Quem calibra vive duas dores ligadas:

1. **Calcular incerteza em planilha manual é lento e propenso a erro.**
   O cálculo segue o GUM — identificar componentes Tipo A e B, converter
   cada um em incerteza-padrão, combinar em quadratura e expandir por k —
   e, feito numa planilha que o técnico atualiza a cada serviço, "as
   oportunidades de erro se multiplicam: um valor errado copiado de um
   certificado, uma fórmula quebrada por uma edição inadvertida de célula,
   ou um componente omitido porque o técnico esqueceu de incluí-lo"; um
   avaliador que desconfia do valor pede o orçamento, e se a incerteza
   declarada estiver subestimada, "todo certificado emitido com ela é
   não-conforme" ([QuantumCals — por que o LIMS deve calcular e guardar a
   incerteza automaticamente](https://www.quantumcals.com/blogs/measurement-uncertainty-calibration-lims-automatic-calculation)).
   O método de referência é o *Guide to the expression of uncertainty in
   measurement* (GUM, JCGM 100:2008): modelo de medição, Tipo A por
   estatística de leituras repetidas (u = s/√n), Tipo B por certificados e
   especificações (u = U/k; limites ±a retangulares, u = a/√3), combinação
   em quadratura com coeficientes de sensibilidade, graus de liberdade
   efetivos de Welch–Satterthwaite e U = k·uc
   ([resumo do arcabouço GUM](https://www.huntsvilleengineers.com/math/measurement-uncertainty-gum-framework);
   [guia passo a passo do orçamento](https://qmstools.flow360.tech/guides/measurement-uncertainty/)).
2. **Decidir "aprovado/reprovado" perto do limite sem regra documentada
   gera retrabalho e risco em auditoria.** A ISO/IEC 17025:2017 exige que,
   havendo declaração de conformidade, a regra de decisão seja definida e
   acordada com o cliente antes do trabalho (§7.1.3), documentada levando
   em conta o risco de falsa aceitação/rejeição (§7.8.6.1) e identificada
   no relatório (§7.8.6.2)
   ([síntese das cláusulas 7.1.3/7.8.6](http://www.pjlabs.com/downloads/webinar_slides/5.22.18_Statements-Conformity.pdf);
   [regras de decisão e bandas de guarda sob a 17025](https://www.peptidesinfo.uk/articles/decision-rules-and-guard-bands-for-conformity-statements)).
   A ILAC-G8:09/2019 detalha as três regras usuais (§4.2): **aceitação
   simples** (w=0, risco compartilhado — no limite, o risco de errar chega
   a 50%), **binária com banda de guarda** w=U (risco do consumidor
   ≤ ~2,5% no limite de aceitação) e **não-binária com banda de guarda**
   (aprovado/reprovado condicional na zona entre MPE−U e MPE+U)
   ([as três regras da ILAC-G8](https://doc.calserver.com/v2/en/handbuch/kalibrierungen/entscheidungsregel/);
   [aceitação simples × banda de guarda e TUR](https://www.calibraworks.com/guides/decision-rules-and-guard-banding);
   [documento de regras de decisão de laboratório segundo a ILAC-G8](https://etos.net.pl/wp-content/uploads/2025/01/Statement-of-compliance.pdf)).
   Sem a regra escrita, dois técnicos decidem diferente o mesmo ponto —
   e é exatamente o ponto perto do limite que o cliente contesta.

## A solução

Calculadora em **Python + Streamlit** (`app_streamlit.py`) sobre um núcleo
testável (`src/incerteza.py`), sem lógica escondida na interface:

- **Entradas do técnico:** leituras repetidas (erros), fontes Tipo B
  (certificado do padrão U/k, resolução, temperatura, paralelismo, deriva,
  força de medição — cada uma com distribuição e origem rastreável), erro
  médio e limite de especificação (MPE).
- **Orçamento de incerteza (GUM):** Tipo A (s/√n, gl=n−1), Tipo B
  (normal/retangular/triangular), coeficientes de sensibilidade,
  incerteza combinada uc, graus de liberdade efetivos
  (Welch–Satterthwaite), k da t de Student a ~95% e U expandida, com
  tabela de contribuições percentuais (onde investir para reduzir U).
- **Validação por Monte Carlo** (GUM Suplemento 1, JCGM 101): 200 mil
  simulações propagando as distribuições de entrada; desvio-padrão e
  intervalo de 95% conferidos contra uc e U analíticos.
- **Decisão de conformidade documentada:** os três vereditos da ILAC-G8
  lado a lado, limite de aceitação com guarda (MPE−U), **TUR = MPE/U**
  (alerta se < 4) e **risco específico do consumidor**
  P(|erro verdadeiro| > MPE | erro medido), sob modelo normal (espírito do
  JCGM 106) — o número que transforma "acho que passa" em risco declarado.
- **Relatório pronto para anexar ao certificado** (Markdown e HTML,
  `src/relatorio.py`): instrumento/ponto, resultado ± U com k, MPE, regra
  aplicada, veredito, risco, orçamento completo com origem de cada fonte
  e comparação das regras — o conteúdo que a ISO/IEC 17025 §7.8.6.2 pede.
- **Registro auditável em SQL** (`sql/01_registro_decisoes.sql` + SQLite
  gerado pelo exemplo): cada decisão guarda erro, uc, U, k, MPE, TUR,
  regra, veredito e risco, com consultas de acompanhamento (zona
  condicional, TUR<4, risco por regra).
- **Testes automatizados** (`tests/test_incerteza.py`, 21 testes) com
  casos conhecidos: u=a/√3 e a/√6, combinação 3-4-5, k=t₉₇,₅%(9)=2,262
  com Tipo A dominante, fronteiras das três regras, risco de 50% no
  limite e de ~2,275% em MPE−2uc, Monte Carlo reprodutível e conferindo
  com o analítico.

## Exemplo completo calculado (caso de demonstração, valores declarados)

Paquímetro digital 0–150 mm, ponto de 100 mm, MPE = ±0,050 mm. Dez
leituras de erro (mm): 0,038; 0,041; 0,036; 0,040; 0,039; 0,037; 0,042;
0,038; 0,040; 0,039 → **erro médio +0,0390 mm, s = 0,00183 mm**. É um caso
propositalmente perto do limite — é aí que a regra de decisão importa.
(`python -m src.exemplo` reproduz tudo; `docs/resultados.json` guarda os
números e `docs/exemplo_relatorio.md` é o relatório gerado.)

| Fonte | Tipo | u (mm) | gl | Contribuição p/ uc² |
|---|---|---|---|---|
| Paralelismo das faces / alinhamento (±0,008 ret.) | B | 0,00462 | ∞ | **25,8%** |
| Força de medição do operador (±0,007 ret.) | B | 0,00404 | ∞ | **19,8%** |
| Bloco-padrão, certificado U=0,008 (k=2) | B | 0,00400 | 50 | 19,4% |
| Temperatura, dilatação diferencial (±0,006 ret.) | B | 0,00346 | ∞ | 14,5% |
| Resolução 0,01 mm (±0,005 ret.) | B | 0,00289 | ∞ | 10,1% |
| Deriva do bloco desde a calibração (±0,005 ret.) | B | 0,00289 | ∞ | 10,1% |
| Repetibilidade, 10 leituras | **A** | 0,00058 | 9 | 0,4% |

- **uc = 0,00909 mm · gl efetivos ≈ 1.332 · k = 1,96 · U = 0,01784 mm**
  → resultado: **erro = +0,0390 mm ± 0,0178 mm (k=1,96, ~95%)**.
  `imagens/01_orcamento_contribuicoes.png`
- **Monte Carlo:** desvio-padrão 0,00909 mm (igual ao uc analítico),
  intervalo de 95% [0,0213; 0,0567] mm, semi-largura 0,01768 mm ≈ U.
  `imagens/03_monte_carlo.png`
- **TUR = MPE/U = 2,80** (< 4: a incerteza consome mais de 1/4 da
  tolerância — alerta automático da ferramenta).
- **Vereditos divergem** (limite de aceitação com guarda = 0,0322 mm):
  aceitação simples **APROVADO** · binária com banda de guarda
  **REPROVADO** · não-binária **APROVADO CONDICIONAL**.
- **Risco específico do consumidor = 11,3%**: mesmo "aprovado" na
  aceitação simples, há ~1 chance em 9 de o erro verdadeiro estar fora do
  MPE. `imagens/02_decisao_e_risco.png` mostra as zonas e a curva de risco
  (50% em erro=MPE; ~2,3% no limite de aceitação com guarda).

Leitura para o laboratório: repetir leituras quase não ajuda (Tipo A =
0,4%); quem manda é paralelismo + força de medição (45,6% da variância) —
treinamento/suporte de medição reduz U mais que um bloco-padrão melhor.
E a conduta correta neste ponto não é "aprovado" seco: é declarar
**aprovado condicional** pela regra não-binária acordada, ou ajustar o
instrumento — com o risco de 11,3% escrito no relatório, não escondido.

## Como rodar

```bash
pip install -r requirements.txt
streamlit run app_streamlit.py        # ferramenta interativa
python -m src.exemplo                 # exemplo: gráficos, relatório, JSON, SQLite
python -m unittest discover tests -v  # 21 testes (ou: python -m pytest tests/ -q)
```

Estrutura: `src/incerteza.py` (núcleo GUM/Monte Carlo/decisão/risco) ·
`src/relatorio.py` (Markdown/HTML) · `src/exemplo.py` (CLI) ·
`app_streamlit.py` (interface) · `tests/` · `sql/` · `imagens/` ·
`docs/` (relatório e resultados do exemplo) · `dados/decisoes.db`
(gerado pelo exemplo).

## Limitações (declaradas)

- Modelo **aditivo** com coeficientes de sensibilidade informáveis e
  fontes **não correlacionadas**; modelos não lineares fortes pedem
  propagação completa por Monte Carlo sobre a função de medição (JCGM 101),
  não só sobre as fontes aditivas.
- Risco específico sob **normalidade** do erro verdadeiro e uc conhecido;
  é risco *específico* (deste resultado), não o risco global do processo
  (que exigiria a distribuição dos instrumentos, JCGM 106).
- As semi-amplitudes Tipo B do exemplo são **valores declarados de
  demonstração**; num laboratório real, cada uma vem do procedimento,
  do certificado e do histórico do padrão — a ferramenta registra a
  origem, mas não inventa a entrada.
- A ferramenta **não substitui** o sistema de gestão da qualidade: regra
  de decisão precisa ser acordada com o cliente (ISO/IEC 17025 §7.1.3) e
  o relatório gerado é um anexo técnico, não um certificado acreditado.
- Streamlit é interface de demonstração/bancada; uso multiusuário pediria
  autenticação, trilha de auditoria completa e integração com o LIMS.
