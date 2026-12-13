CREATE TABLE IF NOT EXISTS wv_batch (
    id TEXT PRIMARY KEY,
    store_id TEXT,
    warehouse_id TEXT,
    owner TEXT,
    label TEXT,
    destination TEXT,
    due TEXT,
    mode TEXT,
    state TEXT NOT NULL,
    created_at TEXT,
    released_at TEXT,
    finished_at TEXT,
    closed_by TEXT,
    note TEXT,
    revision INTEGER DEFAULT 1,
    capacity INTEGER,
    keep_days INTEGER,
    journey INTEGER
);
CREATE INDEX IF NOT EXISTS wv_batch_stage ON wv_batch(warehouse_id,state,created_at);
CREATE TABLE IF NOT EXISTS wv_order (
    wave TEXT REFERENCES wv_batch(id),
    order_id TEXT REFERENCES remote_order(id),
    position INTEGER NOT NULL,
    delivery TEXT,
    address TEXT,
    recipient TEXT,
    point TEXT,
    priority INTEGER,
    gross_grams INTEGER,
    starts TEXT,
    ends TEXT,
    state TEXT,
    lane TEXT,
    cube TEXT,
    checked_by TEXT,
    checked_at TEXT,
    released TEXT,
    remarks TEXT,
    PRIMARY KEY(wave,order_id)
);
CREATE INDEX IF NOT EXISTS wv_order_staged ON wv_order(order_id,state);
CREATE TABLE IF NOT EXISTS wv_pick (
    id TEXT PRIMARY KEY,
    wave TEXT,
    order_id TEXT,
    position INTEGER,
    storage TEXT,
    section TEXT,
    bin TEXT,
    route INTEGER,
    sku TEXT,
    batch TEXT,
    expires TEXT,
    lot TEXT,
    quantity INTEGER,
    picked INTEGER DEFAULT 0,
    sorted INTEGER DEFAULT 0,
    mass INTEGER,
    memo TEXT,
    owner TEXT,
    updated TEXT,
    reason TEXT,
    original_bin TEXT,
    original_lot TEXT,
    replacement INTEGER DEFAULT 0,
    FOREIGN KEY(wave,order_id) REFERENCES wv_order(wave,order_id)
);
CREATE INDEX IF NOT EXISTS wv_pick_walk ON wv_pick(wave,section,bin,sku);
CREATE INDEX IF NOT EXISTS wv_rank ON wv_pick(wave,order_id,position);
CREATE INDEX IF NOT EXISTS wv_reserved ON wv_pick(lot);
CREATE TABLE IF NOT EXISTS wv_tote (
    id TEXT PRIMARY KEY,
    wave TEXT,
    order_id TEXT,
    label TEXT,
    storage TEXT,
    max_grams INTEGER,
    tare INTEGER,
    state TEXT,
    checker TEXT,
    scan_code TEXT,
    weight INTEGER,
    loaded_at TEXT,
    staged_at TEXT,
    area TEXT,
    output TEXT,
    FOREIGN KEY(wave,order_id) REFERENCES wv_order(wave,order_id)
);
CREATE TABLE IF NOT EXISTS wv_sorted (
    tote TEXT REFERENCES wv_tote(id),
    assignment TEXT REFERENCES wv_pick(id),
    operator TEXT,
    placed_at TEXT,
    quantity INTEGER,
    mass INTEGER,
    PRIMARY KEY(tote,assignment)
);
CREATE TABLE IF NOT EXISTS wv_log (
    seq INTEGER PRIMARY KEY,
    wave TEXT REFERENCES wv_batch(id),
    action TEXT NOT NULL,
    source TEXT,
    device TEXT,
    operation TEXT,
    operator TEXT,
    object TEXT,
    quantity INTEGER,
    details TEXT,
    created TEXT
);
CREATE INDEX IF NOT EXISTS wv_operations ON wv_log(wave,seq);
CREATE TABLE IF NOT EXISTS wv_task (
    wave TEXT REFERENCES wv_batch(id),
    section TEXT,
    badge TEXT,
    operator TEXT,
    route_no INTEGER,
    started TEXT,
    finished TEXT,
    changed TEXT,
    status TEXT,
    PRIMARY KEY(wave,section)
);
CREATE TABLE IF NOT EXISTS wv_short (
    id TEXT PRIMARY KEY,
    wave TEXT REFERENCES wv_batch(id),
    assignment TEXT REFERENCES wv_pick(id),
    order_id TEXT,
    sku TEXT,
    bin TEXT,
    state TEXT,
    missing INTEGER,
    found INTEGER,
    requester TEXT,
    reason TEXT,
    handling TEXT,
    filed TEXT,
    resolved TEXT,
    agent TEXT,
    alternative TEXT,
    note TEXT
);
CREATE INDEX IF NOT EXISTS wv_resolution ON wv_short(wave,order_id,state);
CREATE TABLE IF NOT EXISTS pickup_station (
    id TEXT PRIMARY KEY,
    store_id TEXT,
    name TEXT,
    location TEXT,
    open_time TEXT,
    close_time TEXT,
    cooling INTEGER,
    status TEXT,
    owner TEXT,
    mobile TEXT,
    comments TEXT,
    updated TEXT
);
CREATE TABLE IF NOT EXISTS pickup_cell (
    station TEXT REFERENCES pickup_station(id),
    code TEXT,
    store_id TEXT,
    storage TEXT,
    capacity INTEGER,
    location TEXT,
    status TEXT,
    held_for TEXT,
    last_opened TEXT,
    released TEXT,
    note TEXT,
    PRIMARY KEY(station,code)
);
CREATE TABLE IF NOT EXISTS pickup_job (
    id TEXT PRIMARY KEY,
    store_id TEXT,
    order_id TEXT,
    station TEXT,
    channel TEXT,
    customer TEXT,
    requested TEXT,
    due TEXT,
    position INTEGER,
    state TEXT,
    placed TEXT,
    expiry TEXT,
    rescheduled INTEGER DEFAULT 0,
    claimant TEXT,
    completed TEXT,
    closed_by TEXT,
    on_hold INTEGER DEFAULT 0,
    note TEXT
);
CREATE INDEX IF NOT EXISTS pu_order ON pickup_job(order_id);
CREATE INDEX IF NOT EXISTS pu_due ON pickup_job(station,state,due);
CREATE TABLE IF NOT EXISTS pickup_piece (
    job TEXT REFERENCES pickup_job(id),
    line INTEGER,
    box TEXT,
    station TEXT,
    code TEXT,
    storage TEXT,
    grams INTEGER,
    arrived TEXT,
    collected TEXT,
    operator TEXT,
    disposition TEXT,
    PRIMARY KEY(job,line)
);
CREATE TABLE IF NOT EXISTS pickup_event (
    seq INTEGER PRIMARY KEY,
    job TEXT REFERENCES pickup_job(id),
    moment TEXT,
    type TEXT,
    actor TEXT,
    station TEXT,
    box TEXT,
    reason TEXT,
    record TEXT
);
CREATE INDEX IF NOT EXISTS pu_log ON pickup_event(job,seq);
CREATE TABLE IF NOT EXISTS pickup_visit (
    id TEXT PRIMARY KEY,
    job TEXT REFERENCES pickup_job(id),
    station TEXT,
    number INTEGER,
    business_day TEXT,
    counter TEXT,
    state TEXT,
    caller TEXT,
    queued TEXT,
    called TEXT,
    collected TEXT,
    service_seconds INTEGER,
    waiting_seconds INTEGER,
    notes TEXT
);
CREATE INDEX IF NOT EXISTS pu_dispatch ON pickup_visit(station,business_day,number);
