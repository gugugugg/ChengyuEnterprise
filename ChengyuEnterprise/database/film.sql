CREATE TABLE IF NOT EXISTS film_volume(
    id TEXT PRIMARY KEY,
    label TEXT NOT NULL,
    branch TEXT NOT NULL,
    warehouse TEXT NOT NULL,
    currency TEXT NOT NULL,
    edition INTEGER NOT NULL,
    start_date TEXT NOT NULL,
    end_date TEXT NOT NULL,
    purpose TEXT NOT NULL,
    template TEXT NOT NULL,
    format TEXT NOT NULL,
    encoding TEXT NOT NULL,
    line_width INTEGER NOT NULL,
    order_by TEXT NOT NULL,
    scope TEXT NOT NULL,
    section TEXT,
    hold_until TEXT,
    state TEXT NOT NULL,
    created TEXT NOT NULL,
    creator TEXT NOT NULL,
    prepared TEXT,
    sealed TEXT,
    keeper TEXT,
    origin TEXT,
    originals INTEGER NOT NULL DEFAULT 0,
    leaves INTEGER NOT NULL DEFAULT 0,
    frames INTEGER NOT NULL DEFAULT 0,
    payload_bytes INTEGER NOT NULL DEFAULT 0,
    net INTEGER NOT NULL DEFAULT 0,
    tax INTEGER NOT NULL DEFAULT 0,
    issued_count INTEGER NOT NULL DEFAULT 0,
    box TEXT,
    box_slot INTEGER,
    notes TEXT
);
CREATE INDEX IF NOT EXISTS idx_roll_branch ON film_volume(branch,end_date,state);

CREATE TABLE IF NOT EXISTS film_source(
    volume TEXT REFERENCES film_volume(id),
    serial INTEGER,
    kind TEXT NOT NULL,
    reference TEXT NOT NULL,
    parent TEXT,
    day TEXT NOT NULL,
    occurred TEXT NOT NULL,
    operator TEXT,
    title TEXT,
    client TEXT,
    shift TEXT,
    status TEXT,
    currency TEXT NOT NULL,
    amount INTEGER NOT NULL,
    tax INTEGER NOT NULL,
    qty_milli INTEGER NOT NULL,
    marks TEXT NOT NULL,
    subject TEXT NOT NULL,
    payload TEXT NOT NULL,
    PRIMARY KEY(volume,serial)
);
CREATE INDEX IF NOT EXISTS idx_roll_ref ON film_source(reference,kind);
CREATE INDEX IF NOT EXISTS idx_roll_parent ON film_source(parent);
CREATE INDEX IF NOT EXISTS idx_roll_issue ON film_source(volume,kind,day);

CREATE TABLE IF NOT EXISTS film_original(
    volume TEXT NOT NULL,
    serial INTEGER NOT NULL,
    record BLOB NOT NULL,
    row_count INTEGER NOT NULL,
    leaf INTEGER NOT NULL,
    span INTEGER NOT NULL,
    address INTEGER NOT NULL,
    length INTEGER NOT NULL,
    caption TEXT,
    PRIMARY KEY(volume,serial),
    FOREIGN KEY (volume,serial) REFERENCES film_source(volume,serial)
);

CREATE TABLE IF NOT EXISTS film_segment(
    volume TEXT NOT NULL,
    frame INTEGER NOT NULL,
    serial INTEGER NOT NULL,
    leaf INTEGER NOT NULL,
    lane INTEGER NOT NULL,
    start_row INTEGER NOT NULL,
    start_line INTEGER NOT NULL,
    line_count INTEGER NOT NULL,
    resume INTEGER NOT NULL,
    next INTEGER NOT NULL,
    PRIMARY KEY(volume,frame),
    FOREIGN KEY (volume,serial) REFERENCES film_source(volume,serial)
);
CREATE INDEX IF NOT EXISTS idx_roll_page ON film_segment(volume,leaf);
CREATE INDEX IF NOT EXISTS idx_roll_parts ON film_segment(volume,serial);

