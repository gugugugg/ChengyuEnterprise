CREATE TABLE IF NOT EXISTS campaign (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    kind TEXT NOT NULL,
    store_id TEXT,
    starts TEXT NOT NULL,
    ends TEXT NOT NULL,
    status TEXT NOT NULL,
    threshold INTEGER DEFAULT 0,
    amount INTEGER DEFAULT 0,
    rate_bp INTEGER DEFAULT 0,
    category TEXT,
    sku TEXT,
    tier TEXT,
    stackable INTEGER DEFAULT 0,
    priority INTEGER DEFAULT 0,
    days TEXT,
    clock_from TEXT,
    clock_to TEXT,
    budget INTEGER,
    spent INTEGER DEFAULT 0,
    quota INTEGER,
    issued INTEGER DEFAULT 0,
    max_per_member INTEGER,
    rule TEXT,
    created_at TEXT,
    updated_at TEXT,
    created_by TEXT,
    remark TEXT
);
CREATE INDEX IF NOT EXISTS promotion_shop ON campaign(status,store_id,starts,ends);
CREATE INDEX IF NOT EXISTS promotion_type ON campaign(kind,status);

CREATE TABLE IF NOT EXISTS campaign_store (
    campaign_id TEXT REFERENCES campaign(id),
    store_id TEXT,
    PRIMARY KEY(campaign_id,store_id)
);
CREATE TABLE IF NOT EXISTS campaign_sku (
    campaign_id TEXT REFERENCES campaign(id),
    sku TEXT,
    relation TEXT,
    qty_milli INTEGER,
    PRIMARY KEY(campaign_id,sku,relation)
);

CREATE TABLE IF NOT EXISTS campaign_log (
    id TEXT PRIMARY KEY,
    campaign_id TEXT REFERENCES campaign(id),
    created_at TEXT,
    operator TEXT,
    note TEXT,
    old_state TEXT,
    new_state TEXT
);

CREATE TABLE IF NOT EXISTS coupon (
    code TEXT PRIMARY KEY,
    promotion_id TEXT REFERENCES campaign(id),
    member_id TEXT REFERENCES customer(id),
    store_id TEXT,
    issued_at TEXT NOT NULL,
    starts TEXT,
    expires TEXT,
    status TEXT,
    used_at TEXT,
    order_id TEXT,
    source TEXT,
    transferred_from TEXT
);
CREATE INDEX IF NOT EXISTS coupon_owner ON coupon(member_id,status);
CREATE INDEX IF NOT EXISTS coupon_ticket ON coupon(order_id);
CREATE INDEX IF NOT EXISTS promo_issue ON coupon(promotion_id,member_id);

CREATE TABLE IF NOT EXISTS benefit (
    id TEXT PRIMARY KEY,
    order_id TEXT REFERENCES ticket(id),
    promotion_id TEXT,
    store_id TEXT,
    member_id TEXT,
    coupon TEXT,
    amount INTEGER,
    rollback INTEGER DEFAULT 0,
    name TEXT,
    created_at TEXT
);
CREATE INDEX IF NOT EXISTS benefit_ticket ON benefit(order_id);
CREATE INDEX IF NOT EXISTS benefit_campaign ON benefit(promotion_id,member_id,created_at);

CREATE TABLE IF NOT EXISTS market_segment (
    id TEXT PRIMARY KEY,
    title TEXT,
    store_id TEXT,
    member_filter TEXT,
    description TEXT,
    owner TEXT,
    created_at TEXT
);
CREATE TABLE IF NOT EXISTS market_delivery (
    id TEXT PRIMARY KEY,
    segment_id TEXT,
    campaign_id TEXT,
    promo_title TEXT,
    store_id TEXT,
    started_at TEXT,
    sent INTEGER,
    skipped INTEGER,
    channel TEXT
);
