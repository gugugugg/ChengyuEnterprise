CREATE TABLE IF NOT EXISTS tenant (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    alias TEXT,
    registration TEXT,
    category TEXT,
    base_currency TEXT NOT NULL,
    group_code TEXT,
    province TEXT,
    postal TEXT,
    address TEXT,
    legal_name TEXT,
    contact TEXT,
    phone TEXT,
    opened TEXT NOT NULL,
    ended TEXT,
    status TEXT NOT NULL,
    collector TEXT NOT NULL,
    minimum INTEGER NOT NULL,
    combine INTEGER NOT NULL,
    hold INTEGER NOT NULL,
    operator TEXT,
    changed TEXT
);
CREATE INDEX IF NOT EXISTS ix_tenant_alias ON tenant(alias,name);

CREATE TABLE IF NOT EXISTS tenant_destination (
    id TEXT PRIMARY KEY,
    tenant TEXT NOT NULL REFERENCES tenant(id),
    currency TEXT NOT NULL,
    channel TEXT NOT NULL,
    account_name TEXT NOT NULL,
    reference TEXT NOT NULL,
    bank TEXT,
    branch TEXT,
    valid_from TEXT NOT NULL,
    valid_to TEXT,
    state TEXT NOT NULL,
    applicant TEXT NOT NULL,
    applied TEXT NOT NULL,
    signer TEXT,
    signed TEXT,
    comment TEXT
);
CREATE INDEX IF NOT EXISTS ix_destination_owner ON tenant_destination(tenant,currency,state,valid_from);

CREATE TABLE IF NOT EXISTS mall_unit (
    store_id TEXT NOT NULL,
    code TEXT NOT NULL,
    floor TEXT NOT NULL,
    zone TEXT NOT NULL,
    name TEXT NOT NULL,
    kind TEXT NOT NULL,
    area INTEGER NOT NULL,
    frontage INTEGER,
    location TEXT,
    line_leader TEXT,
    start_date TEXT NOT NULL,
    end_date TEXT,
    facilities TEXT,
    PRIMARY KEY(store_id,code)
);

CREATE TABLE IF NOT EXISTS counter_right (
    id TEXT PRIMARY KEY,
    store_id TEXT NOT NULL,
    unit TEXT NOT NULL,
    tenant TEXT NOT NULL REFERENCES tenant(id),
    trade_name TEXT NOT NULL,
    external_code TEXT,
    starts TEXT NOT NULL,
    ends TEXT,
    space INTEGER NOT NULL,
    status TEXT NOT NULL,
    countersign TEXT,
    agreement TEXT,
    memo TEXT,
    handler TEXT,
    modified TEXT NOT NULL,
    FOREIGN KEY(store_id,unit) REFERENCES mall_unit(store_id,code)
);
CREATE INDEX IF NOT EXISTS ix_counter_righting ON counter_right(store_id,unit,starts,ends);
CREATE INDEX IF NOT EXISTS ix_trading_company ON counter_right(tenant,store_id);

CREATE TABLE IF NOT EXISTS mall_contract (
    id TEXT PRIMARY KEY,
    lease TEXT NOT NULL REFERENCES counter_right(id),
    revision INTEGER NOT NULL,
    reference TEXT,
    starts TEXT NOT NULL,
    ends TEXT,
    plan TEXT NOT NULL,
    currency TEXT NOT NULL,
    profile TEXT NOT NULL,
    terms TEXT NOT NULL,
    status TEXT NOT NULL,
    prepared TEXT NOT NULL,
    created TEXT NOT NULL,
    approved TEXT,
    signed TEXT,
    note TEXT,
    parent TEXT,
    UNIQUE(lease,revision)
);
CREATE INDEX IF NOT EXISTS ix_terms ON mall_contract(lease,starts,ends,status);

CREATE TABLE IF NOT EXISTS counter_use (
    id TEXT PRIMARY KEY,
    lease TEXT NOT NULL,
    store_id TEXT NOT NULL,
    effective TEXT NOT NULL,
    expires TEXT,
    kind TEXT NOT NULL,
    value TEXT NOT NULL,
    source TEXT,
    priority INTEGER NOT NULL,
    share_bp INTEGER NOT NULL,
    status TEXT NOT NULL,
    operator TEXT,
    created TEXT,
    notes TEXT
);
CREATE INDEX IF NOT EXISTS ix_counter_use ON counter_use(store_id,kind,value,status);

CREATE TABLE IF NOT EXISTS mall_handback (
    id TEXT PRIMARY KEY,
    store_id TEXT NOT NULL,
    lease TEXT NOT NULL,
    kind TEXT NOT NULL,
    effective TEXT NOT NULL,
    notified TEXT,
    expected TEXT,
    tenant TEXT NOT NULL,
    incoming TEXT,
    status TEXT NOT NULL,
    advice TEXT,
    operator TEXT NOT NULL,
    created TEXT NOT NULL,
    supervisor TEXT,
    approved TEXT,
    received TEXT,
    completed TEXT,
    notes TEXT
);

CREATE TABLE IF NOT EXISTS mall_inspection (
    id TEXT PRIMARY KEY,
    handover TEXT NOT NULL,
    kind TEXT NOT NULL,
    sequence INTEGER NOT NULL,
    name TEXT NOT NULL,
    unit TEXT,
    assigned INTEGER,
    agreed INTEGER,
    actual INTEGER,
    damage INTEGER,
    state TEXT NOT NULL,
    notes TEXT,
    operator TEXT,
    happened TEXT
);
CREATE INDEX IF NOT EXISTS ix_mall_inspection ON mall_inspection(handover,sequence);

