-- 汇集区域开业时一并上交的存根、交班及采购簿。
CREATE TABLE IF NOT EXISTS intake (
    id TEXT PRIMARY KEY,
    start_date TEXT NOT NULL,
    finish_date TEXT NOT NULL,
    outlet_count INTEGER NOT NULL,
    target INTEGER NOT NULL,
    received INTEGER NOT NULL DEFAULT 0,
    state TEXT NOT NULL,
    posted_at TEXT NOT NULL,
    approved_at TEXT,
    central_at TEXT
);

CREATE TABLE IF NOT EXISTS intake_book (
    id TEXT PRIMARY KEY,
    intake_id TEXT NOT NULL REFERENCES intake(id),
    warehouse_id TEXT NOT NULL,
    period TEXT NOT NULL,
    tickets INTEGER NOT NULL,
    refunds INTEGER NOT NULL,
    shifts INTEGER NOT NULL,
    customers INTEGER NOT NULL,
    positions INTEGER NOT NULL,
    notes INTEGER NOT NULL,
    accepted_at TEXT,
    office_ref TEXT,
    office_time TEXT,
    UNIQUE(intake_id,warehouse_id,period)
);

CREATE TABLE IF NOT EXISTS intake_day (
    store_id TEXT NOT NULL,
    business_date TEXT NOT NULL,
    book_id TEXT NOT NULL REFERENCES intake_book(id),
    currency TEXT NOT NULL,
    weather TEXT,
    general_shift TEXT,
    visits INTEGER NOT NULL,
    tickets INTEGER NOT NULL,
    refund_count INTEGER NOT NULL,
    members INTEGER NOT NULL,
    gross INTEGER NOT NULL,
    sales INTEGER NOT NULL,
    refunds INTEGER NOT NULL,
    tax INTEGER NOT NULL,
    cost INTEGER NOT NULL,
    sale_milli INTEGER NOT NULL,
    return_milli INTEGER NOT NULL,
    card INTEGER NOT NULL,
    cash INTEGER NOT NULL,
    wallet INTEGER NOT NULL,
    register_id TEXT,
    PRIMARY KEY(store_id,business_date)
);
CREATE INDEX IF NOT EXISTS intake_day_book ON intake_day(book_id,store_id);
CREATE INDEX IF NOT EXISTS intake_day_date ON intake_day(business_date,store_id);

CREATE TABLE IF NOT EXISTS footfall (
    store_id TEXT NOT NULL,
    business_date TEXT NOT NULL,
    minute INTEGER NOT NULL,
    room TEXT NOT NULL,
    entered INTEGER NOT NULL,
    departed INTEGER NOT NULL,
    employees INTEGER NOT NULL,
    source TEXT NOT NULL,
    stamp TEXT NOT NULL,
    PRIMARY KEY(store_id,business_date,minute,room)
);

CREATE TABLE IF NOT EXISTS roster (
    code TEXT PRIMARY KEY,
    store_id TEXT NOT NULL,
    name TEXT NOT NULL,
    role TEXT,
    area TEXT,
    since TEXT,
    job_grade TEXT,
    hourly INTEGER,
    active INTEGER
);

CREATE TABLE IF NOT EXISTS attendance (
    id TEXT PRIMARY KEY,
    staff TEXT NOT NULL REFERENCES roster(code),
    store_id TEXT NOT NULL,
    business_date TEXT NOT NULL,
    scheduled TEXT,
    start TEXT,
    finish TEXT,
    pay_minutes INTEGER,
    rest INTEGER,
    duty TEXT,
    shift_id TEXT,
    origin TEXT,
    remark TEXT
);
CREATE INDEX IF NOT EXISTS attendance_outlet ON attendance(store_id,business_date);
CREATE INDEX IF NOT EXISTS attendance_employee ON attendance(staff,business_date);
CREATE INDEX IF NOT EXISTS attendance_shift ON attendance(shift_id);

CREATE TABLE IF NOT EXISTS terminal_total (
    store_id TEXT NOT NULL,
    business_date TEXT NOT NULL,
    shift_id TEXT NOT NULL,
    method TEXT NOT NULL,
    incoming INTEGER NOT NULL,
    outgoing INTEGER NOT NULL,
    change INTEGER NOT NULL,
    count_in INTEGER NOT NULL,
    count_out INTEGER NOT NULL,
    PRIMARY KEY(shift_id,method)
);
CREATE INDEX IF NOT EXISTS terminal_total_day ON terminal_total(store_id,business_date);
CREATE INDEX IF NOT EXISTS historical_goods ON goods_note(warehouse_id,created_at);
CREATE INDEX IF NOT EXISTS historical_delivery ON goods_line(sku,note_id);
CREATE INDEX IF NOT EXISTS archived_returns ON refund_detail(sku,refund_id);
