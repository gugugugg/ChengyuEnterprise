CREATE TABLE IF NOT EXISTS handoff (
    id TEXT PRIMARY KEY,
    store_id TEXT,
    warehouse TEXT,
    currency TEXT,
    label TEXT,
    first_day TEXT,
    as_of TEXT,
    owner TEXT,
    state TEXT,
    opened TEXT,
    changed TEXT,
    notes TEXT,
    moved TEXT,
    ended TEXT,
    last_notice INTEGER DEFAULT 0,
    last_check TEXT
);
CREATE INDEX IF NOT EXISTS handoff_store ON handoff(store_id,state);

CREATE TABLE IF NOT EXISTS handoff_book (
    id TEXT REFERENCES handoff(id),
    book TEXT,
    title TEXT,
    state TEXT,
    position INTEGER DEFAULT 0,
    collected_at TEXT,
    baseline INTEGER,
    sent INTEGER DEFAULT 0,
    signed INTEGER DEFAULT 0,
    signed_through INTEGER DEFAULT 0,
    latest_receipt TEXT,
    PRIMARY KEY(id,book)
);

CREATE TABLE IF NOT EXISTS handoff_action (
    seq INTEGER PRIMARY KEY,
    run_id TEXT REFERENCES handoff(id),
    book TEXT,
    action TEXT,
    prior TEXT,
    current TEXT,
    actor TEXT,
    occurred TEXT,
    note TEXT,
    reference TEXT
);

CREATE TABLE IF NOT EXISTS handoff_signal (
    position INTEGER PRIMARY KEY,
    book TEXT,
    kind TEXT,
    source_no TEXT,
    store_id TEXT,
    currency TEXT,
    occurred TEXT
);
CREATE INDEX IF NOT EXISTS handoff_by_shop ON handoff_signal(store_id,book,position);
CREATE INDEX IF NOT EXISTS handoff_by_region ON handoff_signal(currency,book,position);

CREATE TABLE IF NOT EXISTS handoff_notice (
    run_id TEXT REFERENCES handoff(id),
    seq INTEGER,
    book TEXT,
    kind TEXT,
    ref TEXT,
    batch TEXT,
    position INTEGER,
    day TEXT,
    occurred TEXT,
    payload TEXT,
    state TEXT,
    packet TEXT,
    send_count INTEGER DEFAULT 0,
    received TEXT,
    confirmed TEXT,
    flag TEXT,
    reason TEXT,
    PRIMARY KEY(run_id,seq)
);
CREATE INDEX IF NOT EXISTS handoff_outgoing ON handoff_notice(run_id,book,state,seq);
CREATE INDEX IF NOT EXISTS handoff_document ON handoff_notice(run_id,kind,ref);
CREATE INDEX IF NOT EXISTS handoff_seal ON handoff_notice(packet);

CREATE TABLE IF NOT EXISTS handoff_dispatch (
    id TEXT PRIMARY KEY,
    run_id TEXT REFERENCES handoff(id),
    book TEXT,
    kind TEXT,
    origin TEXT,
    state TEXT,
    actor TEXT,
    created TEXT,
    sent TEXT,
    receipt TEXT,
    confirmed TEXT,
    entries INTEGER,
    low_mark INTEGER,
    high_mark INTEGER,
    reply TEXT,
    attempts INTEGER DEFAULT 0,
    explanation TEXT
);
CREATE INDEX IF NOT EXISTS handoff_dispatch_due ON handoff_dispatch(run_id,state,book);

CREATE TABLE IF NOT EXISTS handoff_contents (
    packet TEXT REFERENCES handoff_dispatch(id),
    line_no INTEGER,
    seq INTEGER,
    PRIMARY KEY(packet,line_no)
);
CREATE INDEX IF NOT EXISTS handoff_history ON handoff_contents(packet,seq);

