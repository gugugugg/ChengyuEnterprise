CREATE TABLE IF NOT EXISTS remote_order (
    id TEXT PRIMARY KEY,
    store_id TEXT NOT NULL,
    warehouse_id TEXT NOT NULL,
    region TEXT NOT NULL,
    stage TEXT,
    version INTEGER,
    invoice TEXT,
    issued TEXT,
    changed TEXT,
    due_at TEXT,
    warehouse_state TEXT,
    channel TEXT,
    member_id TEXT,
    operator TEXT,
    cash_account TEXT,
    shipping INTEGER,
    earned INTEGER,
    cost INTEGER,
    settlement INTEGER,
    contact TEXT,
    details TEXT
);
CREATE INDEX IF NOT EXISTS remote_stage ON remote_order(store_id,stage,due_at);
CREATE INDEX IF NOT EXISTS web_member ON remote_order(member_id,issued);
CREATE TABLE IF NOT EXISTS remote_item (
    order_id TEXT REFERENCES remote_order(id),
    position INTEGER,
    warehouse_id TEXT,
    sku TEXT,
    qty_milli INTEGER,
    reservation TEXT,
    picked INTEGER DEFAULT 0,
    posted INTEGER DEFAULT 0,
    movement TEXT,
    updated_at TEXT,
    PRIMARY KEY(order_id,position)
);
CREATE INDEX IF NOT EXISTS web_hold ON remote_item(reservation);

CREATE TABLE IF NOT EXISTS regional_upload (
    seq INTEGER PRIMARY KEY,
    envelope TEXT UNIQUE,
    store_id TEXT,
    kind TEXT,
    ref TEXT,
    business_day TEXT,
    revision INTEGER,
    legacy_id TEXT,
    archived TEXT,
    forwarded TEXT,
    payload TEXT,
    last_error TEXT,
    attempts INTEGER DEFAULT 0
);
CREATE INDEX IF NOT EXISTS regional_pending ON regional_upload(store_id,forwarded,seq);
CREATE TABLE IF NOT EXISTS web_activity (
    seq INTEGER PRIMARY KEY,
    order_id TEXT,
    store_id TEXT,
    kind TEXT,
    recorded TEXT,
    caller TEXT,
    state TEXT,
    change_from TEXT,
    change_to TEXT,
    reference TEXT,
    amount INTEGER,
    remarks TEXT
);
CREATE INDEX IF NOT EXISTS web_order_log ON web_activity(order_id,seq);

CREATE TABLE IF NOT EXISTS delivery_note (
    id TEXT PRIMARY KEY,
    origin TEXT,
    destination TEXT,
    order_id TEXT,
    tracking TEXT,
    warehouse_id TEXT,
    issued TEXT,
    issued_by TEXT,
    dismissed TEXT,
    settled TEXT,
    currency TEXT,
    channel TEXT,
    route_id TEXT,
    recipient TEXT,
    receiver_phone TEXT,
    address TEXT,
    weight_grams INTEGER,
    fee INTEGER,
    status TEXT NOT NULL DEFAULT 'ready'
);
CREATE INDEX IF NOT EXISTS waybill_ref ON delivery_note(order_id);
CREATE INDEX IF NOT EXISTS waybill_tracking ON delivery_note(tracking);
