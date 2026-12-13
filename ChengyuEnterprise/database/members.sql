CREATE TABLE IF NOT EXISTS customer (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    phone TEXT NOT NULL,
    store_id TEXT NOT NULL,
    region TEXT NOT NULL,
    currency TEXT NOT NULL,
    tier TEXT NOT NULL,
    points INTEGER NOT NULL DEFAULT 0,
    balance INTEGER NOT NULL DEFAULT 0,
    lifetime_spend INTEGER DEFAULT 0,
    lifetime_visits INTEGER DEFAULT 0,
    joined_at TEXT NOT NULL,
    updated_at TEXT,
    last_sale TEXT,
    birthday TEXT,
    status TEXT NOT NULL DEFAULT 'active',
    merged_into TEXT,
    source TEXT,
    favorite_store TEXT,
    email TEXT,
    note TEXT DEFAULT '',
    opt_in INTEGER DEFAULT 0
);
CREATE INDEX IF NOT EXISTS customer_tier ON customer(tier,status);
CREATE INDEX IF NOT EXISTS customer_phone ON customer(phone,region);
CREATE INDEX IF NOT EXISTS customer_title ON customer(name);
CREATE INDEX IF NOT EXISTS customer_store ON customer(store_id,joined_at);

CREATE TABLE IF NOT EXISTS identity_card (
    number TEXT PRIMARY KEY,
    member_id TEXT REFERENCES customer(id),
    kind TEXT,
    opened TEXT,
    status TEXT NOT NULL,
    closed TEXT,
    successor TEXT,
    remark TEXT
);
CREATE INDEX IF NOT EXISTS member_cards ON identity_card(member_id);

CREATE TABLE IF NOT EXISTS customer_log (
    id TEXT PRIMARY KEY,
    member_id TEXT REFERENCES customer(id),
    kind TEXT,
    store_id TEXT,
    operator TEXT,
    created_at TEXT,
    field TEXT,
    old TEXT,
    new TEXT,
    reason TEXT
);
CREATE INDEX IF NOT EXISTS profile_changes ON customer_log(member_id,created_at);

CREATE TABLE IF NOT EXISTS club_group (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    owner_id TEXT NOT NULL REFERENCES customer(id),
    status TEXT,
    created_at TEXT,
    store_id TEXT,
    shared INTEGER NOT NULL,
    note TEXT
);
CREATE TABLE IF NOT EXISTS club_link (
    group_id TEXT REFERENCES club_group(id),
    member_id TEXT REFERENCES customer(id),
    relation TEXT NOT NULL,
    joined TEXT,
    closed TEXT,
    allowance INTEGER,
    PRIMARY KEY(group_id,member_id)
);

CREATE TABLE IF NOT EXISTS points_log (
    id TEXT PRIMARY KEY,
    member_id TEXT REFERENCES customer(id),
    store_id TEXT,
    kind TEXT,
    delta INTEGER,
    balance INTEGER,
    reason TEXT,
    ref TEXT,
    created_at TEXT,
    operator TEXT,
    expiry TEXT
);
CREATE INDEX IF NOT EXISTS points_member ON points_log(member_id,created_at DESC);
CREATE INDEX IF NOT EXISTS points_by_sale ON points_log(ref,member_id);

CREATE TABLE IF NOT EXISTS points_lot (
    id TEXT PRIMARY KEY REFERENCES points_log(id),
    member_id TEXT REFERENCES customer(id),
    amount INTEGER,
    remaining INTEGER,
    expiry TEXT,
    status TEXT
);
CREATE INDEX IF NOT EXISTS points_aging ON points_lot(member_id,expiry,status);

CREATE TABLE IF NOT EXISTS points_spent (
    movement TEXT REFERENCES points_log(id),
    lot_id TEXT REFERENCES points_lot(id),
    amount INTEGER NOT NULL,
    PRIMARY KEY(movement,lot_id)
);

CREATE TABLE IF NOT EXISTS purse (
    id TEXT PRIMARY KEY,
    member_id TEXT REFERENCES customer(id),
    store_id TEXT,
    kind TEXT,
    method TEXT,
    currency TEXT,
    delta INTEGER,
    balance INTEGER,
    reason TEXT,
    ref TEXT,
    created_at TEXT,
    operator TEXT
);
CREATE INDEX IF NOT EXISTS wallet_member ON purse(member_id,created_at DESC);
CREATE INDEX IF NOT EXISTS wallet_source ON purse(ref);

CREATE TABLE IF NOT EXISTS customer_merge (
    id TEXT PRIMARY KEY,
    source_id TEXT,
    target_id TEXT,
    store_id TEXT,
    operator TEXT,
    transferred_points INTEGER,
    transferred_balance INTEGER,
    created_at TEXT,
    reason TEXT,
    status TEXT
);

CREATE TABLE IF NOT EXISTS club_award (
    id TEXT PRIMARY KEY,
    name TEXT,
    sku TEXT,
    required INTEGER,
    extra INTEGER,
    qty_milli INTEGER,
    starts TEXT,
    ends TEXT,
    stock INTEGER,
    limit_per_member INTEGER,
    store_id TEXT,
    enabled INTEGER
);
CREATE TABLE IF NOT EXISTS award_ticket (
    id TEXT PRIMARY KEY,
    award TEXT REFERENCES club_award(id),
    member_id TEXT REFERENCES customer(id),
    pieces INTEGER,
    points INTEGER,
    extra INTEGER,
    movement TEXT,
    status TEXT,
    created_at TEXT,
    completed TEXT,
    operator TEXT,
    warehouse TEXT
);
CREATE INDEX IF NOT EXISTS redemptions ON award_ticket(member_id,award,status);

CREATE TABLE IF NOT EXISTS grade_period (
    id TEXT PRIMARY KEY,
    member_id TEXT REFERENCES customer(id),
    old_tier TEXT,
    tier TEXT,
    start TEXT,
    until TEXT,
    reason TEXT,
    qualifying_spend INTEGER,
    visits INTEGER,
    created_at TEXT
);
CREATE INDEX IF NOT EXISTS grades_by_member ON grade_period(member_id,start);

CREATE TABLE IF NOT EXISTS contact_point (
    id TEXT PRIMARY KEY,
    member_id TEXT REFERENCES customer(id),
    name TEXT,
    phone TEXT,
    region TEXT,
    city TEXT,
    street TEXT,
    postcode TEXT,
    label TEXT,
    preferred INTEGER,
    disabled INTEGER,
    updated_at TEXT
);
CREATE INDEX IF NOT EXISTS addresses ON contact_point(member_id,preferred);
CREATE TABLE IF NOT EXISTS transfer_book (
    id TEXT PRIMARY KEY,
    store_id TEXT,
    created_at TEXT,
    source TEXT,
    entries INTEGER,
    added INTEGER,
    changed INTEGER,
    matched INTEGER,
    rejected INTEGER,
    details TEXT
);
