PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS outlet (
    id TEXT PRIMARY KEY,
    display TEXT,
    group_name TEXT,
    currency TEXT,
    default_warehouse TEXT,
    endpoint TEXT,
    last_seen TEXT,
    sync_profile TEXT
);
CREATE TABLE IF NOT EXISTS acceptance (
    delivery TEXT PRIMARY KEY,
    store_id TEXT NOT NULL,
    queue_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    ref TEXT NOT NULL,
    occurred TEXT,
    arrived TEXT,
    revision INTEGER,
    payload TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS acceptance_origin ON acceptance(store_id,queue_id);
CREATE INDEX IF NOT EXISTS acceptance_ref ON acceptance(ref,kind);

CREATE TABLE IF NOT EXISTS tx_summary (
    id TEXT PRIMARY KEY,
    store_id TEXT,
    source TEXT,
    operator TEXT,
    member TEXT,
    status TEXT,
    currency TEXT,
    net INTEGER,
    refunded INTEGER,
    tax INTEGER,
    business_date TEXT,
    created_at TEXT,
    updated_at TEXT
);
CREATE INDEX IF NOT EXISTS tx_by_store ON tx_summary(store_id,business_date);
CREATE TABLE IF NOT EXISTS tx_refund (
    id TEXT PRIMARY KEY,
    ticket TEXT,
    sale_store TEXT,
    store_id TEXT,
    amount INTEGER,
    tax INTEGER,
    currency TEXT,
    business_date TEXT,
    created_at TEXT
);

CREATE TABLE IF NOT EXISTS catalogue_update (
    seq INTEGER PRIMARY KEY,
    destination TEXT,
    sku TEXT,
    new_price INTEGER,
    active_from TEXT,
    source TEXT,
    announced_at TEXT,
    note TEXT,
    revision INTEGER
);

CREATE TABLE IF NOT EXISTS message (
    id TEXT PRIMARY KEY,
    store_id TEXT,
    channel TEXT,
    direction TEXT,
    ref TEXT,
    title TEXT,
    payload TEXT,
    created_at TEXT,
    handled_at TEXT,
    status TEXT,
    operator TEXT
);
CREATE TABLE IF NOT EXISTS gateway (
    id TEXT PRIMARY KEY,
    origin TEXT,
    transaction_id TEXT,
    reference TEXT,
    channel TEXT,
    currency TEXT,
    amount INTEGER,
    kind TEXT,
    result TEXT,
    settled_on TEXT,
    at_time TEXT,
    batch TEXT
);
CREATE INDEX IF NOT EXISTS terminal_trace ON gateway(origin,transaction_id);
CREATE INDEX IF NOT EXISTS gateway_authorisation ON gateway(reference);
CREATE TABLE IF NOT EXISTS clearing_batch (
    id TEXT PRIMARY KEY,
    store_id TEXT,
    method TEXT,
    business_date TEXT,
    issued TEXT,
    payment_count INTEGER,
    payment_amount INTEGER,
    reverse_count INTEGER,
    reverse_amount INTEGER,
    commission INTEGER
);

CREATE TABLE IF NOT EXISTS costing (
    warehouse_id TEXT,
    sku TEXT,
    q INTEGER,
    revision INTEGER,
    date TEXT,
    PRIMARY KEY(warehouse_id,sku)
);
