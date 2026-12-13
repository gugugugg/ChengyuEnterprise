CREATE TABLE IF NOT EXISTS shift (
    id TEXT PRIMARY KEY,
    store_id TEXT,
    operator TEXT NOT NULL,
    opening INTEGER,
    status TEXT NOT NULL,
    opened_at TEXT,
    closed_at TEXT,
    sales INTEGER DEFAULT 0,
    refunds INTEGER DEFAULT 0,
    tickets INTEGER DEFAULT 0,
    expected_cash INTEGER NOT NULL,
    actual_cash INTEGER,
    cash_in INTEGER DEFAULT 0,
    cash_out INTEGER DEFAULT 0,
    note TEXT
);

CREATE UNIQUE INDEX IF NOT EXISTS active_shift ON shift(store_id) WHERE status='open';
CREATE INDEX IF NOT EXISTS shifts_by_time ON shift(opened_at DESC);
CREATE TABLE IF NOT EXISTS float_event (
    id          TEXT PRIMARY KEY,
    shift_id    TEXT REFERENCES shift(id),
    direction   TEXT,
    operator    TEXT,
    amount      INTEGER,
    receipt     TEXT,
    reason      TEXT,
    created_at  TEXT
);

CREATE TABLE IF NOT EXISTS hold (
    id         TEXT PRIMARY KEY,
    store_id   TEXT,
    shift_id   TEXT,
    name       TEXT,
    payload    TEXT,
    created_at TEXT
);
