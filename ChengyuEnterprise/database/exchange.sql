CREATE TABLE IF NOT EXISTS link (
    id INTEGER PRIMARY KEY,
    online INTEGER,
    mode TEXT,
    last_sync TEXT,
    sent INTEGER,
    received INTEGER,
    high_water INTEGER,
    local_revision INTEGER,
    next_attempt TEXT,
    retry_reason TEXT,
    reconnects INTEGER DEFAULT 0
);
INSERT OR IGNORE INTO link(id,online,mode,sent,received,high_water,local_revision)
    VALUES(1,1,'direct',0,0,0,0);

CREATE TABLE IF NOT EXISTS outbound (
    seq INTEGER PRIMARY KEY,
    id TEXT UNIQUE,
    kind TEXT,
    ref TEXT,
    store_id TEXT,
    payload TEXT,
    status TEXT,
    attempts INTEGER DEFAULT 0,
    created_at TEXT,
    updated_at TEXT,
    delivered_at TEXT,
    revision INTEGER,
    error TEXT
);
CREATE INDEX IF NOT EXISTS unsent ON outbound(status,seq);
CREATE INDEX IF NOT EXISTS origin_ref ON outbound(ref,kind);
CREATE TABLE IF NOT EXISTS incoming (
    message_id INTEGER PRIMARY KEY,
    sku TEXT,
    new_price INTEGER,
    effective TEXT,
    accepted TEXT,
    state TEXT,
    conflicting TEXT,
    price_id TEXT,
    resolved_by TEXT,
    decision TEXT
);
CREATE TABLE IF NOT EXISTS conversation (
    id TEXT PRIMARY KEY,
    direction TEXT,
    status TEXT,
    started_at TEXT,
    finished_at TEXT,
    selected INTEGER,
    applied INTEGER,
    failed INTEGER,
    bytes_sent INTEGER,
    details TEXT,
    operator TEXT
);

CREATE TABLE IF NOT EXISTS stock_snapshot (
    sku TEXT PRIMARY KEY,
    warehouse_id TEXT,
    baseline_milli INTEGER,
    local_milli INTEGER,
    hub_milli INTEGER,
    observed_at TEXT,
    revision INTEGER
);
CREATE TABLE IF NOT EXISTS stock_conflict (
    id TEXT PRIMARY KEY,
    sku TEXT,
    warehouse_id TEXT,
    baseline_milli INTEGER,
    local_milli INTEGER,
    hub_milli INTEGER,
    suggestion INTEGER,
    state TEXT,
    created_at TEXT,
    solution TEXT,
    qty_milli INTEGER,
    resolved_at TEXT
);

CREATE TABLE IF NOT EXISTS package_run (
    id TEXT PRIMARY KEY,
    name TEXT,
    kind TEXT,
    direction TEXT,
    sequence INTEGER,
    created TEXT,
    first_day TEXT,
    last_day TEXT,
    items INTEGER,
    total INTEGER,
    bytes INTEGER,
    result TEXT,
    messages TEXT,
    operator TEXT
);
CREATE TABLE IF NOT EXISTS correspondence (
    id TEXT PRIMARY KEY,
    case_no TEXT,
    category TEXT,
    subject TEXT,
    author TEXT,
    direction TEXT,
    queue_id TEXT,
    created_at TEXT,
    state TEXT,
    closed_at TEXT
);
CREATE TABLE IF NOT EXISTS mailbox (
    id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL REFERENCES correspondence(id),
    operator TEXT,
    direction TEXT,
    content TEXT,
    posted_at TEXT,
    attachment TEXT,
    inbox_state TEXT
);
CREATE INDEX IF NOT EXISTS mailbox_case ON mailbox(case_id,posted_at);

CREATE TABLE IF NOT EXISTS parcel (
    id TEXT PRIMARY KEY,
    shop TEXT,
    direction TEXT,
    origin TEXT,
    seq_from INTEGER,
    seq_to INTEGER,
    includes TEXT,
    boundary TEXT,
    created TEXT,
    submitted TEXT,
    status TEXT,
    note TEXT
);
CREATE TABLE IF NOT EXISTS parcel_item (
    parcel_id TEXT REFERENCES parcel(id),
    record TEXT,
    position INTEGER,
    state TEXT,
    receipt TEXT,
    PRIMARY KEY(parcel_id,position)
);
