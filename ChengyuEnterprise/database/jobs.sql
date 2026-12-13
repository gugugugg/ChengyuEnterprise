CREATE TABLE IF NOT EXISTS work_lane (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    mode TEXT NOT NULL,
    capacity INTEGER NOT NULL DEFAULT 1,
    processing TEXT,
    wake_counter INTEGER DEFAULT 0,
    last_wake TEXT,
    last_work TEXT,
    latest_error TEXT,
    changed_by TEXT,
    changed_at TEXT
);
CREATE TABLE IF NOT EXISTS work_item (
    seq INTEGER PRIMARY KEY,
    id TEXT UNIQUE NOT NULL,
    kind TEXT NOT NULL,
    title TEXT NOT NULL,
    store_id TEXT NOT NULL,
    lane TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'queued',
    step TEXT NOT NULL DEFAULT 'ready',
    priority INTEGER NOT NULL DEFAULT 4,
    revision INTEGER DEFAULT 1,
    attempt INTEGER DEFAULT 0,
    source TEXT,
    params TEXT,
    operator TEXT,
    batch TEXT,
    due_at TEXT,
    created_at TEXT,
    queued_at TEXT,
    started_at TEXT,
    finished_at TEXT,
    changed_at TEXT,
    receipt TEXT,
    review TEXT,
    response TEXT,
    progress INTEGER DEFAULT 0,
    result TEXT,
    error TEXT,
    repeats INTEGER DEFAULT 0,
    retries INTEGER DEFAULT 0,
    channel TEXT,
    callback TEXT,
    output_name TEXT,
    schedule TEXT,
    worker TEXT,
    note TEXT
);
CREATE INDEX IF NOT EXISTS work_depot ON work_item(lane,status,seq);
CREATE INDEX IF NOT EXISTS work_shop ON work_item(store_id,created_at);
DROP INDEX IF EXISTS work_batch;
CREATE INDEX IF NOT EXISTS work_batch_key ON work_item(batch,kind);
CREATE INDEX IF NOT EXISTS work_plan ON work_item(schedule,due_at);
CREATE TABLE IF NOT EXISTS work_dependency (
    task TEXT REFERENCES work_item(id),
    parent TEXT REFERENCES work_item(id),
    policy TEXT DEFAULT 'success',
    linked TEXT,
    PRIMARY KEY(task,parent)
);

CREATE TABLE IF NOT EXISTS work_step (
    id INTEGER PRIMARY KEY,
    task TEXT,
    attempt INTEGER,
    happened TEXT,
    phase TEXT,
    state TEXT,
    progress INTEGER,
    operator TEXT,
    note TEXT,
    payload TEXT
);
CREATE INDEX IF NOT EXISTS work_timeline ON work_step(task,id);
CREATE TABLE IF NOT EXISTS work_attempt (
    id TEXT PRIMARY KEY,
    task TEXT,
    seq INTEGER,
    started TEXT,
    finished TEXT,
    agent TEXT,
    mode TEXT,
    state TEXT,
    consumed INTEGER,
    document TEXT,
    error TEXT
);
CREATE INDEX IF NOT EXISTS work_previous ON work_attempt(task,seq);
CREATE TABLE IF NOT EXISTS work_batch (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    rule TEXT,
    store_id TEXT,
    next_task TEXT,
    stage TEXT,
    created TEXT,
    finished TEXT,
    remark TEXT,
    owner TEXT
);
CREATE TABLE IF NOT EXISTS work_listener (
    id TEXT PRIMARY KEY,
    batch TEXT,
    task TEXT,
    kind TEXT,
    subscribed TEXT,
    desk TEXT,
    store_id TEXT,
    topic TEXT,
    options TEXT,
    owner TEXT,
    last_contact TEXT
);
CREATE INDEX IF NOT EXISTS listener_owner ON work_listener(task,kind);
CREATE TABLE IF NOT EXISTS work_delivery (
    seq INTEGER PRIMARY KEY,
    task TEXT,
    kind TEXT,
    listener TEXT,
    owner TEXT,
    store_id TEXT,
    desk TEXT,
    emitted TEXT,
    state TEXT,
    body TEXT,
    error TEXT,
    handled TEXT,
    attempt INTEGER
);
CREATE INDEX IF NOT EXISTS delivery_status ON work_delivery(store_id,state);
CREATE TABLE IF NOT EXISTS work_document (
    id TEXT PRIMARY KEY,
    task TEXT,
    batch TEXT,
    store_id TEXT,
    name TEXT NOT NULL,
    format TEXT,
    kind TEXT,
    creator TEXT,
    created_at TEXT,
    version INTEGER,
    rows INTEGER,
    bytes INTEGER,
    headers TEXT,
    data TEXT,
    body BLOB,
    note TEXT
);
CREATE INDEX IF NOT EXISTS document_kind ON work_document(store_id,kind,created_at);
CREATE TABLE IF NOT EXISTS work_shelf (
    store_id TEXT,
    name TEXT,
    document TEXT,
    source TEXT,
    created TEXT,
    changed TEXT,
    publisher TEXT,
    PRIMARY KEY(store_id,name)
);
CREATE TABLE IF NOT EXISTS work_review (
    id TEXT PRIMARY KEY,
    task TEXT,
    attempt INTEGER,
    kind TEXT,
    status TEXT,
    store_id TEXT,
    title TEXT,
    summary TEXT,
    issued TEXT,
    actor TEXT,
    decision TEXT,
    handled TEXT,
    memo TEXT
);
CREATE TABLE IF NOT EXISTS work_schedule (
    id TEXT PRIMARY KEY,
    store_id TEXT NOT NULL,
    title TEXT,
    kind TEXT,
    params TEXT,
    lane TEXT,
    priority INTEGER,
    repeat_mode TEXT,
    repeat_value TEXT,
    weekdays TEXT,
    begin_date TEXT,
    end_date TEXT,
    first_at TEXT,
    zone TEXT,
    active INTEGER,
    catch_up TEXT,
    created TEXT,
    updated TEXT,
    last_tick TEXT,
    last_task TEXT,
    next_tick TEXT,
    operator TEXT,
    issued INTEGER DEFAULT 0
);
CREATE INDEX IF NOT EXISTS schedule_due ON work_schedule(active,next_tick);
CREATE TABLE IF NOT EXISTS work_tick (
    seq INTEGER PRIMARY KEY,
    schedule TEXT,
    due TEXT,
    dispatched TEXT,
    task TEXT,
    store_id TEXT,
    local_date TEXT,
    result TEXT
);
CREATE TABLE IF NOT EXISTS work_calendar (
    store_id TEXT,
    business_date TEXT,
    working INTEGER,
    title TEXT,
    opens TEXT,
    shuts TEXT,
    operator TEXT,
    PRIMARY KEY(store_id,business_date)
);
CREATE TABLE IF NOT EXISTS work_import (
    id TEXT PRIMARY KEY,
    origin TEXT,
    destination TEXT,
    heading TEXT,
    created TEXT,
    acquired TEXT,
    count INTEGER,
    status TEXT,
    operator TEXT,
    body TEXT
);
CREATE TABLE IF NOT EXISTS work_source (
    import_id TEXT REFERENCES work_import(id),
    row_no INTEGER,
    task TEXT,
    reference TEXT,
    result TEXT,
    notes TEXT,
    PRIMARY KEY(import_id,row_no)
);
