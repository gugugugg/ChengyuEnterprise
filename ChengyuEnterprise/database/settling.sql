CREATE TABLE IF NOT EXISTS mall_obligation (
    id TEXT PRIMARY KEY,
    store_id TEXT NOT NULL,
    tenant TEXT NOT NULL,
    lease TEXT,
    contract TEXT,
    counter TEXT,
    currency TEXT NOT NULL,
    kind TEXT NOT NULL,
    origin TEXT NOT NULL,
    source TEXT,
    position INTEGER,
    posted TEXT NOT NULL,
    issued TEXT NOT NULL,
    due TEXT NOT NULL,
    releases TEXT,
    amount INTEGER NOT NULL,
    account TEXT,
    note TEXT NOT NULL,
    invoice TEXT,
    blocked INTEGER NOT NULL,
    consolidated INTEGER NOT NULL,
    target TEXT,
    status TEXT NOT NULL,
    book TEXT,
    reversal TEXT
);
CREATE INDEX IF NOT EXISTS ix_mall_ledger ON mall_obligation(store_id,issued,tenant,currency);
CREATE INDEX IF NOT EXISTS ix_mall_activity ON mall_obligation(tenant,currency,due);
CREATE INDEX IF NOT EXISTS ix_mall_ledger_source ON mall_obligation(origin,source,position);

CREATE TABLE IF NOT EXISTS mall_charge (
    id TEXT PRIMARY KEY,
    store_id TEXT NOT NULL,
    tenant TEXT NOT NULL,
    lease TEXT,
    contract TEXT,
    kind TEXT NOT NULL,
    reference TEXT,
    target TEXT,
    issued TEXT NOT NULL,
    due TEXT NOT NULL,
    amount INTEGER NOT NULL,
    description TEXT NOT NULL,
    applicant TEXT NOT NULL,
    created TEXT NOT NULL,
    state TEXT NOT NULL,
    reviewer TEXT,
    decided TEXT,
    response TEXT,
    voucher TEXT,
    obligation TEXT
);
CREATE INDEX IF NOT EXISTS ix_mall_adjustment ON mall_charge(store_id,tenant,issued);

CREATE TABLE IF NOT EXISTS mall_claim (
    id TEXT PRIMARY KEY,
    store_id TEXT NOT NULL,
    tenant TEXT NOT NULL,
    obligation TEXT NOT NULL,
    opened TEXT NOT NULL,
    amount INTEGER NOT NULL,
    category TEXT NOT NULL,
    statement TEXT NOT NULL,
    applicant TEXT NOT NULL,
    submitted TEXT NOT NULL,
    owner TEXT,
    due_at TEXT,
    state TEXT NOT NULL,
    closed TEXT,
    finding TEXT,
    deduction INTEGER,
    resolution TEXT,
    voucher TEXT
);
CREATE INDEX IF NOT EXISTS ix_mall_claim ON mall_claim(obligation,state);

CREATE TABLE IF NOT EXISTS mall_casework (
    claim TEXT NOT NULL,
    event INTEGER NOT NULL,
    activity TEXT NOT NULL,
    author TEXT NOT NULL,
    stamp TEXT NOT NULL,
    message TEXT,
    attachment TEXT,
    amount INTEGER,
    PRIMARY KEY(claim,event)
);

CREATE TABLE IF NOT EXISTS mall_rent (
    id TEXT PRIMARY KEY,
    store_id TEXT NOT NULL,
    tenant TEXT NOT NULL,
    currency TEXT NOT NULL,
    billing_group TEXT NOT NULL,
    month TEXT NOT NULL,
    schedule TEXT NOT NULL,
    net INTEGER NOT NULL,
    floor_value INTEGER NOT NULL,
    basis INTEGER NOT NULL,
    difference INTEGER NOT NULL,
    monthly INTEGER NOT NULL,
    supplement INTEGER NOT NULL,
    discount INTEGER NOT NULL,
    due INTEGER NOT NULL,
    remarks TEXT,
    state TEXT NOT NULL,
    creator TEXT NOT NULL,
    created TEXT NOT NULL,
    authorized TEXT,
    posted TEXT,
    voucher TEXT,
    obligation TEXT,
    reversal TEXT
);
CREATE INDEX IF NOT EXISTS ix_rental ON mall_rent(tenant,currency,month,billing_group);
CREATE TABLE IF NOT EXISTS mall_share (
    rent TEXT NOT NULL,
    item INTEGER NOT NULL,
    store_id TEXT NOT NULL,
    lease TEXT NOT NULL,
    contract TEXT NOT NULL,
    counter TEXT NOT NULL,
    sales INTEGER NOT NULL,
    refunds INTEGER NOT NULL,
    net INTEGER NOT NULL,
    days INTEGER NOT NULL,
    fee INTEGER NOT NULL,
    portion INTEGER NOT NULL,
    basis INTEGER NOT NULL,
    PRIMARY KEY(rent,item)
);