CREATE TABLE IF NOT EXISTS film_page(
    volume TEXT REFERENCES film_volume(id),
    leaf INTEGER NOT NULL,
    first_day TEXT,
    last_day TEXT,
    entries INTEGER NOT NULL,
    ends INTEGER NOT NULL,
    starts INTEGER NOT NULL,
    continued INTEGER NOT NULL,
    lines INTEGER NOT NULL,
    blank INTEGER NOT NULL,
    net INTEGER NOT NULL,
    tax INTEGER NOT NULL,
    refunded INTEGER NOT NULL,
    qty_milli INTEGER NOT NULL,
    PRIMARY KEY(volume,leaf)
);

CREATE TABLE IF NOT EXISTS film_image(
    volume TEXT PRIMARY KEY REFERENCES film_volume(id),
    published_at TEXT NOT NULL,
    note TEXT NOT NULL,
    directory BLOB NOT NULL,
    body BLOB NOT NULL
);

CREATE TABLE IF NOT EXISTS film_assessment(
    id TEXT PRIMARY KEY,
    volume TEXT REFERENCES film_volume(id),
    observed TEXT NOT NULL,
    clerk TEXT NOT NULL,
    sections TEXT NOT NULL,
    rows INTEGER NOT NULL,
    differences INTEGER NOT NULL,
    summary TEXT NOT NULL,
    remarks TEXT
);
CREATE INDEX IF NOT EXISTS idx_film_verify ON film_assessment(volume,observed);

CREATE TABLE IF NOT EXISTS film_variance(
    comparison TEXT REFERENCES film_assessment(id),
    position INTEGER,
    serial INTEGER,
    category TEXT,
    field TEXT,
    reference TEXT,
    recorded TEXT,
    actual TEXT,
    PRIMARY KEY(comparison,position)
);

CREATE TABLE IF NOT EXISTS film_cabinet(
    id TEXT PRIMARY KEY,
    store_id TEXT NOT NULL,
    title TEXT NOT NULL,
    location TEXT NOT NULL,
    custodian TEXT NOT NULL,
    current_limit INTEGER NOT NULL,
    created_at TEXT NOT NULL,
    closed_at TEXT,
    notes TEXT
);