CREATE TABLE IF NOT EXISTS handoff_receipt (
    receipt TEXT PRIMARY KEY,
    run_id TEXT REFERENCES handoff(id),
    packet TEXT REFERENCES handoff_dispatch(id),
    accepted_at TEXT,
    posted INTEGER,
    held INTEGER,
    duplicates INTEGER,
    message TEXT
);

CREATE TRIGGER IF NOT EXISTS handoff_ticket AFTER INSERT ON ticket
WHEN EXISTS (SELECT 1 FROM handoff WHERE store_id=NEW.store_id AND ended IS NULL)
BEGIN
    INSERT INTO handoff_signal(book,kind,source_no,store_id,currency,occurred)
    VALUES('sales','sale',NEW.id,NEW.store_id,NEW.currency,NEW.created_at);
END;

CREATE TRIGGER IF NOT EXISTS handoff_refund AFTER INSERT ON refund
WHEN EXISTS (SELECT 1 FROM handoff WHERE store_id=NEW.store_id AND ended IS NULL)
BEGIN
    INSERT INTO handoff_signal(book,kind,source_no,store_id,currency,occurred)
    VALUES('sales','refund',NEW.id,NEW.store_id,NEW.currency,NEW.created_at);
END;

CREATE TRIGGER IF NOT EXISTS handoff_voucher AFTER INSERT ON voucher
WHEN EXISTS (SELECT 1 FROM handoff WHERE store_id=NEW.store_id AND ended IS NULL)
BEGIN
    INSERT INTO handoff_signal(book,kind,source_no,store_id,currency,occurred)
    VALUES('ledger','voucher',NEW.id,NEW.store_id,NEW.currency,NEW.created_at);
END;

CREATE TRIGGER IF NOT EXISTS handoff_amend_voucher AFTER UPDATE OF status,reversed_by ON voucher
WHEN EXISTS (SELECT 1 FROM handoff WHERE store_id=NEW.store_id AND ended IS NULL)
BEGIN
    INSERT INTO handoff_signal(book,kind,source_no,store_id,currency,occurred)
    VALUES('ledger','voucher',NEW.id,NEW.store_id,NEW.currency,NEW.created_at);
END;

CREATE TRIGGER IF NOT EXISTS handoff_join AFTER INSERT ON customer
WHEN EXISTS (SELECT 1 FROM handoff WHERE currency=NEW.currency AND ended IS NULL)
BEGIN
    INSERT INTO handoff_signal(book,kind,source_no,store_id,currency,occurred)
    VALUES('club','client',NEW.id,NEW.store_id,NEW.currency,NEW.joined_at);
END;

CREATE TRIGGER IF NOT EXISTS handoff_card AFTER UPDATE OF balance,points,tier,status,name,
    lifetime_spend,lifetime_visits ON customer
WHEN EXISTS (SELECT 1 FROM handoff WHERE currency=NEW.currency AND ended IS NULL)
BEGIN
    INSERT INTO handoff_signal(book,kind,source_no,store_id,currency,occurred)
    VALUES('club','client',NEW.id,NEW.store_id,NEW.currency,coalesce(NEW.updated_at,NEW.joined_at));
END;

CREATE TRIGGER IF NOT EXISTS handoff_funds AFTER INSERT ON purse
WHEN EXISTS (SELECT 1 FROM handoff WHERE currency=NEW.currency AND ended IS NULL)
BEGIN
    INSERT INTO handoff_signal(book,kind,source_no,store_id,currency,occurred)
    VALUES('club','purse',NEW.id,NEW.store_id,NEW.currency,NEW.created_at);
END;

CREATE TRIGGER IF NOT EXISTS handoff_points AFTER INSERT ON points_log
WHEN EXISTS (SELECT 1 FROM handoff WHERE ended IS NULL)
BEGIN
    INSERT INTO handoff_signal(book,kind,source_no,store_id,currency,occurred)
    SELECT 'club','points',NEW.id,NEW.store_id,currency,NEW.created_at FROM customer WHERE id=NEW.member_id;
END;
