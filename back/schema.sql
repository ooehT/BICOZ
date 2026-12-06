-- Issue #4: tabelas de categorias (ofícios) e prestadores
-- nome = serviço, mostrado no chip (Elétrica); oficio = mostrado no card (Eletricista)

CREATE TABLE IF NOT EXISTS categorias (
    id     INTEGER PRIMARY KEY AUTOINCREMENT,
    nome   TEXT    NOT NULL UNIQUE,
    icone  TEXT,
    ativa  INTEGER NOT NULL DEFAULT 1 CHECK (ativa IN (0, 1)),
    oficio TEXT    NOT NULL DEFAULT '',
    ordem  INTEGER NOT NULL DEFAULT 999
);

-- Contas de acesso (tela 00). O e-mail é gravado sempre em minúsculas.
CREATE TABLE IF NOT EXISTS usuarios (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    email      TEXT    NOT NULL UNIQUE,
    senha_hash TEXT    NOT NULL,
    papel      TEXT    NOT NULL CHECK (papel IN ('morador', 'prestador', 'admin')),
    criado_em  TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    -- Telefone e nome do morador. Os do prestador ficam só no perfil (prestadores).
    telefone   TEXT    CHECK (length(telefone) = 11 AND telefone NOT GLOB '*[^0-9]*'
                              AND substr(telefone, 3, 1) = '9'),
    nome       TEXT    CHECK (length(trim(nome)) > 0)
);

CREATE TABLE IF NOT EXISTS prestadores (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    nome          TEXT    NOT NULL CHECK (length(trim(nome)) > 0),
    telefone      TEXT    NOT NULL
                  CHECK (length(telefone) = 11 AND telefone NOT GLOB '*[^0-9]*'
                         AND substr(telefone, 3, 1) = '9'),
    categoria_id  INTEGER NOT NULL REFERENCES categorias(id),
    status        TEXT    NOT NULL DEFAULT 'ocupado'
                  CHECK (status IN ('disponivel', 'ocupado')),
    atualizado_em TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    usuario_id    INTEGER REFERENCES usuarios(id),
    descricao     TEXT    NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_prestadores_categoria ON prestadores(categoria_id);
CREATE INDEX IF NOT EXISTS idx_prestadores_status    ON prestadores(status);
-- Cada conta tem no máximo um perfil profissional.
CREATE UNIQUE INDEX IF NOT EXISTS idx_prestadores_usuario ON prestadores(usuario_id);

-- H08: avaliações. Uma por atendimento: o mesmo morador pode avaliar o mesmo
-- prestador de novo, mas só depois de 24 h (regra em db.criar_avaliacao).
CREATE TABLE IF NOT EXISTS avaliacoes (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    prestador_id INTEGER NOT NULL REFERENCES prestadores(id),
    usuario_id   INTEGER NOT NULL REFERENCES usuarios(id),
    nota         INTEGER NOT NULL CHECK (nota BETWEEN 1 AND 5),
    comentario   TEXT    NOT NULL DEFAULT '',
    criado_em    TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);

CREATE INDEX IF NOT EXISTS idx_avaliacoes_prestador ON avaliacoes(prestador_id, criado_em);
CREATE INDEX IF NOT EXISTS idx_avaliacoes_autor     ON avaliacoes(usuario_id, prestador_id, criado_em);
