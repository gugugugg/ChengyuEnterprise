PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS listener (
    store       TEXT NOT NULL,
    route       TEXT NOT NULL,
    destination TEXT NOT NULL,
    registered  TEXT NOT NULL,
    active      INTEGER NOT NULL,
    PRIMARY KEY(store, route)
);

CREATE TABLE IF NOT EXISTS receipt (
    number      INTEGER PRIMARY KEY,
    terminal    TEXT NOT NULL,
    envelope    TEXT NOT NULL,
    ticket      TEXT NOT NULL,
    revision    INTEGER NOT NULL,
    created     TEXT NOT NULL,
    accepted    TEXT NOT NULL,
    store       TEXT NOT NULL,
    route       TEXT NOT NULL,
    destination TEXT NOT NULL,
    kind        TEXT NOT NULL,
    phase       TEXT NOT NULL,
    amount      INTEGER NOT NULL,
    quantity    INTEGER NOT NULL,
    operator    TEXT NOT NULL,
    UNIQUE(terminal, envelope)
);

CREATE TABLE IF NOT EXISTS notice (
    number      INTEGER PRIMARY KEY REFERENCES receipt(number),
    destination TEXT NOT NULL,
    body        TEXT NOT NULL,
    dispatched  TEXT,
    ack         TEXT
);

CREATE TABLE IF NOT EXISTS current_state (
    store       TEXT NOT NULL,
    ticket      TEXT NOT NULL,
    revision    INTEGER NOT NULL,
    receipt     INTEGER NOT NULL REFERENCES receipt(number),
    phase       TEXT NOT NULL,
    effective   TEXT NOT NULL,
    PRIMARY KEY(store, ticket)
);

CREATE TABLE IF NOT EXISTS correction (
    number      INTEGER PRIMARY KEY,
    original    INTEGER NOT NULL UNIQUE REFERENCES receipt(number),
    agent       TEXT NOT NULL,
    created     TEXT NOT NULL,
    approved    TEXT,
    posted      TEXT,
    reason      TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS receipt_by_document
    ON receipt (store, ticket, revision);
CREATE INDEX IF NOT EXISTS pending_notice
    ON notice (destination, ack, dispatched);

CREATE VIEW IF NOT EXISTS accepted_rows AS
SELECT r.*, c.posted AS reversed
FROM receipt AS r
LEFT JOIN correction AS c ON c.original = r.number
WHERE c.posted IS NULL;

CREATE VIEW IF NOT EXISTS channel_settlement AS
SELECT
    store, destination, kind, COUNT(*) AS receipts,
    SUM(amount) AS amount, SUM(quantity) AS quantity
FROM accepted_rows
GROUP BY store, destination, kind;

CREATE VIEW IF NOT EXISTS ledger AS
SELECT
    store, ticket, MAX(revision) AS revision,
    SUM(amount) AS amount, SUM(quantity) AS quantity, COUNT(*) AS changes
FROM accepted_rows
GROUP BY store, ticket;
