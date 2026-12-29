"""Núcleo de cálculo — orçamento de incerteza (GUM) + decisão de conformidade.

Sem dependência de interface: o mesmo núcleo alimenta o app Streamlit,
a CLI de exemplo, os testes e a geração do relatório. Modelo aditivo
E = indicação − referência + correções (coeficientes c_i informáveis),
fontes supostas não correlacionadas (hipótese declarada no relatório).

Referências: GUM JCGM 100:2008; Suplemento 1 (Monte Carlo) JCGM 101:2008;
ILAC-G8:09/2019 (regras de decisão); ISO/IEC 17025:2017 §7.6 e §7.8.6.

Objetivo: concentrar todo o cálculo metrológico do projeto — fontes de
incerteza Tipos A e B, orçamento combinado com graus de liberdade efetivos,
validação por Monte Carlo e decisão de conformidade com risco específico —
sem nenhuma dependência de interface, para ser auditável isoladamente.
Entradas: leituras repetidas e fontes declaradas pelo usuário (certificado,
resolução, limites retangulares/triangulares), erro medido e MPE.
Saídas: objetos 'Fonte', 'Orcamento' e 'Decisao', estatísticas de Monte
Carlo e o caso completo do exemplo do paquímetro. Consumido por
'app_streamlit.py', 'src/exemplo.py', 'src/relatorio.py' e
'tests/test_incerteza.py'.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
from scipy import stats


# --------------------------------------------------------------------------
# Fontes de incerteza
# --------------------------------------------------------------------------
@dataclass
class Fonte:
    """Uma linha do orçamento.

    distribuicao: 'normal' (u já é incerteza-padrão), 'retangular' ou
    'triangular' (valor = semi-amplitude a). Para certificado, use o
    construtor 'Fonte.certificado'.

    Cada fonte guarda a 'origem' da entrada para rastreabilidade: em
    auditoria, o número sem procedência não sustenta o orçamento.
    """
    nome: str
    tipo: str                      # 'A' ou 'B'
    valor: float                   # u (normal) ou semi-amplitude a
    distribuicao: str = "normal"
    c: float = 1.0                 # coeficiente de sensibilidade
    gl: float = math.inf           # graus de liberdade
    origem: str = ""               # rastreabilidade da entrada (auditoria)

    @property
    def u(self) -> float:
        """Incerteza-padrão: GUM §4.2 (Tipo A) e §4.3 (Tipo B)."""
        if self.distribuicao == "normal":
            return abs(self.valor)
        if self.distribuicao == "retangular":
            return abs(self.valor) / math.sqrt(3)
        if self.distribuicao == "triangular":
            return abs(self.valor) / math.sqrt(6)
        raise ValueError(f"distribuição desconhecida: {self.distribuicao}")

    @property
    def contribuicao(self) -> float:
        """Contribuição à saída: |c_i| · u_i."""
        return abs(self.c) * self.u

    @classmethod
    def certificado(cls, nome, U, k=2.0, gl=math.inf, c=1.0, origem=""):
        """Tipo B normal a partir de certificado: u = U/k (GUM §4.3.2)."""
        if k <= 0:
            raise ValueError("k do certificado deve ser positivo")
        return cls(nome, "B", U / k, "normal", c, gl,
                   origem or f"certificado U={U} (k={k})")

    @classmethod
    def resolucao(cls, resolucao, c=1.0, nome="Resolução do mostrador"):
        """Resolução d: semi-amplitude d/2, retangular (GUM §F.2.2.1)."""
        return cls(nome, "B", resolucao / 2, "retangular", c, math.inf,
                   f"resolução {resolucao}; a=d/2")

    @classmethod
    def retangular(cls, nome, semi_amplitude, c=1.0, origem=""):
        """Tipo B retangular a partir de limites ±a: u = a/√3 (GUM §4.3.7).

        Usada quando só se conhecem os limites do efeito (temperatura,
        deriva, força de medição) e nenhum valor central é mais provável.
        """
        return cls(nome, "B", semi_amplitude, "retangular", c, math.inf,
                   origem or f"limites ±{semi_amplitude}")


def fonte_tipo_a(leituras, nome="Repetibilidade (Tipo A)"):
    """Tipo A: u = s/√n, gl = n−1 (GUM §4.2). Retorna (fonte, média, s)."""
    # Conversão para vetor numérico: aceita lista ou array do chamador.
    x = np.asarray(leituras, dtype=float)
    if x.size < 2:
        raise ValueError("Tipo A exige ao menos 2 leituras repetidas")
    media, s = float(x.mean()), float(x.std(ddof=1))
    fonte = Fonte(nome, "A", s / math.sqrt(x.size), "normal", 1.0,
                  float(x.size - 1), f"n={x.size} leituras; s={s:.6g}")
    return fonte, media, s


# --------------------------------------------------------------------------
# Orçamento: combinada, Welch–Satterthwaite, k, expandida
# --------------------------------------------------------------------------
@dataclass
class Orcamento:
    """Resultado do orçamento: uc, graus de liberdade efetivos, k e U.

    Mantém a lista de fontes para a tabela de contribuições e para a
    validação por Monte Carlo usarem exatamente as mesmas entradas.
    """
    fontes: list
    uc: float
    gl_efetivos: float
    k: float
    U: float
    nivel: float = 0.95

    def tabela(self):
        """Linhas do orçamento ordenadas da maior para a menor contribuição.

        A contribuição percentual é sobre uc² (variância), que é como as
        fontes se somam; ordenar em ordem decrescente expõe de imediato
        onde reduzir incerteza rende mais. Graus de liberdade infinitos
        viram 'None' para serialização limpa em JSON.
        """
        linhas = [{
            "fonte": f.nome, "tipo": f.tipo, "distribuicao": f.distribuicao,
            "entrada": f.valor, "u": f.u, "c": f.c,
            "gl": None if math.isinf(f.gl) else f.gl,
            "contribuicao_pct": 100 * f.contribuicao ** 2 / self.uc ** 2
            if self.uc else 0.0,
            "origem": f.origem,
        } for f in self.fontes]
        return sorted(linhas, key=lambda d: -d["contribuicao_pct"])


def montar_orcamento(fontes, nivel=0.95) -> Orcamento:
    """uc = √(Σ(c_i u_i)²); gl_ef por Welch–Satterthwaite (GUM Anexo G);
    k = t de Student bilateral no nível pedido; U = k·uc.

    Entradas: lista de fontes e nível de abrangência (padrão 95%). Saída:
    'Orcamento' completo. Fontes com graus de liberdade infinitos não
    entram no denominador de Welch-Satterthwaite; se nenhuma fonte finita
    contribui, k vem da normal — é o caso clássico k≈2 para 95%.
    """
    if not fontes:
        raise ValueError("orçamento sem fontes")
    uc = math.sqrt(sum(f.contribuicao ** 2 for f in fontes))
    if uc == 0:
        raise ValueError("incerteza combinada nula — verifique as entradas")
    # Welch-Satterthwaite: pondera cada fonte pela quarta potência da
    # contribuição, de modo que a fonte dominante com poucos graus de
    # liberdade puxa gl_ef para baixo e aumenta k, como deve ser.
    denominador = sum(f.contribuicao ** 4 / f.gl for f in fontes
                      if math.isfinite(f.gl) and f.gl > 0)
    gl_ef = uc ** 4 / denominador if denominador > 0 else math.inf
    alfa = 1 - nivel
    k = float(stats.t.ppf(1 - alfa / 2, gl_ef)) if math.isfinite(gl_ef) \
        else float(stats.norm.ppf(1 - alfa / 2))
    return Orcamento(list(fontes), uc, gl_ef, k, k * uc, nivel)


# --------------------------------------------------------------------------
# Validação por Monte Carlo (GUM Suplemento 1, JCGM 101)
# --------------------------------------------------------------------------
def monte_carlo(fontes, erro_medio=0.0, n_sim=200_000, semente=42):
    """Propaga as distribuições de entrada e devolve média, desvio-padrão
    e intervalo de abrangência de 95% (percentis 2,5/97,5).

    Entradas: fontes, erro médio, número de simulações e semente (fixa por
    padrão, para reprodutibilidade). Saída: resumo estatístico e o vetor de
    amostras, para o histograma. Serve de validação independente do cálculo
    analítico: desvio-padrão simulado deve reproduzir uc.
    """
    rng = np.random.default_rng(semente)
    # Cada fonte sorteia segundo sua distribuição declarada e soma com seu
    # coeficiente de sensibilidade — o mesmo modelo aditivo do orçamento.
    amostras = np.full(n_sim, float(erro_medio))
    for f in fontes:
        if f.distribuicao == "normal":
            amostras += f.c * rng.normal(0, f.u, n_sim)
        elif f.distribuicao == "retangular":
            amostras += f.c * rng.uniform(-abs(f.valor), abs(f.valor), n_sim)
        elif f.distribuicao == "triangular":
            amostras += f.c * rng.triangular(-abs(f.valor), 0,
                                              abs(f.valor), n_sim)
        else:
            raise ValueError(f.distribuicao)
    lo, hi = np.percentile(amostras, [2.5, 97.5])
    return {
        "n_simulacoes": n_sim, "semente": semente,
        "media": float(amostras.mean()),
        "desvio_padrao": float(amostras.std(ddof=1)),
        "intervalo_95": [float(lo), float(hi)],
        "semi_largura_95": float((hi - lo) / 2),
    }, amostras


# --------------------------------------------------------------------------
# Decisão de conformidade (ILAC-G8:09/2019 §4.2) e risco específico
# --------------------------------------------------------------------------
@dataclass
class Decisao:
    """Vereditos das três regras da ILAC-G8, TUR, riscos e alertas.

    Guardar os três vereditos lado a lado torna explícito quando a escolha
    da regra muda a conclusão — informação central para o cliente.
    """
    erro: float
    mpe: float
    U: float
    uc: float
    tur: float                      # MPE/U (= faixa de tolerância / 2U)
    aceitacao_simples: str          # §4.2.1, w=0 (risco compartilhado)
    binaria_banda_guarda: str       # §4.2.2, w=U
    nao_binaria: str                # §4.2.3, w=U (condicional no meio)
    limite_aceitacao: float         # MPE − U
    risco_consumidor: float         # P(|erro verdadeiro| > MPE | medido)
    risco_produtor_se_rejeitar: float  # P(|erro verdadeiro| ≤ MPE | medido)
    alertas: list = field(default_factory=list)


def risco_especifico(erro, uc, mpe):
    """Risco específico (JCGM 106): supondo erro verdadeiro ~ N(erro, uc²),
    P(fora de ±MPE). No limite (erro=MPE) vale ≈50% — é o risco máximo da
    aceitação simples; em erro=MPE−U (k≈2) cai para ≈2,5%."""
    if uc <= 0 or mpe <= 0:
        raise ValueError("uc e MPE devem ser positivos")
    p_fora = (1 - stats.norm.cdf((mpe - erro) / uc)
              + stats.norm.cdf((-mpe - erro) / uc))
    return float(p_fora)


def decidir(erro, mpe, orcamento: Orcamento) -> Decisao:
    """Aplica as três regras de decisão da ILAC-G8:09/2019 §4.2.

    Entradas: erro medido, MPE e orçamento (de onde vêm U e uc). Saída:
    'Decisao' com vereditos, limite de aceitação com guarda (MPE-U), TUR,
    risco específico do consumidor e alertas. A banda de guarda w=U desloca
    o limite de aceitação para dentro da tolerância, reduzindo o risco de
    aceitar item fora de especificação de até 50% para cerca de 2,5%.
    """
    U, uc = orcamento.U, orcamento.uc
    a = abs(erro)
    simples = "APROVADO" if a <= mpe else "REPROVADO"
    binaria = "APROVADO" if a <= mpe - U else "REPROVADO"
    if a <= mpe - U:
        nao_binaria = "APROVADO"
    elif a <= mpe:
        nao_binaria = "APROVADO CONDICIONAL"
    elif a <= mpe + U:
        nao_binaria = "REPROVADO CONDICIONAL"
    else:
        nao_binaria = "REPROVADO"
    risco = risco_especifico(erro, uc, mpe)
    # Alertas operacionais: TUR baixo, guarda inviável e divergência entre
    # regras são as três situações que exigem conversa antes do veredito.
    alertas = []
    tur = mpe / U
    if tur < 4:
        alertas.append(
            f"TUR = {tur:.2f}".replace(".", ",") + " < 4: a incerteza consome mais de 1/4 da "
            "tolerância; aceitação simples sem banda de guarda é arriscada "
            "(prática clássica TUR ≥ 4:1).")
    if U >= mpe:
        alertas.append("U ≥ MPE: banda de guarda w=U não deixa zona de "
                       "aceitação — o método não sustenta declaração de "
                       "conformidade; reduza U antes de decidir.")
    if simples != binaria:
        alertas.append(
            "As regras divergem neste ponto: a escolha da regra muda o "
            "veredito — ela precisa estar documentada e acordada com o "
            "cliente antes da medição (ISO/IEC 17025 §7.1.3/§7.8.6).")
    return Decisao(erro, mpe, U, uc, tur, simples, binaria, nao_binaria,
                   mpe - U, risco, 1 - risco, alertas)


# --------------------------------------------------------------------------
# Exemplo completo (paquímetro digital no ponto de 100 mm)
# --------------------------------------------------------------------------
# Caso de referência do projeto: erros repetidos em mm no ponto de 100 mm,
# com MPE de ±0,05 mm — valores declarados, usados por exemplo, app e testes.
LEITURAS_EXEMPLO = [0.038, 0.041, 0.036, 0.040, 0.039,
                    0.037, 0.042, 0.038, 0.040, 0.039]  # erros em mm
MPE_EXEMPLO = 0.05  # mm


def exemplo_paquimetro():
    """Fontes declaradas de um caso realista e propositalmente perto do
    limite — é aí que a regra de decisão importa.

    Saída: dicionário com leituras, erro médio, fontes, orçamento, decisão,
    resumo de Monte Carlo e amostras — o pacote que relatório, gráficos e
    registro em banco consomem sem recalcular nada.
    """
    tipo_a, erro_medio, s = fonte_tipo_a(LEITURAS_EXEMPLO)
    # Orçamento típico de calibração dimensional: repetibilidade, padrão
    # certificado, resolução e efeitos ambientais/operacionais retangulares.
    fontes = [
        tipo_a,
        Fonte.certificado("Bloco-padrão (certificado)", U=0.008, k=2, gl=50),
        Fonte.resolucao(0.01),
        Fonte.retangular("Temperatura (dilatação diferencial)", 0.006,
                         origem="±0,006 mm estimados p/ ΔT do laboratório"),
        Fonte.retangular("Paralelismo das faces / alinhamento", 0.008),
        Fonte.retangular("Deriva do bloco desde a calibração", 0.005),
        Fonte.retangular("Força de medição do operador", 0.007),
    ]
    orc = montar_orcamento(fontes)
    dec = decidir(erro_medio, MPE_EXEMPLO, orc)
    mc, amostras = monte_carlo(fontes, erro_medio)
    return {"leituras": LEITURAS_EXEMPLO, "erro_medio": erro_medio, "s": s,
            "mpe": MPE_EXEMPLO, "unidade": "mm",
            "instrumento": "Paquímetro digital 0–150 mm, ponto de 100 mm",
            "fontes": fontes, "orcamento": orc, "decisao": dec,
            "monte_carlo": mc, "amostras_mc": amostras}