CREATE TABLE IF NOT EXISTS film_request(
    id TEXT PRIMARY KEY,
    volume TEXT REFERENCES film_volume(id),
    store_id TEXT NOT NULL,
    branch TEXT NOT NULL,
    reader TEXT NOT NULL,
    opened TEXT NOT NULL,
    status TEXT NOT NULL,
    source TEXT NOT NULL,
    related TEXT,
    reason TEXT NOT NULL,
    reply TEXT,
    issued TEXT,
    expires TEXT,
    returned TEXT,
    reviewer TEXT,
    copies INTEGER NOT NULL,
    view_count INTEGER NOT NULL DEFAULT 0,
    print_count INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_film_pending ON film_request(branch,status,opened);
CREATE INDEX IF NOT EXISTS idx_film_retrieve ON film_request(volume,opened);
CREATE INDEX IF NOT EXISTS idx_film_requesting ON film_request(store_id,opened);

CREATE TABLE IF NOT EXISTS film_selection(
    request TEXT REFERENCES film_request(id),
    position INTEGER,
    serial INTEGER NOT NULL,
    reference TEXT NOT NULL,
    leaf INTEGER NOT NULL,
    span INTEGER NOT NULL,
    label TEXT,
    PRIMARY KEY(request,position)
);

CREATE TABLE IF NOT EXISTS film_use(
    request TEXT REFERENCES film_request(id),
    line INTEGER,
    position INTEGER,
    event TEXT NOT NULL,
    occurred TEXT NOT NULL,
    operator TEXT NOT NULL,
    store_id TEXT NOT NULL,
    job TEXT,
    copies INTEGER,
    memo TEXT,
    PRIMARY KEY(request,line)
);

CREATE TABLE IF NOT EXISTS film_event(
    id INTEGER PRIMARY KEY,
    volume TEXT REFERENCES film_volume(id),
    event TEXT NOT NULL,
    occurred TEXT NOT NULL,
    branch TEXT NOT NULL,
    actor TEXT NOT NULL,
    before_state TEXT,
    after_state TEXT,
    reference TEXT,
    notes TEXT
);
CREATE INDEX IF NOT EXISTS idx_roll_log ON film_event(volume,id);

CREATE TABLE IF NOT EXISTS film_relation(
    volume TEXT NOT NULL,
    serial INTEGER NOT NULL,
    kind TEXT NOT NULL,
    reference TEXT NOT NULL,
    position INTEGER NOT NULL DEFAULT 0,
    label TEXT,
    PRIMARY KEY(volume,serial,kind,reference,position),
    FOREIGN KEY (volume,serial) REFERENCES film_source(volume,serial)
);
CREATE INDEX IF NOT EXISTS idx_roll_relation ON film_relation(kind,reference);

CREATE TABLE IF NOT EXISTS film_catalogue(
    volume TEXT PRIMARY KEY REFERENCES film_volume(id),
    issue_no TEXT NOT NULL,
    edition INTEGER NOT NULL,
    transmitted TEXT,
    confirmed TEXT,
    clerk TEXT NOT NULL,
    summary TEXT NOT NULL,
    notes TEXT
);
CREATE TABLE IF NOT EXISTS film_housing(
    id TEXT PRIMARY KEY,
    volume TEXT REFERENCES film_volume(id),
    happened TEXT NOT NULL,
    action TEXT NOT NULL,
    before_box TEXT,
    before_slot INTEGER,
    after_box TEXT,
    after_slot INTEGER,
    custodian TEXT NOT NULL,
    notes TEXT
);
CREATE INDEX IF NOT EXISTS idx_film_box ON film_housing(volume,happened);
CREATE INDEX IF NOT EXISTS idx_film_dest ON film_housing(after_box,happened);

CREATE TABLE IF NOT EXISTS film_leave(
    id TEXT PRIMARY KEY,
    volume TEXT REFERENCES film_volume(id),
    authorized_by TEXT NOT NULL,
    borrower TEXT NOT NULL,
    receiving TEXT,
    purpose TEXT NOT NULL,
    left_at TEXT NOT NULL,
    due TEXT NOT NULL,
    returned TEXT,
    checked_in TEXT,
    condition TEXT,
    comments TEXT
);
CREATE INDEX IF NOT EXISTS idx_film_leave ON film_leave(volume,returned);

CREATE TABLE IF NOT EXISTS film_hold(
    id TEXT PRIMARY KEY,
    volume TEXT REFERENCES film_volume(id),
    docket TEXT,
    raised TEXT NOT NULL,
    issued_by TEXT NOT NULL,
    reason TEXT NOT NULL,
    prior TEXT,
    extended_to TEXT,
    released TEXT,
    handler TEXT,
    resolution TEXT
);
CREATE INDEX IF NOT EXISTS idx_film_hold ON film_hold(volume,released);

CREATE TABLE IF NOT EXISTS film_check(
    id TEXT PRIMARY KEY,
    cabinet TEXT REFERENCES film_cabinet(id),
    carried_out TEXT NOT NULL,
    clerk TEXT NOT NULL,
    expected INTEGER NOT NULL,
    counted INTEGER NOT NULL,
    issued INTEGER NOT NULL,
    named INTEGER NOT NULL,
    missing INTEGER NOT NULL,
    misplaced INTEGER NOT NULL,
    extra INTEGER NOT NULL,
    notes TEXT
);

CREATE TABLE IF NOT EXISTS film_check_line(
    receipt TEXT REFERENCES film_check(id),
    number INTEGER,
    slot INTEGER NOT NULL,
    expected TEXT,
    placed TEXT,
    expected_label TEXT,
    placed_label TEXT,
    status TEXT NOT NULL,
    comment TEXT,
    PRIMARY KEY(receipt,number)
);

CREATE TABLE IF NOT EXISTS film_circulation(
    request TEXT PRIMARY KEY REFERENCES film_request(id),
    edition TEXT,
    media TEXT NOT NULL,
    sent_at TEXT,
    acknowledged TEXT,
    pending_since TEXT,
    note TEXT,
    response TEXT
);
CREATE INDEX IF NOT EXISTS idx_film_mail ON film_circulation(pending_since,request);
