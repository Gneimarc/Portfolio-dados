-- Registro auditável das decisões de conformidade (SQLite/PostgreSQL).
-- Cada linha guarda entradas e veredito: em auditoria (ISO/IEC 17025
-- §7.8.6), reproduzir a decisão exige erro, U, MPE, regra e risco.
--
-- Objetivo: persistir cada declaração emitida com os valores que a
-- sustentam, para acompanhamento do método e reprodução em auditoria.
-- Entradas: inserções feitas por 'src/exemplo.py' (e, em uso real, pelo
-- sistema do laboratório) com erro, uc, U, k, MPE, TUR, regra e risco.
-- Saídas: histórico consultável pelas consultas de acompanhamento ao final
-- deste arquivo (não executadas automaticamente).
-- Regra geral: nada é atualizado nem apagado — decisão nova é linha nova,
-- preservando o que foi declarado em cada data.
-- Tabela de decisões: uma linha por declaração, com carimbo de criação
-- automático e todos os campos obrigatórios (NOT NULL) para impedir
-- registro incompleto que não possa ser reproduzido depois.
CREATE TABLE IF NOT EXISTS decisoes (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    criado_em        TEXT    NOT NULL DEFAULT (datetime('now')),
    instrumento      TEXT    NOT NULL,
    erro             REAL    NOT NULL,
    unidade          TEXT    NOT NULL,
    uc               REAL    NOT NULL,   -- incerteza combinada
    U                REAL    NOT NULL,   -- incerteza expandida (~95%)
    k                REAL    NOT NULL,
    mpe              REAL    NOT NULL,   -- erro máximo admissível (±)
    tur              REAL    NOT NULL,   -- MPE/U
    regra            TEXT    NOT NULL,   -- simples | binaria_w_U | nao_binaria_w_U
    veredito         TEXT    NOT NULL,
    risco_consumidor REAL    NOT NULL    -- risco específico (0..1)
);

-- consultas de acompanhamento (não executadas pelo exemplo; o marcador
-- acima separa o esquema executável das consultas manuais abaixo)
-- 1) Quantas decisões caíram na zona condicional (retrabalho potencial)?
--    Distribuição de vereditos: condicional frequente indica MPE apertado
--    para a incerteza atual ou processo operando perto do limite.
-- SELECT veredito, COUNT(*) AS n FROM decisoes GROUP BY veredito;
--
-- 2) Pontos com TUR < 4 (método fraco para declarar conformidade):
--    lista os registros em que a incerteza consome mais de 1/4 da
--    tolerância, candidatos a melhoria de método ou renegociação de regra.
-- SELECT instrumento, erro, U, mpe, tur, veredito
-- FROM decisoes WHERE tur < 4 ORDER BY tur;
--
-- 3) Risco médio do consumidor por regra aplicada:
--    compara o risco efetivamente assumido sob cada regra de decisão,
--    evidência para revisar a regra acordada com os clientes.
-- SELECT regra, COUNT(*) AS n, AVG(risco_consumidor) AS risco_medio
-- FROM decisoes GROUP BY regra;
