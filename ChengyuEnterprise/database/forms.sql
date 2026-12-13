CREATE TABLE IF NOT EXISTS form_definition (
    ref          TEXT NOT NULL,
    revision     INTEGER NOT NULL,
    store_id     TEXT NOT NULL,
    title        TEXT NOT NULL,
    department   TEXT NOT NULL,
    editor       TEXT NOT NULL,
    created_at   TEXT NOT NULL,
    layout       TEXT NOT NULL,
    note         TEXT,
    state        TEXT NOT NULL,
    authorized   TEXT,
    approved_at  TEXT,
    response     TEXT,
    PRIMARY KEY(ref,revision)
);
CREATE INDEX IF NOT EXISTS ix_form_list ON form_definition(store_id,department,state);

CREATE TABLE IF NOT EXISTS form_issue (
    id           TEXT PRIMARY KEY,
    store_id     TEXT NOT NULL,
    title        TEXT NOT NULL,
    template     TEXT,
    definition   TEXT,
    revision     INTEGER,
    period_from  TEXT NOT NULL,
    period_to    TEXT NOT NULL,
    parameters   TEXT NOT NULL,
    prepared     TEXT NOT NULL,
    compiled     TEXT NOT NULL,
    based_on     TEXT,
    pages        INTEGER,
    row_count    INTEGER,
    foreword     TEXT,
    state        TEXT NOT NULL,
    reviewed     TEXT,
    decided      TEXT,
    decision     TEXT,
    data         BLOB NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_form_issue ON form_issue(store_id,period_from,title);

CREATE TABLE IF NOT EXISTS form_question (
    id           TEXT PRIMARY KEY,
    issue        TEXT NOT NULL,
    sheet        TEXT,
    position     INTEGER,
    field        TEXT,
    caption      TEXT,
    prior        TEXT,
    subject      TEXT NOT NULL,
    raised_by    TEXT NOT NULL,
    raised_at    TEXT NOT NULL,
    answered_by  TEXT,
    answer       TEXT,
    answered_at  TEXT,
    state        TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_form_query ON form_question(issue,state,raised_at);

CREATE TABLE IF NOT EXISTS form_answer (
    seq          INTEGER PRIMARY KEY,
    question     TEXT NOT NULL,
    author       TEXT NOT NULL,
    happened     TEXT NOT NULL,
    response     TEXT NOT NULL,
    state        TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS form_delivery (
    id           TEXT PRIMARY KEY,
    store_id     TEXT NOT NULL,
    document     TEXT NOT NULL,
    task         TEXT NOT NULL,
    schedule     TEXT,
    issue        TEXT,
    recipient    TEXT NOT NULL,
    desk         TEXT,
    sender       TEXT NOT NULL,
    dispatched   TEXT NOT NULL,
    subject      TEXT NOT NULL,
    period       TEXT NOT NULL,
    due_at       TEXT,
    state        TEXT NOT NULL,
    first_read   TEXT,
    handled_by   TEXT,
    closed       TEXT,
    answer       TEXT,
    reminder     TEXT,
    reminded     INTEGER NOT NULL DEFAULT 0,
    forwarded    TEXT
);
CREATE INDEX IF NOT EXISTS ix_form_delivery ON form_delivery(store_id,recipient,state);
CREATE INDEX IF NOT EXISTS ix_form_envelope ON form_delivery(document,issue);

CREATE TABLE IF NOT EXISTS form_address (
    id           TEXT PRIMARY KEY,
    store_id     TEXT NOT NULL,
    name         TEXT NOT NULL,
    keeper       TEXT NOT NULL,
    changed      TEXT NOT NULL,
    recipients   TEXT NOT NULL,
    description  TEXT,
    active       INTEGER NOT NULL DEFAULT 1,
    UNIQUE (store_id,name)
);

CREATE TABLE IF NOT EXISTS form_circulation (
    id          TEXT PRIMARY KEY,
    store_id    TEXT NOT NULL,
    folder      TEXT,
    book        TEXT,
    definition  TEXT,
    revision    INTEGER,
    template    TEXT,
    creator     TEXT NOT NULL,
    prepared    TEXT NOT NULL,
    title       TEXT NOT NULL,
    parameters  TEXT NOT NULL,
    recipients  TEXT NOT NULL,
    format      TEXT NOT NULL
);
