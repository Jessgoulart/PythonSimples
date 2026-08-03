-- Esquema do Sistema de Controle de Uniformes Hospitalares (sem RFID)
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS setores (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    nome    TEXT NOT NULL UNIQUE,
    centro_custo TEXT
);

CREATE TABLE IF NOT EXISTS operadores (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    login       TEXT NOT NULL UNIQUE,
    nome        TEXT NOT NULL,
    senha_hash  TEXT NOT NULL,
    papel       TEXT NOT NULL CHECK (papel IN ('OPERADOR', 'GESTOR', 'ADMIN')),
    ativo       INTEGER NOT NULL DEFAULT 1,
    criado_em   TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sessoes (
    token       TEXT PRIMARY KEY,
    operador_id INTEGER NOT NULL REFERENCES operadores(id),
    expira_em   TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS colaboradores (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    matricula  TEXT NOT NULL UNIQUE,
    nome       TEXT NOT NULL,
    setor_id   INTEGER REFERENCES setores(id),
    cargo      TEXT,
    pin_hash   TEXT,
    qr_token   TEXT NOT NULL UNIQUE,
    ativo      INTEGER NOT NULL DEFAULT 1,
    criado_em  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_colab_setor ON colaboradores(setor_id);

-- Catálogo de peças (SKU = tipo + tamanho + cor)
CREATE TABLE IF NOT EXISTS itens (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    codigo         TEXT NOT NULL UNIQUE,
    tipo           TEXT NOT NULL,
    tamanho        TEXT NOT NULL,
    cor            TEXT NOT NULL DEFAULT 'branco',
    valor_unitario REAL NOT NULL DEFAULT 0,
    sla_dias       INTEGER NOT NULL DEFAULT 30,
    rastreio_individual INTEGER NOT NULL DEFAULT 0,
    ativo          INTEGER NOT NULL DEFAULT 1
);
CREATE INDEX IF NOT EXISTS idx_itens_tipo ON itens(tipo);

CREATE TABLE IF NOT EXISTS estoque (
    item_id       INTEGER PRIMARY KEY REFERENCES itens(id),
    disponivel    INTEGER NOT NULL DEFAULT 0,
    em_uso        INTEGER NOT NULL DEFAULT 0,
    em_lavanderia INTEGER NOT NULL DEFAULT 0,
    minimo        INTEGER NOT NULL DEFAULT 0
);

-- Livro-razão de movimentações, encadeado por hash (à prova de adulteração)
CREATE TABLE IF NOT EXISTS movimentacoes (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    tipo             TEXT NOT NULL CHECK (tipo IN ('ENTREGA', 'DEVOLUCAO', 'BAIXA', 'REPOSICAO')),
    colaborador_id   INTEGER REFERENCES colaboradores(id),
    operador_id      INTEGER NOT NULL REFERENCES operadores(id),
    foto_nome        TEXT,
    foto_sha256      TEXT,
    ia_status        TEXT,
    ia_confianca     REAL,
    ia_payload       TEXT,
    ia_provedor      TEXT,
    confirmacao      TEXT NOT NULL CHECK (confirmacao IN ('PIN', 'ASSINATURA', 'CRACHA', 'SEM_CONFIRMACAO')),
    assinatura_nome  TEXT,
    destino          TEXT CHECK (destino IN ('ESTOQUE', 'LAVANDERIA')),
    observacao       TEXT,
    chave_idempotencia TEXT UNIQUE,
    criado_em        TEXT NOT NULL,
    hash_anterior    TEXT NOT NULL,
    hash             TEXT NOT NULL UNIQUE
);
CREATE INDEX IF NOT EXISTS idx_mov_colab ON movimentacoes(colaborador_id);
CREATE INDEX IF NOT EXISTS idx_mov_data ON movimentacoes(criado_em);

CREATE TABLE IF NOT EXISTS movimentacao_itens (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    movimentacao_id INTEGER NOT NULL REFERENCES movimentacoes(id) ON DELETE CASCADE,
    item_id         INTEGER NOT NULL REFERENCES itens(id),
    quantidade      INTEGER NOT NULL CHECK (quantidade > 0)
);
CREATE INDEX IF NOT EXISTS idx_movitens_mov ON movimentacao_itens(movimentacao_id);

-- Saldo em posse de cada colaborador (Fase 1: por quantidade)
CREATE TABLE IF NOT EXISTS posse (
    colaborador_id INTEGER NOT NULL REFERENCES colaboradores(id),
    item_id        INTEGER NOT NULL REFERENCES itens(id),
    quantidade     INTEGER NOT NULL DEFAULT 0,
    entregue_em    TEXT,
    PRIMARY KEY (colaborador_id, item_id)
);

-- Fase 2/3: QR Code por kit e por peça de maior valor
CREATE TABLE IF NOT EXISTS kits (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    token          TEXT NOT NULL UNIQUE,
    nome           TEXT NOT NULL,
    descricao      TEXT,
    ativo          INTEGER NOT NULL DEFAULT 1,
    criado_em      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS kit_itens (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    kit_id     INTEGER NOT NULL REFERENCES kits(id) ON DELETE CASCADE,
    item_id    INTEGER NOT NULL REFERENCES itens(id),
    quantidade INTEGER NOT NULL CHECK (quantidade > 0)
);

CREATE TABLE IF NOT EXISTS pecas (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    token          TEXT NOT NULL UNIQUE,
    item_id        INTEGER NOT NULL REFERENCES itens(id),
    patrimonio     TEXT UNIQUE,
    situacao       TEXT NOT NULL DEFAULT 'DISPONIVEL'
                   CHECK (situacao IN ('DISPONIVEL', 'EM_USO', 'LAVANDERIA', 'BAIXADA', 'EXTRAVIADA')),
    colaborador_id INTEGER REFERENCES colaboradores(id),
    ciclos_lavagem INTEGER NOT NULL DEFAULT 0,
    criado_em      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_pecas_situacao ON pecas(situacao);
