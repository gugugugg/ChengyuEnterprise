CREATE TABLE IF NOT EXISTS vendor (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    region TEXT,
    contact TEXT,
    phone TEXT,
    terms INTEGER NOT NULL,
    status TEXT DEFAULT 'active',
    address TEXT,
    tax_no TEXT,
    lead_days INTEGER,
    freight_threshold INTEGER,
    minimum_order INTEGER,
    grade TEXT DEFAULT 'B',
    currency TEXT DEFAULT 'CNY',
    updated_at TEXT
);

CREATE TABLE IF NOT EXISTS supply_term (
    id TEXT PRIMARY KEY,
    supplier_id TEXT REFERENCES vendor(id),
    sku TEXT REFERENCES item(sku),
    start TEXT,
    end TEXT,
    price INTEGER,
    min_milli INTEGER,
    pack INTEGER,
    delivery_days INTEGER,
    priority INTEGER,
    status TEXT
);
CREATE INDEX IF NOT EXISTS term_dates ON supply_term(supplier_id,sku,start,end);

CREATE TABLE IF NOT EXISTS purchase (
    id TEXT PRIMARY KEY,
    warehouse_id TEXT,
    supplier_id TEXT REFERENCES vendor(id),
    supplier_name TEXT,
    status TEXT,
    created_at TEXT NOT NULL,
    expected TEXT,
    delivered_at TEXT,
    operator TEXT,
    total INTEGER,
    freight INTEGER,
    discount INTEGER,
    received_cost INTEGER DEFAULT 0,
    ref TEXT,
    notes TEXT,
    reason TEXT,
    currency TEXT,
    terms INTEGER
);
CREATE INDEX IF NOT EXISTS po_supplier ON purchase(supplier_id,created_at DESC);
CREATE INDEX IF NOT EXISTS po_loc ON purchase(warehouse_id,created_at DESC);

CREATE TABLE IF NOT EXISTS purchase_line (
    purchase_id TEXT REFERENCES purchase(id),
    position INTEGER NOT NULL,
    sku TEXT REFERENCES item(sku),
    qty_milli INTEGER,
    received_milli INTEGER DEFAULT 0,
    rejected_milli INTEGER DEFAULT 0,
    returned_milli INTEGER DEFAULT 0,
    cost INTEGER NOT NULL,
    total INTEGER,
    expected TEXT,
    agreement TEXT,
    PRIMARY KEY(purchase_id,position)
);
CREATE INDEX IF NOT EXISTS po_sku ON purchase_line(sku,purchase_id);

CREATE TABLE IF NOT EXISTS goods_note (
    id TEXT PRIMARY KEY,
    purchase_id TEXT REFERENCES purchase(id),
    warehouse_id TEXT,
    supplier_id TEXT,
    operator TEXT,
    created_at TEXT,
    carrier TEXT,
    waybill TEXT,
    accepted_cost INTEGER DEFAULT 0,
    rejected_cost INTEGER DEFAULT 0,
    ref TEXT
);
CREATE INDEX IF NOT EXISTS grn_po ON goods_note(purchase_id);

CREATE TABLE IF NOT EXISTS goods_line (
    note_id TEXT REFERENCES goods_note(id),
    position INTEGER,
    po_index INTEGER,
    sku TEXT,
    qty_milli INTEGER,
    rejected_milli INTEGER,
    batch TEXT,
    expires TEXT,
    condition TEXT,
    reason TEXT,
    amount INTEGER,
    movement_id TEXT,
    PRIMARY KEY(note_id,position)
);

CREATE TABLE IF NOT EXISTS vendor_claim (
    id TEXT PRIMARY KEY,
    purchase_id TEXT REFERENCES purchase(id),
    sku TEXT,
    position INTEGER,
    lot_id TEXT,
    supplier_id TEXT,
    warehouse_id TEXT,
    reason TEXT,
    qty_milli INTEGER,
    amount INTEGER,
    created_at TEXT,
    settled_at TEXT,
    method TEXT,
    operator TEXT,
    status TEXT
);
CREATE INDEX IF NOT EXISTS claim_by_po ON vendor_claim(purchase_id);
