CREATE TABLE IF NOT EXISTS delivery_subscription (
    desk TEXT NOT NULL,
    family TEXT NOT NULL,
    title TEXT,
    state TEXT,
    activated TEXT,
    last_release INTEGER NOT NULL DEFAULT 0,
    last_packet TEXT,
    installed TEXT,
    operator TEXT,
    PRIMARY KEY(desk,family)
);

CREATE TABLE IF NOT EXISTS delivered_pack (
    id TEXT PRIMARY KEY,
    desk TEXT,
    family TEXT,
    kind TEXT,
    title TEXT,
    created_at TEXT,
    low_mark INTEGER,
    high_mark INTEGER,
    parts INTEGER,
    entries INTEGER,
    tokens INTEGER,
    state TEXT,
    registered TEXT,
    installed TEXT,
    receipt TEXT,
    ack_at TEXT,
    operator TEXT,
    note TEXT
);
CREATE INDEX IF NOT EXISTS packs_by_desk ON delivered_pack(desk,family,state,high_mark);

CREATE TABLE IF NOT EXISTS delivered_part (
    pack TEXT REFERENCES delivered_pack(id),
    part INTEGER,
    arrived TEXT,
    n INTEGER,
    aliases INTEGER,
    PRIMARY KEY(pack,part)
);

CREATE TABLE IF NOT EXISTS delivered_row (
    pack TEXT REFERENCES delivered_pack(id),
    line_no INTEGER,
    part INTEGER,
    release_no INTEGER,
    object_id INTEGER,
    revision INTEGER,
    local_no TEXT,
    starts TEXT,
    body TEXT,
    PRIMARY KEY(pack,line_no)
);
CREATE INDEX IF NOT EXISTS paper_card ON delivered_row(pack,object_id,revision);

CREATE TABLE IF NOT EXISTS delivered_token (
    pack TEXT REFERENCES delivered_pack(id),
    object_id INTEGER,
    assignment INTEGER,
    channel TEXT,
    token TEXT,
    printed TEXT,
    factor TEXT,
    starts TEXT,
    ends TEXT,
    origin TEXT,
    PRIMARY KEY(pack,assignment)
);

CREATE TABLE IF NOT EXISTS reading_card (
    desk TEXT,
    family TEXT,
    object_id INTEGER,
    revision INTEGER,
    release_no INTEGER,
    local_no TEXT,
    starts TEXT,
    pack TEXT REFERENCES delivered_pack(id),
    section TEXT,
    name TEXT,
    state TEXT,
    body TEXT,
    PRIMARY KEY(desk,family,object_id,revision)
);
CREATE INDEX IF NOT EXISTS reading_by_date ON reading_card(desk,family,local_no,starts);
CREATE INDEX IF NOT EXISTS reading_by_section ON reading_card(desk,family,section);

CREATE TABLE IF NOT EXISTS reading_token (
    desk TEXT,
    family TEXT,
    assignment INTEGER,
    object_id INTEGER,
    token TEXT,
    channel TEXT,
    printed TEXT,
    factor TEXT,
    starts TEXT,
    ends TEXT,
    origin TEXT,
    pack TEXT,
    PRIMARY KEY(desk,family,assignment)
);
CREATE INDEX IF NOT EXISTS scan_in_book ON reading_token(desk,family,token,starts);
CREATE INDEX IF NOT EXISTS scan_source ON reading_token(desk,family,object_id);

CREATE TABLE IF NOT EXISTS delivery_return (
    id TEXT PRIMARY KEY,
    pack TEXT REFERENCES delivered_pack(id),
    decision TEXT,
    records INTEGER,
    tokens INTEGER,
    signed_by TEXT,
    signed_at TEXT,
    comment TEXT,
    dispatched_at TEXT,
    stamp TEXT
);
CREATE INDEX IF NOT EXISTS rd_receipt ON delivery_return(pack,signed_at);

CREATE TABLE IF NOT EXISTS reading_access (
    id INTEGER PRIMARY KEY,
    trial TEXT,
    desk TEXT,
    family TEXT,
    channel TEXT,
    clerk TEXT,
    mode TEXT,
    token TEXT,
    local_no TEXT,
    object_id INTEGER,
    revision INTEGER,
    source TEXT,
    result TEXT,
    registered_at TEXT,
    previous_value TEXT,
    proposed_value TEXT,
    receipt TEXT
);
CREATE INDEX IF NOT EXISTS read_by_trial ON reading_access(trial,channel,registered_at);
CREATE INDEX IF NOT EXISTS read_by_object ON reading_access(family,local_no,object_id);
