CREATE TABLE IF NOT EXISTS rail_panel (
    code TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    fixture TEXT,
    network TEXT NOT NULL,
    cabinet INTEGER NOT NULL,
    channel INTEGER NOT NULL,
    first INTEGER NOT NULL,
    face TEXT NOT NULL,
    bundle INTEGER NOT NULL,
    workers INTEGER NOT NULL,
    palette INTEGER NOT NULL,
    trace INTEGER NOT NULL,
    printer TEXT,
    schedule TEXT,
    signoff INTEGER,
    battery INTEGER NOT NULL,
    desk TEXT,
    busy INTEGER NOT NULL DEFAULT 0,
    generation INTEGER NOT NULL DEFAULT 0,
    operator TEXT,
    connected INTEGER NOT NULL DEFAULT 1,
    updated TEXT
);

CREATE TABLE IF NOT EXISTS rail_socket (
    panel TEXT NOT NULL,
    address INTEGER NOT NULL,
    place TEXT,
    sku TEXT NOT NULL,
    capacity INTEGER NOT NULL,
    face TEXT NOT NULL,
    unit TEXT NOT NULL,
    package_milli INTEGER NOT NULL,
    edition TEXT NOT NULL,
    stock TEXT,
    heading TEXT,
    tail TEXT,
    voltage INTEGER NOT NULL,
    active INTEGER NOT NULL,
    successor TEXT,
    binding INTEGER NOT NULL,
    operator TEXT NOT NULL,
    updated TEXT NOT NULL,
    PRIMARY KEY(panel,address)
);

CREATE INDEX IF NOT EXISTS rail_stock ON rail_socket(sku,panel,place);

CREATE TABLE IF NOT EXISTS rail_image (
    panel TEXT NOT NULL,
    address INTEGER NOT NULL,
    revision INTEGER NOT NULL,
    article TEXT,
    amount INTEGER,
    alternate INTEGER,
    title TEXT,
    image TEXT,
    packet TEXT,
    batch TEXT,
    ticket TEXT,
    seen TEXT,
    PRIMARY KEY(panel,address)
);

CREATE TABLE IF NOT EXISTS rail_motion (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    panel TEXT NOT NULL,
    address INTEGER,
    stamp TEXT NOT NULL,
    kind TEXT NOT NULL,
    operator TEXT NOT NULL,
    document TEXT,
    memo TEXT,
    previous TEXT,
    current TEXT
);

CREATE INDEX IF NOT EXISTS rail_changes ON rail_motion(panel,address,stamp);

CREATE TABLE IF NOT EXISTS rail_order (
    id TEXT PRIMARY KEY,
    panel TEXT NOT NULL,
    store_id TEXT NOT NULL,
    title TEXT NOT NULL,
    day TEXT NOT NULL,
    compiled TEXT NOT NULL,
    issuer TEXT NOT NULL,
    origin TEXT NOT NULL,
    template TEXT,
    generation INTEGER NOT NULL,
    pieces INTEGER NOT NULL,
    price_changes INTEGER NOT NULL,
    caption TEXT,
    original TEXT,
    status TEXT NOT NULL,
    signer TEXT,
    signature TEXT,
    finding TEXT,
    started TEXT,
    finished TEXT,
    successes INTEGER NOT NULL DEFAULT 0,
    exceptions INTEGER NOT NULL DEFAULT 0,
    updated TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS rail_issue ON rail_order(panel,day,status);

CREATE TABLE IF NOT EXISTS rail_letter (
    booklet TEXT NOT NULL,
    position INTEGER NOT NULL,
    address INTEGER NOT NULL,
    binding INTEGER,
    sku TEXT NOT NULL,
    amount INTEGER NOT NULL,
    display INTEGER NOT NULL,
    listed INTEGER,
    method TEXT NOT NULL,
    prior TEXT,
    desired TEXT NOT NULL,
    source TEXT NOT NULL,
    samples TEXT NOT NULL,
    outcome TEXT NOT NULL,
    film TEXT,
    instruction TEXT,
    last_memo TEXT,
    PRIMARY KEY(booklet,position)
);

CREATE INDEX IF NOT EXISTS rail_item ON rail_letter(sku,address,booklet);

CREATE TABLE IF NOT EXISTS rail_cycle (
    id TEXT PRIMARY KEY,
    panel TEXT NOT NULL,
    booklet TEXT NOT NULL,
    started TEXT NOT NULL,
    ended TEXT,
    operator TEXT NOT NULL,
    mode TEXT NOT NULL,
    route TEXT NOT NULL,
    total INTEGER NOT NULL,
    status TEXT NOT NULL,
    sequence INTEGER NOT NULL,
    sent INTEGER DEFAULT 0,
    held INTEGER DEFAULT 0,
    failed INTEGER DEFAULT 0,
    stats TEXT,
    memo TEXT
);

CREATE TABLE IF NOT EXISTS rail_reply (
    ticket TEXT PRIMARY KEY,
    cycle TEXT NOT NULL,
    booklet TEXT NOT NULL,
    panel TEXT NOT NULL,
    address INTEGER NOT NULL,
    place INTEGER NOT NULL,
    ordinal INTEGER NOT NULL,
    page INTEGER NOT NULL,
    coming INTEGER NOT NULL,
    slot INTEGER NOT NULL,
    printer INTEGER NOT NULL,
    sku TEXT NOT NULL,
    notice TEXT NOT NULL,
    device TEXT NOT NULL,
    state TEXT NOT NULL,
    issued TEXT NOT NULL,
    arrived TEXT,
    signature TEXT,
    memo TEXT
);

CREATE INDEX IF NOT EXISTS rail_batch_reply ON rail_reply(cycle,ordinal);

CREATE INDEX IF NOT EXISTS rail_response ON rail_reply(panel,address,state);

CREATE TABLE IF NOT EXISTS rail_survey (
    id TEXT PRIMARY KEY,
    opened TEXT,
    panel TEXT,
    fixture TEXT,
    operator TEXT,
    business_day TEXT,
    purpose TEXT,
    notes TEXT,
    inspected INTEGER DEFAULT 0,
    matched INTEGER DEFAULT 0,
    differences INTEGER DEFAULT 0,
    skipped INTEGER DEFAULT 0,
    printed TEXT,
    closed TEXT,
    signer TEXT,
    status TEXT
);

CREATE TABLE IF NOT EXISTS rail_reading (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    survey TEXT NOT NULL,
    address INTEGER NOT NULL,
    place TEXT,
    sku TEXT NOT NULL,
    barcode TEXT,
    observed TEXT,
    listed TEXT,
    expected TEXT,
    machine TEXT,
    source TEXT,
    phase TEXT NOT NULL,
    defects TEXT NOT NULL,
    gap INTEGER,
    employee TEXT,
    inspected TEXT,
    memo TEXT,
    remedy TEXT,
    reassigned TEXT,
    resolved TEXT,
    UNIQUE(survey,address)
);

CREATE INDEX IF NOT EXISTS rail_survey_stock ON rail_reading(sku,survey);
