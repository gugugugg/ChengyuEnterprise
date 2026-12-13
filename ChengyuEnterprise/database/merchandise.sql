CREATE TABLE IF NOT EXISTS sales_target (
    id TEXT PRIMARY KEY,
    store_id TEXT NOT NULL,
    name TEXT NOT NULL,
    starts TEXT NOT NULL,
    ends TEXT NOT NULL,
    version INTEGER NOT NULL,
    title TEXT,
    author TEXT,
    created TEXT,
    region TEXT,
    currency TEXT NOT NULL,
    kind TEXT NOT NULL,
    stage TEXT,
    distribution TEXT,
    terms TEXT NOT NULL,
    source TEXT,
    supersedes TEXT,
    approver TEXT,
    confirmed TEXT,
    discussion TEXT
);
CREATE INDEX IF NOT EXISTS target_valid ON sales_target(starts,ends,stage);
CREATE TABLE IF NOT EXISTS target_day (
    target TEXT NOT NULL REFERENCES sales_target(id),
    item TEXT NOT NULL,
    metric TEXT NOT NULL,
    store TEXT NOT NULL,
    department TEXT,
    day TEXT NOT NULL,
    basis INTEGER,
    amount INTEGER,
    fixed INTEGER,
    original INTEGER,
    memo TEXT,
    schedule TEXT,
    PRIMARY KEY(target,item,store,day)
);
CREATE INDEX IF NOT EXISTS target_by_store ON target_day(store,day,metric);
CREATE TABLE IF NOT EXISTS sales_review (
    id TEXT PRIMARY KEY,
    target TEXT REFERENCES sales_target(id),
    created TEXT,
    store TEXT,
    department TEXT,
    day TEXT,
    type TEXT,
    item TEXT,
    summary TEXT,
    actions TEXT,
    owner TEXT,
    due TEXT,
    state TEXT,
    response TEXT,
    closed TEXT
);
CREATE TABLE IF NOT EXISTS floor_fixture (
    store_id TEXT NOT NULL,
    code TEXT NOT NULL,
    name TEXT NOT NULL,
    floor TEXT,
    area TEXT NOT NULL,
    family TEXT,
    location TEXT,
    width INTEGER,
    tiers INTEGER,
    capacity INTEGER,
    active INTEGER,
    lead TEXT,
    PRIMARY KEY(store_id,code)
);
CREATE TABLE IF NOT EXISTS floor_link (
    store_id TEXT NOT NULL,
    source TEXT NOT NULL,
    target TEXT NOT NULL,
    steps INTEGER NOT NULL,
    one_way INTEGER,
    active INTEGER,
    PRIMARY KEY(store_id,source,target)
);
CREATE TABLE IF NOT EXISTS floor_placement (
    id TEXT PRIMARY KEY,
    store_id TEXT,
    sku TEXT,
    fixture TEXT,
    face INTEGER,
    depth INTEGER,
    units INTEGER,
    sequence INTEGER,
    pinned INTEGER,
    since TEXT,
    through TEXT,
    origin TEXT,
    editor TEXT,
    created TEXT,
    batch TEXT
);
CREATE INDEX IF NOT EXISTS fixture_items ON floor_placement(store_id,fixture,through);
CREATE INDEX IF NOT EXISTS product_display ON floor_placement(store_id,sku,since);
CREATE TABLE IF NOT EXISTS floor_event (
    id TEXT PRIMARY KEY,
    store_id TEXT,
    title TEXT,
    stage TEXT,
    effective TEXT,
    sample_start TEXT,
    sample_end TEXT,
    author TEXT,
    decided TEXT,
    signer TEXT,
    created TEXT,
    conditions TEXT,
    summary TEXT,
    comparison TEXT,
    comments TEXT
);
CREATE TABLE IF NOT EXISTS display_change (
    proposal TEXT REFERENCES floor_event(id),
    position INTEGER,
    sku TEXT,
    pair TEXT,
    original TEXT,
    destination TEXT,
    reason TEXT,
    face INTEGER,
    depth INTEGER,
    expected INTEGER,
    priority INTEGER,
    active INTEGER,
    notes TEXT,
    result TEXT,
    PRIMARY KEY(proposal,position)
);
CREATE TABLE IF NOT EXISTS display_check (
    id TEXT PRIMARY KEY,
    store_id TEXT,
    fixture TEXT,
    recorded TEXT,
    sku TEXT,
    expected INTEGER,
    units INTEGER,
    gap INTEGER,
    batch TEXT,
    tag TEXT,
    clerk TEXT,
    issue TEXT,
    state TEXT,
    completion TEXT,
    response TEXT
);
CREATE INDEX IF NOT EXISTS shelf_walk ON display_check(store_id,recorded);
CREATE TABLE IF NOT EXISTS range_review (
    id TEXT PRIMARY KEY,
    store_id TEXT NOT NULL,
    title TEXT,
    starts TEXT,
    ends TEXT,
    author TEXT,
    state TEXT,
    created TEXT,
    department TEXT,
    scoring TEXT,
    filters TEXT,
    confirmed TEXT,
    approver TEXT,
    note TEXT,
    executed TEXT
);
CREATE TABLE IF NOT EXISTS range_decision (
    review TEXT REFERENCES range_review(id),
    position INTEGER,
    sku TEXT,
    reason TEXT,
    score INTEGER,
    margin INTEGER,
    sales INTEGER,
    tickets INTEGER,
    suggested TEXT,
    choice TEXT,
    data TEXT,
    remarks TEXT,
    start_date TEXT,
    result TEXT,
    PRIMARY KEY(review,position)
);
CREATE TABLE IF NOT EXISTS local_range (
    store_id TEXT NOT NULL,
    sku TEXT NOT NULL,
    effective TEXT,
    active INTEGER,
    origin TEXT,
    reason TEXT,
    PRIMARY KEY(store_id,sku,effective)
);
