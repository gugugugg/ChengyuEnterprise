CREATE TABLE IF NOT EXISTS refund (
    id TEXT PRIMARY KEY,
    order_id TEXT NOT NULL REFERENCES ticket(id),
    store_id TEXT NOT NULL,
    sale_store TEXT NOT NULL,
    shift_id TEXT,
    operator TEXT,
    member_id TEXT,
    method TEXT,
    amount INTEGER,
    tax INTEGER,
    credit_points INTEGER DEFAULT 0,
    debit_points INTEGER DEFAULT 0,
    currency TEXT,
    reason TEXT,
    status TEXT,
    created_at TEXT,
    business_date TEXT,
    disposition TEXT,
    service_id TEXT
);
CREATE INDEX IF NOT EXISTS refund_ticket ON refund(order_id,created_at);
CREATE INDEX IF NOT EXISTS refund_clock ON refund(store_id,business_date,created_at DESC);
CREATE INDEX IF NOT EXISTS refund_member ON refund(member_id,created_at);

CREATE TABLE IF NOT EXISTS refund_detail (
    refund_id TEXT REFERENCES refund(id),
    position INTEGER,
    original_position INTEGER,
    sku TEXT,
    name TEXT,
    qty_milli INTEGER,
    amount INTEGER,
    tax INTEGER,
    cost INTEGER,
    batch TEXT,
    kind TEXT,
    movement TEXT,
    PRIMARY KEY (refund_id,position)
);

CREATE TABLE IF NOT EXISTS refund_channel (
    refund_id TEXT REFERENCES refund(id),
    position INTEGER,
    method TEXT,
    amount INTEGER,
    reference TEXT,
    PRIMARY KEY(refund_id,position)
);

CREATE TABLE IF NOT EXISTS service_case (
    id TEXT PRIMARY KEY,
    store_id TEXT NOT NULL,
    order_id TEXT REFERENCES ticket(id),
    customer TEXT,
    contact TEXT,
    kind TEXT,
    reason TEXT,
    status TEXT,
    assigned TEXT,
    created_at TEXT,
    updated_at TEXT,
    due_at TEXT,
    source TEXT,
    resolution TEXT,
    refund_id TEXT,
    replacement_id TEXT
);

CREATE TABLE IF NOT EXISTS service_line (
    case_id TEXT REFERENCES service_case(id),
    position INTEGER,
    sku TEXT,
    original_position INTEGER,
    qty_milli INTEGER,
    condition TEXT,
    requested INTEGER,
    PRIMARY KEY(case_id,position)
);

CREATE TABLE IF NOT EXISTS case_event (
    id TEXT PRIMARY KEY,
    case_id TEXT REFERENCES service_case(id),
    status TEXT,
    action TEXT,
    operator TEXT,
    message TEXT,
    created_at TEXT
);
CREATE INDEX IF NOT EXISTS case_event_record ON case_event(case_id,created_at);

CREATE TABLE IF NOT EXISTS receipt_update (
    id TEXT PRIMARY KEY,
    ticket_id TEXT NOT NULL REFERENCES ticket(id),
    kind TEXT,
    old_value TEXT,
    new_value TEXT,
    reason TEXT,
    operator TEXT,
    created_at TEXT
);

CREATE TABLE IF NOT EXISTS exchange_order (
    id TEXT PRIMARY KEY,
    store_id TEXT,
    original_id TEXT REFERENCES ticket(id),
    refund_id TEXT REFERENCES refund(id),
    replacement_id TEXT REFERENCES ticket(id),
    returned INTEGER,
    charged INTEGER,
    difference INTEGER,
    method TEXT,
    created_at TEXT
);

CREATE TABLE IF NOT EXISTS transaction_event (
    seq INTEGER PRIMARY KEY,
    ticket_id TEXT NOT NULL REFERENCES ticket(id),
    action TEXT NOT NULL,
    store_id TEXT,
    operator TEXT,
    tag TEXT,
    happened TEXT,
    value INTEGER,
    related_id TEXT,
    description TEXT
);
CREATE INDEX IF NOT EXISTS events_on_ticket ON transaction_event(ticket_id,seq);
