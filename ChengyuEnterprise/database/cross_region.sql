-- 分支机构之间的实物交接、服务委托和资金清算
CREATE TABLE IF NOT EXISTS branch_agreement(
    code TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    origin TEXT,
    destination TEXT,
    settlement TEXT NOT NULL,
    source TEXT NOT NULL,
    due_days INTEGER NOT NULL,
    fee_bp INTEGER NOT NULL DEFAULT 0,
    minimum INTEGER NOT NULL DEFAULT 0,
    maximum INTEGER NOT NULL DEFAULT 0,
    fixed INTEGER NOT NULL DEFAULT 0,
    allow_offset INTEGER NOT NULL DEFAULT 1,
    processing TEXT NOT NULL,
    debit_account TEXT,
    credit_account TEXT,
    active_from TEXT NOT NULL,
    active_to TEXT,
    credit_limit INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL,
    signed TEXT NOT NULL,
    author TEXT NOT NULL,
    notes TEXT
);

CREATE TABLE IF NOT EXISTS branch_account(
    store_id TEXT PRIMARY KEY,
    account TEXT NOT NULL,
    bank TEXT,
    treasury TEXT,
    beneficiary TEXT,
    branch_no TEXT,
    operator TEXT,
    revised TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS branch_order(
    id TEXT PRIMARY KEY,
    agreement TEXT REFERENCES branch_agreement(code),
    origin TEXT NOT NULL,
    destination TEXT NOT NULL,
    kind TEXT NOT NULL,
    original TEXT,
    document TEXT NOT NULL,
    issued TEXT NOT NULL,
    posted TEXT NOT NULL,
    delivered TEXT,
    due TEXT,
    currency TEXT NOT NULL,
    amount INTEGER NOT NULL,
    location TEXT,
    receiver TEXT,
    confirmed TEXT,
    status TEXT NOT NULL,
    run_id TEXT,
    clerk TEXT NOT NULL,
    memo TEXT,
    source_value INTEGER,
    target_value INTEGER,
    marked INTEGER NOT NULL DEFAULT 0,
    basis TEXT,
    closed TEXT
);

CREATE INDEX IF NOT EXISTS branch_by_pair ON branch_order(origin,destination,issued);
CREATE INDEX IF NOT EXISTS branch_backlog ON branch_order(status,run_id);
CREATE TABLE IF NOT EXISTS branch_charge(
    parent TEXT NOT NULL REFERENCES branch_order(id),
    position INTEGER NOT NULL,
    sku TEXT,
    concept TEXT NOT NULL,
    unit TEXT,
    qty_milli INTEGER NOT NULL,
    price INTEGER NOT NULL,
    total INTEGER NOT NULL,
    department TEXT,
    PRIMARY KEY(parent,position)
);

CREATE TABLE IF NOT EXISTS branch_dispute(
    id TEXT PRIMARY KEY,
    receipt TEXT NOT NULL REFERENCES branch_order(id),
    opened TEXT NOT NULL,
    reporter TEXT NOT NULL,
    category TEXT NOT NULL,
    counteroffer INTEGER,
    description TEXT NOT NULL,
    response TEXT,
    conclusion TEXT,
    decision_at TEXT,
    handler TEXT
);

CREATE TABLE IF NOT EXISTS branch_batch(
    id TEXT PRIMARY KEY,
    as_of TEXT NOT NULL,
    created TEXT NOT NULL,
    agreement TEXT,
    status TEXT NOT NULL,
    author TEXT NOT NULL,
    release_at TEXT,
    closed TEXT,
    recall_reason TEXT,
    sheet TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS branch_remit(
    batch_id TEXT NOT NULL REFERENCES branch_batch(id),
    position INTEGER NOT NULL,
    instruction TEXT NOT NULL,
    due TEXT NOT NULL,
    payer TEXT NOT NULL,
    payee TEXT NOT NULL,
    currency TEXT NOT NULL,
    amount INTEGER NOT NULL,
    fee INTEGER NOT NULL,
    sent INTEGER NOT NULL DEFAULT 0,
    received INTEGER NOT NULL DEFAULT 0,
    fee_posted INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL,
    PRIMARY KEY(batch_id,position)
);

CREATE TABLE IF NOT EXISTS branch_response(
    id TEXT PRIMARY KEY,
    batch_id TEXT NOT NULL REFERENCES branch_batch(id),
    imported TEXT NOT NULL,
    bank_ref TEXT NOT NULL,
    direction TEXT NOT NULL,
    account TEXT NOT NULL,
    amount INTEGER NOT NULL,
    currency TEXT NOT NULL,
    paid_at TEXT NOT NULL,
    fee INTEGER NOT NULL,
    instruction TEXT,
    reference TEXT,
    operator TEXT NOT NULL,
    memo TEXT,
    status TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS branch_entry(
    id TEXT PRIMARY KEY REFERENCES voucher(id),
    document TEXT NOT NULL,
    branch TEXT NOT NULL,
    amount INTEGER NOT NULL,
    at TEXT NOT NULL,
    reason TEXT NOT NULL,
    batch_id TEXT
);
CREATE INDEX IF NOT EXISTS branch_by_doc ON branch_entry(document,branch);
CREATE TABLE IF NOT EXISTS branch_confirmation(
    id TEXT PRIMARY KEY,
    store_id TEXT NOT NULL,
    other TEXT NOT NULL,
    period TEXT NOT NULL,
    currency TEXT NOT NULL,
    debit INTEGER NOT NULL,
    credit INTEGER NOT NULL,
    items TEXT NOT NULL,
    approved INTEGER,
    offset INTEGER,
    created TEXT NOT NULL,
    confirmed TEXT,
    explanation TEXT
);
