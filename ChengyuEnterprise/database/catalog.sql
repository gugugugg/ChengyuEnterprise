CREATE TABLE IF NOT EXISTS sequences (
    stem    TEXT PRIMARY KEY,
    number  INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS department (
    code     TEXT PRIMARY KEY,
    name     TEXT NOT NULL UNIQUE,
    tax_bp   INTEGER,
    buyer    TEXT,
    sequence INTEGER
);

CREATE TABLE IF NOT EXISTS item (
    sku          TEXT PRIMARY KEY,
    barcode      TEXT NOT NULL UNIQUE,
    name         TEXT NOT NULL,
    category     TEXT NOT NULL REFERENCES department(name),
    unit         TEXT NOT NULL,
    weighted     INTEGER NOT NULL,
    price        INTEGER NOT NULL,
    cost         INTEGER NOT NULL,
    tax_bp       INTEGER NOT NULL,
    stock_milli  INTEGER NOT NULL DEFAULT 0,
    active       INTEGER NOT NULL DEFAULT 1,
    brand        TEXT,
    size         TEXT,
    origin       TEXT,
    sale_pack    INTEGER DEFAULT 1,
    supplier     TEXT,
    shelf_days   INTEGER,
    created_on   TEXT,
    modified_on  TEXT
);

CREATE INDEX IF NOT EXISTS dept_sku ON item(category, sku);
CREATE INDEX IF NOT EXISTS supplier_index ON item(supplier,sku);
CREATE INDEX IF NOT EXISTS item_name ON item(name);

CREATE TABLE IF NOT EXISTS item_code (
    code TEXT PRIMARY KEY,
    sku TEXT NOT NULL REFERENCES item(sku),
    ratio INTEGER NOT NULL DEFAULT 1,
    words TEXT
);

CREATE TABLE IF NOT EXISTS rate_change (
    id TEXT PRIMARY KEY,
    sku TEXT NOT NULL REFERENCES item(sku),
    store_id TEXT,
    old_price INTEGER,
    price INTEGER NOT NULL,
    effective TEXT NOT NULL,
    operator TEXT,
    reason TEXT,
    state TEXT NOT NULL DEFAULT 'valid',
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS rate_sku ON rate_change(sku, store_id, effective DESC);

CREATE TABLE IF NOT EXISTS assortment (
    group_name TEXT,
    store_id TEXT,
    sku TEXT REFERENCES item(sku),
    sequence INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (group_name, store_id, sku)
);

CREATE TABLE IF NOT EXISTS labels (
    id TEXT PRIMARY KEY,
    sku TEXT,
    store_id TEXT,
    description TEXT,
    price INTEGER,
    unit TEXT,
    quantity INTEGER,
    created_at TEXT,
    printed_at TEXT
);
CREATE TABLE IF NOT EXISTS system_state (
    key TEXT PRIMARY KEY,
    value TEXT
);
