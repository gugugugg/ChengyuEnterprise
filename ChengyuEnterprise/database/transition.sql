CREATE TABLE IF NOT EXISTS transfer_booklet (
    id TEXT PRIMARY KEY,
    store_id TEXT NOT NULL,
    source TEXT NOT NULL,
    family TEXT NOT NULL,
    title TEXT NOT NULL,
    as_of TEXT NOT NULL,
    label TEXT,
    criteria TEXT,
    file_name TEXT,
    status TEXT,
    collector TEXT,
    collected_at TEXT,
    sealed_at TEXT,
    expected INTEGER,
    part_rows INTEGER,
    submitted_at TEXT,
    confirmed_by TEXT,
    confirmed_at TEXT,
    notes TEXT
);
CREATE INDEX IF NOT EXISTS transfer_book_by_store ON transfer_booklet(store_id,family,as_of);

CREATE TABLE IF NOT EXISTS transfer_row (
    booklet TEXT REFERENCES transfer_booklet(id),
    line_no INTEGER,
    source_no TEXT,
    title TEXT,
    body TEXT,
    source_sheet TEXT,
    PRIMARY KEY(booklet,line_no)
);
CREATE INDEX IF NOT EXISTS transfer_source ON transfer_row(booklet,source_no);

CREATE TABLE IF NOT EXISTS transfer_packet (
    booklet TEXT REFERENCES transfer_booklet(id),
    part_no INTEGER NOT NULL,
    begin_line INTEGER NOT NULL,
    end_line INTEGER NOT NULL,
    received INTEGER,
    updated_at TEXT,
    PRIMARY KEY(booklet,part_no)
);

CREATE TABLE IF NOT EXISTS transfer_log (
    seq INTEGER PRIMARY KEY,
    booklet TEXT REFERENCES transfer_booklet(id),
    kind TEXT,
    line_no INTEGER,
    clerk TEXT,
    occurred_at TEXT,
    description TEXT,
    original TEXT,
    amended TEXT
);

CREATE TABLE IF NOT EXISTS transfer_dictionary (
    store_id TEXT,
    profile TEXT,
    field TEXT,
    source_value TEXT,
    value TEXT,
    explanation TEXT,
    operator TEXT,
    changed_at TEXT,
    PRIMARY KEY(store_id,profile,field,source_value)
);