CREATE TABLE IF NOT EXISTS mall_event (
    seq INTEGER PRIMARY KEY,
    happened TEXT NOT NULL,
    store_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    ref TEXT NOT NULL,
    lease TEXT,
    tenant TEXT,
    action TEXT NOT NULL,
    title TEXT NOT NULL,
    operator TEXT NOT NULL,
    values_json TEXT
);
CREATE INDEX IF NOT EXISTS ix_mall_flow ON mall_event(store_id,lease,seq);
CREATE INDEX IF NOT EXISTS ix_mall_document ON mall_event(ref,kind);

CREATE TABLE IF NOT EXISTS mall_tag (
    store_id TEXT NOT NULL,
    ticket TEXT NOT NULL,
    line INTEGER NOT NULL,
    lease TEXT NOT NULL,
    rule_id TEXT NOT NULL,
    tenant TEXT NOT NULL,
    counter TEXT NOT NULL,
    contract TEXT NOT NULL,
    share_bp INTEGER NOT NULL,
    business_date TEXT NOT NULL,
    source TEXT NOT NULL,
    amount INTEGER NOT NULL,
    PRIMARY KEY(ticket,line,lease)
);
CREATE INDEX IF NOT EXISTS ix_mall_tag ON mall_tag(store_id,business_date,lease);

CREATE TABLE IF NOT EXISTS mall_folio (
    id TEXT PRIMARY KEY,
    store_id TEXT NOT NULL,
    business_date TEXT NOT NULL,
    cycle INTEGER NOT NULL,
    edition TEXT NOT NULL,
    origin TEXT NOT NULL,
    counter_group TEXT NOT NULL,
    currency TEXT NOT NULL,
    status TEXT NOT NULL,
    original TEXT,
    title TEXT NOT NULL,
    creator TEXT NOT NULL,
    created TEXT NOT NULL,
    signer TEXT,
    decided TEXT,
    response TEXT,
    data BLOB NOT NULL,
    notes TEXT,
    vouchers TEXT
);
CREATE INDEX IF NOT EXISTS ix_mall_book ON mall_folio(store_id,business_date,status,counter_group);

CREATE TABLE IF NOT EXISTS mall_day (
    folio TEXT NOT NULL REFERENCES mall_folio(id),
    seq INTEGER NOT NULL,
    lease TEXT NOT NULL,
    counter TEXT NOT NULL,
    tenant TEXT NOT NULL,
    contract TEXT NOT NULL,
    sales INTEGER NOT NULL,
    refunds INTEGER NOT NULL,
    net INTEGER NOT NULL,
    cost INTEGER NOT NULL,
    tax INTEGER NOT NULL,
    quantity INTEGER NOT NULL,
    tickets INTEGER NOT NULL,
    return_tickets INTEGER NOT NULL,
    commission INTEGER NOT NULL,
    retention INTEGER NOT NULL,
    payable INTEGER NOT NULL,
    note TEXT,
    PRIMARY KEY(folio,seq)
);
CREATE INDEX IF NOT EXISTS ix_mall_sales ON mall_day(contract,tenant);

CREATE TABLE IF NOT EXISTS mall_line (
    folio TEXT NOT NULL,
    seq INTEGER NOT NULL,
    posting INTEGER NOT NULL,
    ticket TEXT NOT NULL,
    source TEXT NOT NULL,
    original TEXT,
    row_no INTEGER NOT NULL,
    sku TEXT NOT NULL,
    description TEXT NOT NULL,
    action TEXT NOT NULL,
    operator TEXT NOT NULL,
    at TEXT NOT NULL,
    qty_milli INTEGER NOT NULL,
    net INTEGER NOT NULL,
    cost INTEGER NOT NULL,
    tax INTEGER NOT NULL,
    discount INTEGER NOT NULL,
    rule_id TEXT,
    PRIMARY KEY(folio,seq)
);
CREATE INDEX IF NOT EXISTS ix_mall_trace ON mall_line(ticket,row_no);

CREATE TABLE IF NOT EXISTS mall_arrival (
    id TEXT PRIMARY KEY,
    store_id TEXT NOT NULL,
    machine TEXT NOT NULL,
    family TEXT NOT NULL,
    reference TEXT NOT NULL,
    name TEXT NOT NULL,
    arrived TEXT NOT NULL,
    operator TEXT NOT NULL,
    business_date TEXT,
    rows INTEGER,
    total INTEGER,
    encoding TEXT NOT NULL,
    payload BLOB NOT NULL,
    parent TEXT,
    folio TEXT,
    status TEXT NOT NULL,
    reviewed TEXT,
    signer TEXT,
    note TEXT
);
CREATE INDEX IF NOT EXISTS ix_mall_packet ON mall_arrival(store_id,reference);

CREATE TABLE IF NOT EXISTS mall_reconciliation (
    id TEXT PRIMARY KEY,
    arrival TEXT NOT NULL,
    line INTEGER NOT NULL,
    cabinet TEXT NOT NULL,
    lease TEXT,
    difference TEXT NOT NULL,
    decision TEXT,
    response TEXT,
    operator TEXT,
    decided TEXT,
    mapped TEXT,
    UNIQUE(arrival,line)
);
