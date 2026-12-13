CREATE TABLE IF NOT EXISTS ticket (
    id TEXT PRIMARY KEY,
    store_id TEXT NOT NULL,
    shift_id TEXT,
    operator TEXT,
    member_id TEXT,
    status TEXT,
    source TEXT NOT NULL DEFAULT 'pos',
    currency TEXT,
    gross INTEGER NOT NULL,
    discount INTEGER NOT NULL,
    net INTEGER NOT NULL,
    tax INTEGER NOT NULL,
    ex_tax INTEGER NOT NULL,
    change INTEGER DEFAULT 0,
    refunded INTEGER DEFAULT 0,
    points_used INTEGER DEFAULT 0,
    offers TEXT,
    coupon TEXT,
    created_at TEXT,
    business_date TEXT
);

CREATE INDEX IF NOT EXISTS ticket_store_day ON ticket(store_id, business_date, created_at DESC);
CREATE INDEX IF NOT EXISTS ticket_store_clock ON ticket(store_id, created_at DESC);
CREATE INDEX IF NOT EXISTS ticket_member_clock ON ticket(member_id, created_at DESC);
CREATE INDEX IF NOT EXISTS ticket_shift ON ticket(shift_id);
CREATE INDEX IF NOT EXISTS ticket_status ON ticket(status, created_at DESC);
CREATE INDEX IF NOT EXISTS ticket_clock ON ticket(created_at DESC);

CREATE TABLE IF NOT EXISTS receipt_row (
    ticket_id TEXT REFERENCES ticket(id),
    position INTEGER NOT NULL,
    sku TEXT NOT NULL,
    barcode TEXT,
    name TEXT NOT NULL,
    unit TEXT NOT NULL,
    qty_milli INTEGER NOT NULL,
    returned_milli INTEGER DEFAULT 0,
    price INTEGER NOT NULL,
    cost INTEGER NOT NULL,
    tax_bp INTEGER,
    discount_bp INTEGER,
    gross INTEGER,
    discount INTEGER,
    net INTEGER,
    tax INTEGER,
    ex_tax INTEGER,
    returned_amount INTEGER DEFAULT 0,
    PRIMARY KEY(ticket_id,position)
);

CREATE INDEX IF NOT EXISTS receipt_row_sku ON receipt_row(sku,ticket_id);
CREATE TABLE IF NOT EXISTS tender (
    ticket_id TEXT NOT NULL REFERENCES ticket(id),
    position INTEGER NOT NULL,
    method TEXT,
    amount INTEGER,
    reference TEXT,
    PRIMARY KEY (ticket_id, position)
);

CREATE INDEX IF NOT EXISTS tender_method ON tender(method, ticket_id);
