PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS run_batch (
    batch       TEXT PRIMARY KEY,
    stamp       TEXT NOT NULL,
    workers     INTEGER NOT NULL,
    jobs        INTEGER NOT NULL,
    succeeded   INTEGER NOT NULL,
    failed      INTEGER NOT NULL,
    delayed     INTEGER NOT NULL,
    elapsed_us  INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS run_job (
    batch       TEXT NOT NULL REFERENCES run_batch(batch),
    ordinal     INTEGER NOT NULL,
    id          TEXT NOT NULL,
    store       TEXT NOT NULL,
    kind        TEXT NOT NULL,
    route       TEXT NOT NULL,
    context     TEXT NOT NULL,
    status      TEXT NOT NULL,
    code        INTEGER NOT NULL,
    worker      INTEGER NOT NULL,
    lease       TEXT NOT NULL,
    started     INTEGER NOT NULL,
    finished    INTEGER NOT NULL,
    elapsed_us  INTEGER NOT NULL,
    PRIMARY KEY (batch, ordinal),
    UNIQUE (batch, id)
);

CREATE TABLE IF NOT EXISTS work_notice (
    sequence    INTEGER PRIMARY KEY,
    batch       TEXT NOT NULL,
    ticket      TEXT NOT NULL,
    kind        TEXT NOT NULL,
    code        INTEGER NOT NULL,
    detail      TEXT NOT NULL,
    FOREIGN KEY(batch, ticket) REFERENCES run_job(batch, id)
);

CREATE TABLE IF NOT EXISTS document (
    ticket      TEXT NOT NULL,
    revision    INTEGER NOT NULL,
    store       TEXT NOT NULL,
    route       TEXT NOT NULL,
    kind        TEXT NOT NULL,
    phase       TEXT NOT NULL,
    stamp       TEXT NOT NULL,
    batch       TEXT,
    job         TEXT,
    operator    TEXT NOT NULL,
    amount      INTEGER NOT NULL,
    quantity    INTEGER NOT NULL,
    detail      TEXT NOT NULL,
    PRIMARY KEY(ticket, revision),
    FOREIGN KEY(batch, job) REFERENCES run_job(batch, id)
);

CREATE TABLE IF NOT EXISTS outgoing (
    serial      INTEGER PRIMARY KEY,
    ticket      TEXT NOT NULL,
    revision    INTEGER NOT NULL,
    channel     TEXT NOT NULL,
    stage       TEXT NOT NULL,
    created     TEXT NOT NULL,
    dispatched  TEXT,
    confirmed   TEXT,
    attempts    INTEGER NOT NULL DEFAULT 0,
    retry_at    TEXT,
    batch_key   TEXT NOT NULL,
    UNIQUE(ticket, revision),
    FOREIGN KEY(ticket, revision) REFERENCES document(ticket, revision)
);

CREATE TABLE IF NOT EXISTS dispatch_attempt (
    serial      INTEGER PRIMARY KEY,
    queue_id    INTEGER NOT NULL REFERENCES outgoing(serial),
    number      INTEGER NOT NULL,
    assigned    TEXT NOT NULL,
    returned    TEXT,
    status      INTEGER,
    receipt     TEXT,
    UNIQUE(queue_id, number)
);

CREATE INDEX IF NOT EXISTS station_outstanding
    ON outgoing (channel, stage, retry_at);

CREATE VIEW IF NOT EXISTS waiting_for_receipt AS
SELECT
    q.serial, q.ticket, q.revision, q.channel, q.stage,
    q.created, q.dispatched, q.attempts, q.retry_at,
    d.store, d.kind, d.phase, d.amount, d.quantity, d.route, d.operator
FROM outgoing AS q
JOIN document AS d ON q.ticket = d.ticket AND q.revision = d.revision
WHERE q.stage <> 'posted';

CREATE VIEW IF NOT EXISTS expected_settlement AS
SELECT
    d.store, d.ticket, MAX(d.revision) AS revision,
    SUM(d.amount) AS amount, SUM(d.quantity) AS quantity,
    COUNT(*) AS changes, SUM(q.stage = 'posted') AS posted
FROM document AS d
JOIN outgoing AS q ON q.ticket = d.ticket AND q.revision = d.revision
GROUP BY d.store, d.ticket;
