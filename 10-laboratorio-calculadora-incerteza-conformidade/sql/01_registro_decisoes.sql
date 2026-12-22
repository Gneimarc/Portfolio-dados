-- Registro auditável das decisões de conformidade (SQLite/PostgreSQL).
-- Cada linha guarda entradas e veredito: em auditoria (ISO/IEC 17025
-- §7.8.6), reproduzir a decisão exige erro, U, MPE, regra e risco.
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

-- consultas de acompanhamento (não executadas pelo exemplo)
-- 1) Quantas decisões caíram na zona condicional (retrabalho potencial)?
-- SELECT veredito, COUNT(*) AS n FROM decisoes GROUP BY veredito;
--
-- 2) Pontos com TUR < 4 (método fraco para declarar conformidade):
-- SELECT instrumento, erro, U, mpe, tur, veredito
-- FROM decisoes WHERE tur < 4 ORDER BY tur;
--
-- 3) Risco médio do consumidor por regra aplicada:
-- SELECT regra, COUNT(*) AS n, AVG(risco_consumidor) AS risco_medio
-- FROM decisoes GROUP BY regra;
