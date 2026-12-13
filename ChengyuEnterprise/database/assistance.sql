CREATE TABLE IF NOT EXISTS agency_operation (
    seq INTEGER PRIMARY KEY,
    outlet TEXT,
    home TEXT,
    receipt TEXT,
    role TEXT,
    source TEXT,
    issuer TEXT,
    reference TEXT,
    submitted TEXT,
    notes TEXT,
    result TEXT
);
CREATE INDEX IF NOT EXISTS agency_op_branch ON agency_operation(outlet,seq);

CREATE TABLE IF NOT EXISTS agency_notice (
    id TEXT PRIMARY KEY,
    store_id TEXT,
    run_id TEXT REFERENCES handoff(id),
    label TEXT,
    effective TEXT,
    valid_until TEXT,
    comparison TEXT,
    state TEXT,
    checked_at TEXT,
    notice TEXT
);

CREATE TABLE IF NOT EXISTS agency_copy (
    id TEXT PRIMARY KEY,
    store_id TEXT,
    original TEXT,
    mandate TEXT,
    ticket TEXT,
    local_case TEXT,
    operator TEXT,
    created_at TEXT,
    status TEXT,
    checked_at TEXT,
    valid_through TEXT,
    amount INTEGER,
    currency TEXT,
    document TEXT,
    refund_id TEXT REFERENCES refund(id),
    voucher TEXT REFERENCES voucher(id),
    transmitted TEXT
);
CREATE INDEX IF NOT EXISTS agency_receptions ON agency_copy(store_id,status,created_at);
CREATE INDEX IF NOT EXISTS agency_ticket ON agency_copy(ticket);

CREATE TABLE IF NOT EXISTS agency_post (
    id TEXT PRIMARY KEY,
    store_id TEXT,
    kind TEXT,
    number TEXT,
    reference TEXT,
    amount INTEGER,
    payload TEXT,
    status TEXT,
    operator TEXT,
    created_at TEXT,
    sent_at TEXT,
    sends INTEGER DEFAULT 0,
    answer TEXT,
    comments TEXT
);
CREATE INDEX IF NOT EXISTS agency_pending ON agency_post(store_id,status,created_at);

CREATE TABLE IF NOT EXISTS agency_entry (
    agreement TEXT,
    kind TEXT,
    store_id TEXT,
    party TEXT,
    amount INTEGER,
    currency TEXT,
    business_day TEXT,
    voucher TEXT,
    post TEXT,
    operator TEXT,
    PRIMARY KEY(agreement,kind)
);

CREATE TABLE IF NOT EXISTS agency_inspection (
    id TEXT PRIMARY KEY,
    outlet TEXT,
    original TEXT,
    document TEXT,
    incoming TEXT,
    clerk TEXT,
    receive_at TEXT,
    state TEXT,
    memo TEXT,
    inspection TEXT,
    ticket TEXT,
    handling TEXT,
    closed_at TEXT,
    refund_no TEXT
);
CREATE INDEX IF NOT EXISTS receiving_office ON agency_inspection(outlet,state);
CREATE INDEX IF NOT EXISTS receiving_document ON agency_inspection(document);
CREATE TABLE IF NOT EXISTS agency_parcel (
    batch TEXT,
    line INTEGER,
    original INTEGER,
    sku TEXT,
    qty_milli INTEGER,
    received_milli INTEGER,
    article TEXT,
    unit TEXT,
    appearance TEXT,
    result TEXT,
    lot TEXT,
    made_on TEXT,
    expires TEXT,
    notes TEXT,
    PRIMARY KEY(batch,line)
);
CREATE TABLE IF NOT EXISTS agency_memo (
    seq INTEGER PRIMARY KEY,
    batch TEXT,
    clerk TEXT,
    occurred TEXT,
    topic TEXT,
    before_state TEXT,
    after_state TEXT,
    comments TEXT
);
