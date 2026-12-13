CREATE TABLE IF NOT EXISTS punch_clock (
    store_id TEXT NOT NULL,
    code TEXT NOT NULL,
    name TEXT NOT NULL,
    revision INTEGER NOT NULL,
    adjustment INTEGER NOT NULL,
    speed INTEGER NOT NULL,
    rows_per_page INTEGER NOT NULL,
    reel INTEGER NOT NULL,
    number INTEGER NOT NULL,
    capacity INTEGER NOT NULL,
    enabled INTEGER NOT NULL,
    last_read TEXT,
    created TEXT,
    operator TEXT,
    PRIMARY KEY (store_id,code)
);

CREATE TABLE IF NOT EXISTS punch_badge (
    id TEXT PRIMARY KEY,
    store_id TEXT NOT NULL,
    badge TEXT NOT NULL,
    staff TEXT NOT NULL REFERENCES roster(code),
    issued TEXT NOT NULL,
    valid_from TEXT NOT NULL,
    through TEXT,
    retired TEXT,
    operator TEXT,
    note TEXT
);
CREATE INDEX IF NOT EXISTS punch_badge_lookup ON punch_badge(store_id,badge,valid_from);

CREATE TABLE IF NOT EXISTS punch_mark (
    store_id TEXT NOT NULL,
    device TEXT NOT NULL,
    reel INTEGER NOT NULL,
    seq INTEGER NOT NULL,
    badge TEXT NOT NULL,
    event TEXT NOT NULL,
    wall TEXT NOT NULL,
    saved TEXT NOT NULL,
    copy TEXT,
    PRIMARY KEY (store_id,device,reel,seq)
);

CREATE TABLE IF NOT EXISTS punch_collection (
    id TEXT PRIMARY KEY,
    store_id TEXT NOT NULL,
    origin TEXT NOT NULL,
    day TEXT NOT NULL,
    opened TEXT NOT NULL,
    operator TEXT,
    state TEXT NOT NULL,
    subject TEXT,
    memo TEXT,
    detailed INTEGER NOT NULL,
    consoles INTEGER NOT NULL,
    presented INTEGER NOT NULL,
    total INTEGER NOT NULL,
    repeats INTEGER NOT NULL,
    matched INTEGER NOT NULL,
    unassigned INTEGER NOT NULL,
    posted INTEGER NOT NULL,
    signature TEXT,
    signed TEXT
);
CREATE INDEX IF NOT EXISTS punch_by_day ON punch_collection(store_id,day);

CREATE TABLE IF NOT EXISTS punch_spool (
    collection TEXT REFERENCES punch_collection(id),
    device TEXT NOT NULL,
    revision INTEGER NOT NULL,
    pages INTEGER NOT NULL,
    scanned INTEGER NOT NULL,
    events INTEGER NOT NULL,
    repeated INTEGER NOT NULL,
    source TEXT,
    summary TEXT,
    data BLOB,
    PRIMARY KEY (collection,device)
);

CREATE TABLE IF NOT EXISTS punch_line (
    collection TEXT NOT NULL REFERENCES punch_collection(id),
    line INTEGER NOT NULL,
    device TEXT NOT NULL,
    page INTEGER NOT NULL,
    badge TEXT NOT NULL,
    reel INTEGER NOT NULL,
    seq INTEGER NOT NULL,
    token TEXT NOT NULL,
    event TEXT NOT NULL,
    wall TEXT NOT NULL,
    local TEXT NOT NULL,
    staff TEXT,
    credential TEXT,
    duty TEXT,
    record TEXT,
    state TEXT NOT NULL,
    explanation TEXT,
    approved_by TEXT,
    PRIMARY KEY (collection,line)
);
CREATE INDEX IF NOT EXISTS punch_line_record ON punch_line(record);
CREATE TABLE IF NOT EXISTS punch_witness (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    collection TEXT NOT NULL,
    line INTEGER,
    device TEXT,
    stamp TEXT NOT NULL,
    operator TEXT,
    kind TEXT NOT NULL,
    detail TEXT
);
