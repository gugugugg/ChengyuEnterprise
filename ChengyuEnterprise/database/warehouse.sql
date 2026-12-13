PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS depot (
    id   TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    region TEXT NOT NULL,
    zone TEXT NOT NULL,
    address TEXT,
    receiving_cutoff TEXT
);

CREATE TABLE IF NOT EXISTS bay (
    warehouse_id TEXT REFERENCES depot(id),
    section      TEXT,
    code         TEXT,
    temperature  TEXT,
    picking      INTEGER,
    max_milli    INTEGER,
    status       TEXT,
    PRIMARY KEY (warehouse_id, code)
);

CREATE TABLE IF NOT EXISTS balance (
    warehouse_id    TEXT REFERENCES depot(id),
    sku             TEXT,
    on_hand_milli   INTEGER NOT NULL,
    reserved_milli  INTEGER DEFAULT 0 NOT NULL,
    blocked_milli   INTEGER DEFAULT 0 NOT NULL,
    cost            INTEGER NOT NULL,
    reorder_milli   INTEGER NOT NULL,
    bin             TEXT NOT NULL,
    last_counted    TEXT,
    modified_at     TEXT,
    PRIMARY KEY (warehouse_id, sku)
);

CREATE INDEX IF NOT EXISTS balance_bin ON balance(warehouse_id,bin,sku);

CREATE TABLE IF NOT EXISTS lot (
    id            TEXT PRIMARY KEY,
    warehouse_id  TEXT REFERENCES depot(id),
    sku           TEXT,
    batch         TEXT,
    qty_milli     INTEGER,
    start_milli   INTEGER,
    bin           TEXT NOT NULL,
    expires       TEXT,
    status        TEXT NOT NULL,
    received_at   TEXT NOT NULL,
    receipt       TEXT,
    cost          INTEGER,
    made          TEXT,
    supplier_id   TEXT,
    grade         TEXT,
    inspection_id TEXT
);

CREATE INDEX IF NOT EXISTS lot_pick ON lot(warehouse_id,sku,status,expires,received_at);
CREATE INDEX IF NOT EXISTS lot_origin ON lot(receipt,sku);
CREATE INDEX IF NOT EXISTS lot_location ON lot(warehouse_id,bin);
CREATE INDEX IF NOT EXISTS lot_batch ON lot(batch,sku);

CREATE TABLE IF NOT EXISTS movement (
    id TEXT PRIMARY KEY,
    warehouse_id  TEXT REFERENCES depot(id),
    sku           TEXT,
    kind          TEXT NOT NULL,
    delta_milli   INTEGER NOT NULL,
    balance_milli INTEGER NOT NULL,
    cost          INTEGER,
    ref           TEXT,
    batch         TEXT,
    reason        TEXT,
    operator      TEXT,
    created_at    TEXT
);

CREATE INDEX IF NOT EXISTS mv_detail ON movement(warehouse_id,sku,created_at);
CREATE INDEX IF NOT EXISTS mv_clock ON movement(warehouse_id,created_at DESC);
CREATE INDEX IF NOT EXISTS mv_ref ON movement(ref);

CREATE TABLE IF NOT EXISTS trace (
    movement_id TEXT REFERENCES movement(id),
    position INTEGER,
    lot_id TEXT,
    batch TEXT,
    bin TEXT,
    cost INTEGER,
    qty_milli INTEGER,
    expires TEXT,
    PRIMARY KEY(movement_id, position)
);

CREATE INDEX IF NOT EXISTS trace_lot ON trace(lot_id);

CREATE TABLE IF NOT EXISTS transfer (
    id TEXT PRIMARY KEY,
    warehouse_id TEXT REFERENCES depot(id),
    to_warehouse_id TEXT REFERENCES depot(id),
    operator TEXT,
    status TEXT,
    created_at TEXT NOT NULL,
    received_at TEXT,
    received_by TEXT,
    reference TEXT,
    courier TEXT,
    reason TEXT,
    notes TEXT
);

CREATE INDEX IF NOT EXISTS transfer_by_origin ON transfer(warehouse_id,created_at);
CREATE INDEX IF NOT EXISTS transfer_by_destination ON transfer(to_warehouse_id,created_at);

CREATE TABLE IF NOT EXISTS transfer_item (
    transfer_id TEXT REFERENCES transfer(id),
    position INTEGER,
    sku TEXT,
    qty_milli INTEGER,
    received_milli INTEGER DEFAULT 0,
    rejected_milli INTEGER DEFAULT 0,
    sender_movement TEXT,
    receiver_movement TEXT,
    cost INTEGER,
    PRIMARY KEY(transfer_id,position)
);

CREATE TABLE IF NOT EXISTS cycle (
    id TEXT PRIMARY KEY,
    warehouse_id TEXT REFERENCES depot(id),
    operator TEXT NOT NULL,
    title TEXT NOT NULL,
    kind TEXT,
    bin TEXT,
    scope TEXT,
    status TEXT,
    opened_at TEXT,
    closed_at TEXT,
    signed_by TEXT
);

CREATE TABLE IF NOT EXISTS cycle_position (
    cycle_id TEXT REFERENCES cycle(id),
    sku TEXT,
    book_milli INTEGER NOT NULL,
    actual_milli INTEGER,
    recount_milli INTEGER,
    first_by TEXT,
    second_by TEXT,
    cost INTEGER NOT NULL,
    memo TEXT,
    updated_at TEXT,
    PRIMARY KEY(cycle_id,sku)
);

CREATE TABLE IF NOT EXISTS hold (
    id TEXT PRIMARY KEY,
    warehouse_id TEXT REFERENCES depot(id),
    sku TEXT NOT NULL,
    ref TEXT NOT NULL,
    channel TEXT,
    qty_milli INTEGER NOT NULL,
    used_milli INTEGER DEFAULT 0,
    released_milli INTEGER DEFAULT 0,
    status TEXT NOT NULL,
    created_at TEXT,
    updated_at TEXT,
    expires_at TEXT
);

CREATE INDEX IF NOT EXISTS hold_ref ON hold(ref);
CREATE INDEX IF NOT EXISTS hold_wh ON hold(warehouse_id,status,sku);

CREATE TABLE IF NOT EXISTS condition_log (
    id TEXT PRIMARY KEY,
    lot_id TEXT REFERENCES lot(id),
    previous TEXT,
    status TEXT,
    reason TEXT,
    operator TEXT,
    created_at TEXT
);

CREATE TABLE IF NOT EXISTS putaway (
    id TEXT PRIMARY KEY,
    warehouse_id TEXT REFERENCES depot(id),
    lot_id TEXT REFERENCES lot(id),
    origin TEXT,
    destination TEXT,
    qty_milli INTEGER,
    created_at TEXT,
    operator TEXT,
    target_lot TEXT
);