CREATE TABLE IF NOT EXISTS mall_allowance (
    id TEXT PRIMARY KEY,
    store_id TEXT NOT NULL,
    tenant TEXT NOT NULL,
    currency TEXT NOT NULL,
    billing_group TEXT NOT NULL,
    month TEXT NOT NULL,
    amount INTEGER NOT NULL,
    reason TEXT NOT NULL,
    operator TEXT NOT NULL,
    created TEXT NOT NULL,
    status TEXT NOT NULL,
    reviewer TEXT,
    approval TEXT,
    posted_to TEXT
);

CREATE TABLE IF NOT EXISTS mall_fund (
    id TEXT PRIMARY KEY,
    store_id TEXT NOT NULL,
    currency TEXT NOT NULL,
    name TEXT NOT NULL,
    source TEXT NOT NULL,
    bank TEXT,
    opening INTEGER NOT NULL,
    protected INTEGER NOT NULL,
    specification TEXT NOT NULL,
    active INTEGER NOT NULL,
    changed TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS mall_fund_log (
    id TEXT PRIMARY KEY,
    fund TEXT NOT NULL,
    amount INTEGER NOT NULL,
    kind TEXT NOT NULL,
    business_date TEXT NOT NULL,
    doc TEXT,
    operator TEXT NOT NULL,
    memo TEXT,
    created TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_mall_funding ON mall_fund_log(fund,business_date,created);

CREATE TABLE IF NOT EXISTS mall_instruction (
    id TEXT PRIMARY KEY,
    store_id TEXT NOT NULL,
    settlement TEXT NOT NULL,
    title TEXT NOT NULL,
    currency TEXT NOT NULL,
    total INTEGER NOT NULL,
    charges INTEGER NOT NULL,
    orders INTEGER NOT NULL,
    parties INTEGER NOT NULL,
    creator TEXT NOT NULL,
    created TEXT NOT NULL,
    specification TEXT NOT NULL,
    snapshot BLOB NOT NULL,
    issued TEXT,
    reviewer TEXT,
    state TEXT NOT NULL,
    report TEXT,
    delivered TEXT,
    response TEXT,
    changed TEXT
);
CREATE TABLE IF NOT EXISTS mall_instruction_row (
    request TEXT NOT NULL,
    seq INTEGER NOT NULL,
    id TEXT NOT NULL UNIQUE,
    store_id TEXT NOT NULL,
    tenant TEXT NOT NULL,
    obligation TEXT NOT NULL,
    fund TEXT NOT NULL,
    destination TEXT NOT NULL,
    amount INTEGER NOT NULL,
    fee INTEGER NOT NULL,
    expected TEXT NOT NULL,
    settled INTEGER NOT NULL,
    state TEXT NOT NULL,
    PRIMARY KEY(request,seq)
);
CREATE INDEX IF NOT EXISTS ix_mall_instruction ON mall_instruction_row(obligation,state);

CREATE TABLE IF NOT EXISTS mall_remittance (
    id TEXT PRIMARY KEY,
    store_id TEXT NOT NULL,
    request TEXT,
    instruction TEXT,
    reference TEXT,
    bank TEXT,
    transaction_no TEXT,
    tenant TEXT NOT NULL,
    currency TEXT NOT NULL,
    fund TEXT,
    posted TEXT NOT NULL,
    destination TEXT,
    amount INTEGER NOT NULL,
    fee INTEGER NOT NULL,
    kind TEXT NOT NULL,
    reverse_of TEXT,
    early INTEGER NOT NULL,
    released INTEGER NOT NULL,
    created TEXT NOT NULL,
    operator TEXT NOT NULL,
    voucher TEXT,
    notes TEXT
);
CREATE INDEX IF NOT EXISTS ix_mall_remit ON mall_remittance(tenant,posted,store_id);
CREATE INDEX IF NOT EXISTS ix_mall_confirmation ON mall_remittance(instruction,kind);

CREATE TABLE IF NOT EXISTS mall_receipt_batch (
    id TEXT PRIMARY KEY,
    request TEXT NOT NULL,
    arrived TEXT NOT NULL,
    operator TEXT NOT NULL,
    bank_ref TEXT,
    original BLOB,
    notes TEXT
);
CREATE TABLE IF NOT EXISTS mall_advice (
    id TEXT PRIMARY KEY,
    batch_id TEXT NOT NULL,
    position INTEGER NOT NULL,
    instruction TEXT NOT NULL,
    receipt TEXT,
    state TEXT NOT NULL,
    posted TEXT NOT NULL,
    payload TEXT NOT NULL,
    decision TEXT,
    response TEXT,
    transfer TEXT
);
CREATE INDEX IF NOT EXISTS ix_mall_advice ON mall_advice(instruction,state);
CREATE TABLE IF NOT EXISTS mall_package (
    id TEXT PRIMARY KEY,
    store_id TEXT NOT NULL,
    reference TEXT NOT NULL,
    machine TEXT NOT NULL,
    source_date TEXT NOT NULL,
    direction TEXT NOT NULL,
    arrived TEXT NOT NULL,
    status TEXT NOT NULL,
    sheets INTEGER NOT NULL,
    positions INTEGER NOT NULL,
    net INTEGER NOT NULL,
    operator TEXT NOT NULL,
    instructions TEXT,
    payload BLOB NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_mall_package ON mall_package(store_id,direction,reference,machine);

CREATE TABLE IF NOT EXISTS mall_component (
    id TEXT PRIMARY KEY,
    volume TEXT NOT NULL REFERENCES mall_package(id),
    slot INTEGER NOT NULL,
    reference TEXT NOT NULL,
    prior TEXT,
    generation INTEGER NOT NULL,
    action TEXT NOT NULL,
    station TEXT NOT NULL,
    state TEXT NOT NULL,
    printed TEXT,
    arrival TEXT,
    notes TEXT
);
CREATE INDEX IF NOT EXISTS ix_mall_component ON mall_component(volume,slot);
CREATE TABLE IF NOT EXISTS counter_alias (
    id TEXT PRIMARY KEY,
    store_id TEXT NOT NULL,
    terminal TEXT NOT NULL,
    printed TEXT NOT NULL,
    lease TEXT NOT NULL,
    starts TEXT NOT NULL,
    ends TEXT,
    operator TEXT,
    created TEXT,
    note TEXT
);
CREATE INDEX IF NOT EXISTS ix_counter_alias ON counter_alias(store_id,terminal,printed,starts);
CREATE TABLE IF NOT EXISTS merchant_notice (
    id TEXT PRIMARY KEY,
    store_id TEXT NOT NULL,
    start_date TEXT NOT NULL,
    through TEXT NOT NULL,
    due TEXT NOT NULL,
    currency TEXT NOT NULL,
    count INTEGER NOT NULL,
    total INTEGER NOT NULL,
    creator TEXT NOT NULL,
    created TEXT NOT NULL,
    title TEXT NOT NULL,
    encoding TEXT NOT NULL,
    selection TEXT NOT NULL,
    snapshot BLOB NOT NULL
);

CREATE TABLE IF NOT EXISTS merchant_letter (
    id TEXT PRIMARY KEY,
    notice TEXT NOT NULL,
    tenant TEXT NOT NULL,
    opening INTEGER NOT NULL,
    credit INTEGER NOT NULL,
    debit INTEGER NOT NULL,
    closing INTEGER NOT NULL,
    due INTEGER NOT NULL,
    held INTEGER NOT NULL,
    sequence INTEGER NOT NULL,
    pages INTEGER NOT NULL,
    address TEXT,
    state TEXT NOT NULL,
    postmark TEXT,
    carrier TEXT
);
CREATE INDEX IF NOT EXISTS ix_merchant_letter ON merchant_letter(notice,tenant,state);

CREATE TABLE IF NOT EXISTS merchant_answer (
    id TEXT PRIMARY KEY,
    letter TEXT NOT NULL,
    arrived TEXT NOT NULL,
    operator TEXT NOT NULL,
    signed INTEGER NOT NULL,
    contact TEXT,
    total INTEGER,
    dissent TEXT,
    notes TEXT,
    signature TEXT
);
CREATE TABLE IF NOT EXISTS merchant_invoice (
    id TEXT PRIMARY KEY,
    store_id TEXT NOT NULL,
    tenant TEXT NOT NULL,
    currency TEXT NOT NULL,
    number TEXT NOT NULL,
    origin TEXT NOT NULL,
    dated TEXT NOT NULL,
    received TEXT NOT NULL,
    value INTEGER NOT NULL,
    fields TEXT NOT NULL,
    cancel INTEGER NOT NULL,
    paper TEXT,
    memo TEXT,
    entered TEXT NOT NULL,
    operator TEXT NOT NULL,
    decision TEXT,
    decided TEXT,
    reviewer TEXT
);
CREATE INDEX IF NOT EXISTS ix_merchant_invoice ON merchant_invoice(store_id,tenant,number);
CREATE TABLE IF NOT EXISTS merchant_request (
    id TEXT PRIMARY KEY,
    store_id TEXT NOT NULL,
    tenant TEXT NOT NULL,
    number TEXT NOT NULL,
    items TEXT NOT NULL,
    totals TEXT NOT NULL,
    actor TEXT NOT NULL,
    requested TEXT NOT NULL,
    expected TEXT NOT NULL,
    state TEXT NOT NULL
);
