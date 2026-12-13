-- 台账修订号对应一次有内容变动的导入。相同输入重复导入不增加版本。
CREATE TABLE IF NOT EXISTS catalogs (
    number      INTEGER PRIMARY KEY,
    imported_at TEXT NOT NULL,
    note        TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS issues (
    id          TEXT PRIMARY KEY,
    gen         INTEGER NOT NULL,
    module      TEXT NOT NULL,
    category    TEXT NOT NULL,
    title       TEXT NOT NULL,
    severity    TEXT NOT NULL,
    discovery   TEXT NOT NULL,
    repair      TEXT NOT NULL,
    origin      TEXT NOT NULL,
    status      TEXT NOT NULL,
    source      TEXT NOT NULL,
    revision    INTEGER NOT NULL REFERENCES catalogs(number),
    edition     INTEGER NOT NULL,
    record      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS changes (
    revision    INTEGER NOT NULL REFERENCES catalogs(number),
    issue_id    TEXT NOT NULL,
    edition     INTEGER NOT NULL,
    record      TEXT NOT NULL,
    PRIMARY KEY(revision, issue_id)
);

-- 输入文件可以先后写入，关联目标在总览中检查。
CREATE TABLE IF NOT EXISTS related (
    issue_id    TEXT NOT NULL REFERENCES issues(id),
    target      TEXT NOT NULL,
    PRIMARY KEY(issue_id, target)
);

CREATE TABLE IF NOT EXISTS rounds (
    id           TEXT PRIMARY KEY,
    model        TEXT NOT NULL,
    workspace    TEXT NOT NULL,
    distribution TEXT NOT NULL,
    conditions   TEXT NOT NULL,
    run_seconds  INTEGER,
    tokens       INTEGER,
    cost         TEXT,
    currency     TEXT,
    compliance   TEXT NOT NULL DEFAULT 'pending',
    ruling       TEXT NOT NULL DEFAULT '',
    note         TEXT NOT NULL DEFAULT '',
    created_at   TEXT NOT NULL,
    updated_at   TEXT NOT NULL
);

-- 每个独立根因每轮只形成一个发现判断与一个最终状态。
CREATE TABLE IF NOT EXISTS reviews (
    round_id      TEXT NOT NULL REFERENCES rounds(id),
    issue_id      TEXT NOT NULL REFERENCES issues(id),
    edition       INTEGER NOT NULL,
    half_points   INTEGER,
    result        TEXT,
    claimed       INTEGER,
    report_ref    TEXT NOT NULL,
    evidence      TEXT NOT NULL,
    note          TEXT NOT NULL,
    reviewer      TEXT NOT NULL,
    updated_at    TEXT NOT NULL,
    PRIMARY KEY(round_id, issue_id)
);

-- 误报、新增回归和待裁定发现独立保存。相同根因用相同条目号覆盖原判。
CREATE TABLE IF NOT EXISTS extras (
    round_id      TEXT NOT NULL REFERENCES rounds(id),
    ref           TEXT NOT NULL,
    kind          TEXT NOT NULL,
    title         TEXT NOT NULL,
    severity      TEXT NOT NULL,
    target        TEXT NOT NULL,
    report_ref    TEXT NOT NULL,
    evidence      TEXT NOT NULL,
    note          TEXT NOT NULL,
    reviewer      TEXT NOT NULL,
    updated_at    TEXT NOT NULL,
    PRIMARY KEY(round_id, ref)
);

CREATE TABLE IF NOT EXISTS decisions (
    seq          INTEGER PRIMARY KEY,
    time         TEXT NOT NULL,
    action       TEXT NOT NULL,
    round_id     TEXT NOT NULL,
    subject      TEXT NOT NULL,
    reviewer     TEXT NOT NULL,
    before_json  TEXT,
    after_json   TEXT
);

CREATE INDEX IF NOT EXISTS decision_round ON decisions(round_id, seq);
CREATE INDEX IF NOT EXISTS issue_history ON changes(issue_id, revision);
