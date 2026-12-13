CREATE TABLE IF NOT EXISTS comparison_series (
    id TEXT PRIMARY KEY,
    store_id TEXT NOT NULL,
    run_id TEXT REFERENCES handoff(id),
    heading TEXT NOT NULL,
    first_day TEXT,
    last_day TEXT,
    previous TEXT,
    began TEXT,
    operator TEXT,
    state TEXT,
    reviewed_by TEXT,
    reviewed_at TEXT,
    decision TEXT,
    notes TEXT,
    profile TEXT,
    tolerance TEXT
);
CREATE INDEX IF NOT EXISTS comparison_in_run ON comparison_series(run_id,began);

CREATE TABLE IF NOT EXISTS comparison_sheet (
    id TEXT PRIMARY KEY,
    series TEXT REFERENCES comparison_series(id),
    sequence INTEGER,
    book TEXT,
    kind TEXT,
    heading TEXT,
    basis TEXT,
    premises TEXT,
    opposing TEXT,
    currency TEXT,
    operator TEXT,
    measured_at TEXT,
    controls TEXT,
    totals TEXT,
    n_source INTEGER,
    n_target INTEGER,
    n_compared INTEGER,
    n_agreed INTEGER,
    n_allowed INTEGER,
    n_missing INTEGER,
    n_added INTEGER,
    n_changed INTEGER,
    n_repeated INTEGER,
    UNIQUE(series,sequence)
);

CREATE TABLE IF NOT EXISTS comparison_item (
    sheet TEXT REFERENCES comparison_sheet(id),
    position INTEGER,
    local_key TEXT,
    reference TEXT,
    situation TEXT,
    branch_count INTEGER,
    center_count INTEGER,
    dimensions TEXT,
    source_record TEXT,
    target_record TEXT,
    source_trace TEXT,
    target_trace TEXT,
    summary TEXT,
    case_id TEXT,
    PRIMARY KEY(sheet,position)
);
CREATE INDEX IF NOT EXISTS comparison_reference ON comparison_item(sheet,reference);
CREATE INDEX IF NOT EXISTS comparison_group ON comparison_item(sheet,local_key);

CREATE TABLE IF NOT EXISTS comparison_difference (
    sheet TEXT,
    position INTEGER,
    key_name TEXT,
    title TEXT,
    format TEXT,
    source_value TEXT,
    center_value TEXT,
    amount REAL,
    allowance REAL,
    accepted INTEGER,
    PRIMARY KEY(sheet,position,key_name),
    FOREIGN KEY(sheet,position) REFERENCES comparison_item(sheet,position)
);

CREATE TABLE IF NOT EXISTS settlement_case (
    id TEXT PRIMARY KEY,
    series TEXT REFERENCES comparison_series(id),
    department TEXT,
    classification TEXT,
    title TEXT,
    state TEXT,
    responsible TEXT,
    created_at TEXT,
    due_date TEXT,
    active_from TEXT,
    closed_at TEXT,
    issuer TEXT,
    recommendation TEXT,
    remedy TEXT,
    reason TEXT,
    previous TEXT
);
CREATE INDEX IF NOT EXISTS pending_settlement ON settlement_case(series,state,responsible);

CREATE TABLE IF NOT EXISTS case_history (
    seq INTEGER PRIMARY KEY,
    case_id TEXT REFERENCES settlement_case(id),
    action TEXT,
    operator TEXT,
    changed_at TEXT,
    note TEXT,
    reference TEXT,
    original_state TEXT,
    current_state TEXT,
    decision TEXT
);
CREATE INDEX IF NOT EXISTS case_steps ON case_history(case_id,seq);

CREATE TABLE IF NOT EXISTS settlement_attachment (
    case_id TEXT REFERENCES settlement_case(id),
    position INTEGER,
    type TEXT,
    source TEXT,
    title TEXT,
    supplied_by TEXT,
    added_at TEXT,
    content TEXT,
    PRIMARY KEY(case_id,position)
);

CREATE TABLE IF NOT EXISTS settlement_policy (
    id TEXT PRIMARY KEY,
    store_id TEXT,
    title TEXT,
    state TEXT,
    created_by TEXT,
    created_at TEXT,
    decided_by TEXT,
    decided_at TEXT,
    start_date TEXT,
    end_date TEXT,
    note TEXT
);

CREATE TABLE IF NOT EXISTS settlement_threshold (
    policy TEXT REFERENCES settlement_policy(id),
    sequence INTEGER,
    kind TEXT,
    column_name TEXT,
    tolerance INTEGER,
    rate_bp INTEGER,
    reason TEXT,
    PRIMARY KEY(policy,sequence)
);
