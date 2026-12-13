CREATE TABLE IF NOT EXISTS plan_rule (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    warehouse_id TEXT,
    category TEXT,
    sku TEXT,
    supplier_id TEXT,
    method TEXT,
    history_days INTEGER,
    lead_days INTEGER,
    review_days INTEGER,
    trend_bp INTEGER,
    safety_bp INTEGER,
    season_bp INTEGER,
    face_milli INTEGER,
    pack_milli INTEGER,
    minimum_milli INTEGER,
    maximum_milli INTEGER,
    use_store_count INTEGER,
    starts TEXT NOT NULL,
    ends TEXT,
    status TEXT NOT NULL,
    issued_at TEXT NOT NULL,
    issued_by TEXT NOT NULL,
    supersedes TEXT,
    comment TEXT
);
CREATE INDEX IF NOT EXISTS plan_rule_by_sku ON plan_rule(warehouse_id,sku,starts);
CREATE TABLE IF NOT EXISTS demand_notice (
    id TEXT PRIMARY KEY,
    warehouse_id TEXT NOT NULL,
    sku TEXT,
    category TEXT,
    store_id TEXT,
    date TEXT NOT NULL,
    kind TEXT NOT NULL,
    notes TEXT,
    open_minutes INTEGER,
    normal_minutes INTEGER,
    stockout_minutes INTEGER,
    lost_milli INTEGER,
    event_bp INTEGER,
    adjust_milli INTEGER,
    state TEXT NOT NULL,
    updated TEXT NOT NULL,
    clerk TEXT
);
CREATE INDEX IF NOT EXISTS demand_notice_day ON demand_notice(warehouse_id,date,sku);
CREATE TABLE IF NOT EXISTS supply_plan (
    id TEXT PRIMARY KEY,
    warehouse_id TEXT NOT NULL,
    as_of TEXT NOT NULL,
    name TEXT NOT NULL,
    currency TEXT NOT NULL,
    stage TEXT NOT NULL,
    category TEXT,
    supplier TEXT,
    ceiling INTEGER,
    author TEXT NOT NULL,
    created TEXT NOT NULL,
    updated TEXT NOT NULL,
    revision INTEGER NOT NULL DEFAULT 1,
    options TEXT NOT NULL,
    reason TEXT,
    requested TEXT,
    approved TEXT,
    supervisor TEXT,
    signed_amount INTEGER,
    released TEXT,
    closed TEXT
);
CREATE INDEX IF NOT EXISTS supply_plan_by_warehouse ON supply_plan(warehouse_id,created);
CREATE TABLE IF NOT EXISTS supply_plan_row (
    plan_id TEXT REFERENCES supply_plan(id),
    position INTEGER NOT NULL,
    sku TEXT NOT NULL,
    name TEXT NOT NULL,
    unit TEXT NOT NULL,
    category TEXT,
    current_milli INTEGER,
    available_milli INTEGER,
    incoming_milli INTEGER,
    need_milli INTEGER,
    closing_milli INTEGER,
    coverage_days INTEGER,
    suggested_milli INTEGER,
    planned_milli INTEGER NOT NULL,
    from_warehouse TEXT,
    supplier TEXT,
    cost INTEGER,
    price INTEGER,
    pack_milli INTEGER,
    expected TEXT,
    source TEXT,
    selection TEXT NOT NULL,
    edited INTEGER NOT NULL DEFAULT 0,
    explanation TEXT,
    reference TEXT,
    issued_milli INTEGER NOT NULL DEFAULT 0,
    detail TEXT NOT NULL,
    PRIMARY KEY(plan_id,position)
);
CREATE INDEX IF NOT EXISTS supply_plan_sku ON supply_plan_row(sku,plan_id);

CREATE TABLE IF NOT EXISTS supply_action (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    plan_id TEXT NOT NULL REFERENCES supply_plan(id),
    position INTEGER,
    stamp TEXT NOT NULL,
    operator TEXT NOT NULL,
    action TEXT NOT NULL,
    note TEXT,
    previous TEXT,
    next TEXT
);

