CREATE TABLE IF NOT EXISTS account (
    code TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    group_name TEXT,
    normal TEXT,
    posting INTEGER DEFAULT 1,
    parent TEXT,
    enabled INTEGER DEFAULT 1
);

CREATE TABLE IF NOT EXISTS voucher (
    id TEXT PRIMARY KEY,
    store_id TEXT NOT NULL,
    currency TEXT NOT NULL,
    business_date TEXT NOT NULL,
    created_at TEXT NOT NULL,
    kind TEXT NOT NULL,
    ref TEXT,
    memo TEXT,
    operator TEXT,
    status TEXT,
    reversed_by TEXT,
    total INTEGER,
    origin TEXT DEFAULT 'counter'
);
CREATE INDEX IF NOT EXISTS voucher_day ON voucher(store_id,business_date,kind);
CREATE INDEX IF NOT EXISTS voucher_origin ON voucher(ref,kind);
CREATE INDEX IF NOT EXISTS voucher_time ON voucher(created_at DESC);

CREATE TABLE IF NOT EXISTS journal (
    id TEXT PRIMARY KEY,
    voucher_id TEXT REFERENCES voucher(id),
    position INTEGER NOT NULL,
    account TEXT REFERENCES account(code),
    debit INTEGER NOT NULL DEFAULT 0,
    credit INTEGER NOT NULL DEFAULT 0,
    memo TEXT,
    dimension TEXT,
    counterpart TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS jr_voucher ON journal(voucher_id, position);
CREATE INDEX IF NOT EXISTS jr_account ON journal(account,voucher_id);

CREATE TABLE IF NOT EXISTS closing (
    id TEXT PRIMARY KEY,
    store_id TEXT NOT NULL,
    period TEXT NOT NULL,
    date TEXT NOT NULL,
    start_date TEXT NOT NULL,
    end_date TEXT NOT NULL,
    sales INTEGER,
    refunds INTEGER,
    net INTEGER,
    tax INTEGER,
    cost INTEGER,
    tickets INTEGER,
    refund_count INTEGER,
    currency TEXT,
    status TEXT,
    operator TEXT,
    created_at TEXT,
    reopen_reason TEXT,
    reopened_at TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS current_close
    ON closing(store_id, period, date) WHERE status='closed';

CREATE TABLE IF NOT EXISTS closing_balance (
    closing_id TEXT REFERENCES closing(id),
    account TEXT REFERENCES account(code),
    open_amount INTEGER,
    debit INTEGER,
    credit INTEGER,
    balance INTEGER,
    PRIMARY KEY(closing_id,account)
);

CREATE TABLE IF NOT EXISTS bank_statement (
    id TEXT PRIMARY KEY,
    store_id TEXT,
    method TEXT,
    currency TEXT,
    start_date TEXT,
    end_date TEXT,
    batch TEXT,
    source TEXT,
    status TEXT,
    created_at TEXT,
    operator TEXT
);
CREATE TABLE IF NOT EXISTS bank_line (
    statement_id TEXT REFERENCES bank_statement(id),
    position INTEGER,
    reference TEXT,
    order_id TEXT,
    amount INTEGER,
    fee INTEGER,
    settled_at TEXT,
    match_type TEXT,
    matched_ticket TEXT,
    expected INTEGER,
    variance INTEGER,
    reason TEXT,
    PRIMARY KEY(statement_id,position)
);
CREATE INDEX IF NOT EXISTS bank_match ON bank_line(matched_ticket);

CREATE TABLE IF NOT EXISTS fp_document (
    id TEXT PRIMARY KEY,
    store_id TEXT NOT NULL,
    customer TEXT,
    title TEXT,
    tax_no TEXT,
    kind TEXT,
    currency TEXT,
    total INTEGER,
    tax INTEGER,
    amount INTEGER,
    issued_at TEXT,
    status TEXT,
    original TEXT,
    reason TEXT,
    recipient TEXT
);
CREATE TABLE IF NOT EXISTS fp_item (
    document_id TEXT REFERENCES fp_document(id),
    position INTEGER,
    ticket_id TEXT,
    item_no INTEGER,
    sku TEXT,
    name TEXT,
    qty_milli INTEGER,
    total INTEGER,
    tax INTEGER,
    tax_bp INTEGER,
    PRIMARY KEY(document_id,position)
);
CREATE INDEX IF NOT EXISTS fp_ticket ON fp_item(ticket_id);

CREATE TABLE IF NOT EXISTS expense (
    id TEXT PRIMARY KEY,
    store_id TEXT,
    kind TEXT,
    incurred TEXT,
    applicant TEXT,
    dept TEXT,
    payee TEXT,
    purpose TEXT,
    currency TEXT,
    amount INTEGER,
    buyer TEXT,
    status TEXT,
    submitted_at TEXT,
    confirmed_at TEXT,
    paid_at TEXT,
    voucher_id TEXT,
    rejection TEXT
);
CREATE TABLE IF NOT EXISTS expense_row (
    expense_id TEXT REFERENCES expense(id),
    position INTEGER,
    type TEXT,
    ref TEXT,
    detail TEXT,
    amount INTEGER,
    PRIMARY KEY(expense_id,position)
);
