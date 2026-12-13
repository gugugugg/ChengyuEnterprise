CREATE TABLE IF NOT EXISTS peripheral (
    id TEXT PRIMARY KEY,
    store_id TEXT NOT NULL,
    name TEXT,
    kind TEXT,
    serial TEXT,
    model TEXT,
    port TEXT,
    status TEXT,
    revision INTEGER,
    registered_at TEXT,
    updated_at TEXT,
    profile TEXT
);
CREATE INDEX IF NOT EXISTS peripheral_kind ON peripheral(store_id,kind);
CREATE TABLE IF NOT EXISTS device_setting (
    key TEXT PRIMARY KEY,
    payload TEXT,
    updated_at TEXT
);
CREATE TABLE IF NOT EXISTS operation (
    id TEXT PRIMARY KEY,
    device_id TEXT,
    kind TEXT,
    operation TEXT,
    result TEXT,
    request_ref TEXT,
    happened TEXT,
    detail TEXT,
    operator TEXT
);
CREATE INDEX IF NOT EXISTS device_history ON operation(device_id,happened DESC);
CREATE TABLE IF NOT EXISTS print_queue (
    id TEXT PRIMARY KEY,
    store_id TEXT,
    printer TEXT,
    order_id TEXT,
    template TEXT,
    source TEXT,
    copies INTEGER,
    printed INTEGER DEFAULT 0,
    status TEXT,
    text TEXT,
    attempts INTEGER DEFAULT 0,
    sends INTEGER DEFAULT 0,
    reason TEXT,
    created_at TEXT,
    due_at TEXT,
    completed_at TEXT,
    last_error TEXT,
    operator TEXT
);
CREATE INDEX IF NOT EXISTS queued_receipts ON print_queue(printer,status,created_at);
CREATE INDEX IF NOT EXISTS queue_reference ON print_queue(order_id,template);

CREATE TABLE IF NOT EXISTS paper_log (
    seq INTEGER PRIMARY KEY,
    print_id TEXT,
    printer TEXT,
    copy_index INTEGER,
    receipt TEXT,
    body TEXT,
    at_time TEXT,
    length_mm INTEGER,
    serial TEXT,
    state TEXT,
    reprint INTEGER DEFAULT 0
);
CREATE INDEX IF NOT EXISTS paper_job ON paper_log(print_id);
CREATE INDEX IF NOT EXISTS paper_printer ON paper_log(printer,at_time);

CREATE TABLE IF NOT EXISTS scale_key (
    device_id TEXT,
    plu INTEGER,
    sku TEXT,
    name TEXT,
    tare_grams INTEGER,
    unit TEXT,
    price INTEGER,
    mode TEXT,
    pack_label TEXT,
    pack_until INTEGER,
    changed_at TEXT,
    PRIMARY KEY(device_id,plu)
);
CREATE TABLE IF NOT EXISTS weight_slip (
    id TEXT PRIMARY KEY,
    device_id TEXT,
    sku TEXT,
    plu INTEGER,
    name TEXT,
    tare_grams INTEGER,
    gross_grams INTEGER,
    qty_milli INTEGER,
    price INTEGER,
    amount INTEGER,
    barcode TEXT,
    mode TEXT,
    created_at TEXT,
    best_before TEXT,
    sold_at TEXT,
    ticket TEXT
);
CREATE INDEX IF NOT EXISTS scale_label ON weight_slip(barcode,created_at);
CREATE TABLE IF NOT EXISTS scale_audit (
    id TEXT PRIMARY KEY,
    device_id TEXT,
    expected_grams INTEGER,
    indicated_grams INTEGER,
    actual_grams INTEGER,
    tolerance INTEGER,
    passed INTEGER,
    operator TEXT,
    created_at TEXT
);
CREATE TABLE IF NOT EXISTS scan_batch (
    id TEXT PRIMARY KEY,
    device_id TEXT,
    operator TEXT,
    action TEXT,
    ref TEXT,
    status TEXT,
    started_at TEXT,
    closed_at TEXT,
    units INTEGER DEFAULT 0,
    amount INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS scan (
    id TEXT PRIMARY KEY,
    scan_id TEXT,
    device_id TEXT,
    sequence INTEGER,
    raw TEXT,
    code TEXT,
    sku TEXT,
    qty_milli INTEGER,
    amount INTEGER,
    status TEXT,
    label_id TEXT,
    at_time TEXT
);
CREATE INDEX IF NOT EXISTS batch_scans ON scan(scan_id,sequence);

CREATE TABLE IF NOT EXISTS settlement_request (
    id TEXT PRIMARY KEY,
    order_id TEXT,
    method TEXT,
    amount INTEGER,
    action TEXT,
    local_state TEXT,
    authorisation TEXT,
    device TEXT,
    received INTEGER,
    request_time TEXT,
    finish_time TEXT,
    operator TEXT,
    original_id TEXT
);
CREATE INDEX IF NOT EXISTS operator_trades ON settlement_request(order_id,action);
CREATE TABLE IF NOT EXISTS paper_roll (
    id TEXT PRIMARY KEY,
    serial TEXT,
    installed TEXT,
    replaced TEXT,
    length_mm INTEGER,
    left_mm INTEGER,
    name TEXT,
    reason TEXT
);
CREATE INDEX IF NOT EXISTS current_paper_roll ON paper_roll(serial,installed DESC);