CREATE TABLE IF NOT EXISTS supply_release (
    id TEXT PRIMARY KEY,
    plan_id TEXT NOT NULL REFERENCES supply_plan(id),
    reference TEXT,
    office TEXT,
    supplier TEXT,
    warehouse_id TEXT,
    kind TEXT NOT NULL,
    currency TEXT NOT NULL,
    principal INTEGER NOT NULL,
    shipping INTEGER NOT NULL,
    total INTEGER NOT NULL,
    lines INTEGER NOT NULL,
    released_at TEXT NOT NULL,
    creator TEXT NOT NULL,
    status TEXT NOT NULL,
    received INTEGER,
    actual INTEGER,
    closed TEXT
);
CREATE INDEX IF NOT EXISTS supply_release_source ON supply_release(plan_id,reference);
CREATE TABLE IF NOT EXISTS supply_release_line (
    release_id TEXT REFERENCES supply_release(id),
    position INTEGER,
    origin INTEGER NOT NULL,
    sku TEXT NOT NULL,
    qty_milli INTEGER NOT NULL,
    cost INTEGER NOT NULL,
    amount INTEGER NOT NULL,
    accepted_milli INTEGER,
    refused_milli INTEGER,
    PRIMARY KEY(release_id,position)
);
CREATE TABLE IF NOT EXISTS schedule_evaluation (
    id TEXT PRIMARY KEY,
    warehouse_id TEXT NOT NULL,
    name TEXT NOT NULL,
    starts TEXT NOT NULL,
    ends TEXT NOT NULL,
    method TEXT,
    profile TEXT NOT NULL,
    author TEXT NOT NULL,
    created TEXT NOT NULL,
    summary TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS schedule_forecast (
    test_id TEXT REFERENCES schedule_evaluation(id),
    sku TEXT NOT NULL,
    method TEXT NOT NULL,
    date TEXT NOT NULL,
    request INTEGER NOT NULL,
    sold INTEGER NOT NULL,
    measured INTEGER,
    PRIMARY KEY(test_id,sku,method,date)
);
CREATE TABLE IF NOT EXISTS substitution (
    id TEXT PRIMARY KEY,
    warehouse_id TEXT,
    original TEXT NOT NULL,
    replacement TEXT NOT NULL,
    multiply INTEGER NOT NULL,
    divide INTEGER NOT NULL,
    allowed TEXT NOT NULL,
    kind TEXT NOT NULL,
    starts TEXT NOT NULL,
    ends TEXT,
    priority INTEGER,
    reason TEXT,
    author TEXT,
    status TEXT,
    updated TEXT
);
CREATE TABLE IF NOT EXISTS sourcing_event (
    id TEXT PRIMARY KEY,
    warehouse_id TEXT NOT NULL,
    plan_id TEXT,
    title TEXT NOT NULL,
    category TEXT,
    stage TEXT NOT NULL,
    pricing_day TEXT NOT NULL,
    close_at TEXT,
    currency TEXT NOT NULL,
    preference TEXT NOT NULL,
    funding_bp INTEGER,
    claim_tax INTEGER NOT NULL,
    allow_extra INTEGER NOT NULL,
    mode TEXT NOT NULL,
    weights TEXT,
    owner TEXT NOT NULL,
    approver TEXT,
    created TEXT NOT NULL,
    approved TEXT,
    submitted TEXT,
    assigned TEXT,
    reason TEXT,
    revision INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS source_plan ON sourcing_event(plan_id);
CREATE TABLE IF NOT EXISTS sourcing_need (
    event_id TEXT NOT NULL REFERENCES sourcing_event(id),
    line INTEGER NOT NULL,
    sku TEXT NOT NULL,
    units INTEGER NOT NULL,
    expected TEXT,
    max_units INTEGER,
    ceiling INTEGER,
    baseline INTEGER,
    origin INTEGER,
    notes TEXT,
    PRIMARY KEY(event_id,line)
);
CREATE TABLE IF NOT EXISTS sourcing_party (
    event_id TEXT NOT NULL REFERENCES sourcing_event(id),
    supplier_id TEXT NOT NULL,
    duty TEXT,
    attended INTEGER,
    address TEXT,
    invited TEXT,
    declined TEXT,
    memo TEXT,
    PRIMARY KEY(event_id,supplier_id)
);
CREATE TABLE IF NOT EXISTS sourcing_quote (
    id TEXT PRIMARY KEY,
    event_id TEXT NOT NULL REFERENCES sourcing_event(id),
    line INTEGER NOT NULL,
    supplier_id TEXT NOT NULL,
    version INTEGER,
    bidder TEXT NOT NULL,
    terms TEXT NOT NULL,
    currency TEXT NOT NULL,
    published TEXT NOT NULL,
    comment TEXT,
    state TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS quotes_by_line ON sourcing_quote(event_id,line,supplier_id,state);
CREATE TABLE IF NOT EXISTS sourcing_award (
    event_id TEXT NOT NULL REFERENCES sourcing_event(id),
    line INTEGER NOT NULL,
    bid TEXT NOT NULL,
    supplier_id TEXT NOT NULL,
    sku TEXT NOT NULL,
    ordered_milli INTEGER NOT NULL,
    pack_price INTEGER,
    amount INTEGER,
    delivery TEXT,
    rank INTEGER,
    score INTEGER,
    reason TEXT,
    report TEXT,
    signed_by TEXT,
    stamp TEXT,
    agreement TEXT,
    voucher TEXT,
    PRIMARY KEY(event_id,line)
);
CREATE TABLE IF NOT EXISTS sourcing_issue (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    event_id TEXT NOT NULL,
    line INTEGER,
    entity TEXT NOT NULL,
    ref TEXT,
    operator TEXT NOT NULL,
    stamp TEXT NOT NULL,
    description TEXT
);
CREATE TABLE IF NOT EXISTS supplier_service (
    id TEXT PRIMARY KEY,
    supplier_id TEXT NOT NULL,
    warehouse_id TEXT,
    purchase TEXT,
    created TEXT,
    clerk TEXT,
    quality INTEGER NOT NULL,
    accuracy INTEGER NOT NULL,
    service INTEGER NOT NULL,
    event TEXT,
    reason TEXT,
    issue TEXT,
    state TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS supplier_contact ON supplier_service(supplier_id,created);
