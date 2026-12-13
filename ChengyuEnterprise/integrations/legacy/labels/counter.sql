PRAGMA foreign_keys=ON;

CREATE TABLE IF NOT EXISTS dispatch (
    reference TEXT PRIMARY KEY,
    opened TEXT NOT NULL,
    operator TEXT NOT NULL,
    labels INTEGER NOT NULL,
    produced INTEGER NOT NULL,
    wasted INTEGER NOT NULL,
    programs INTEGER NOT NULL,
    comments TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sign (
    serial TEXT PRIMARY KEY,
    reference TEXT NOT NULL REFERENCES dispatch(reference),
    position INTEGER NOT NULL,
    issued TEXT NOT NULL,
    ref TEXT NOT NULL,
    sku TEXT NOT NULL,
    displayed TEXT NOT NULL,
    price INTEGER NOT NULL,
    currency TEXT NOT NULL,
    barcode TEXT NOT NULL,
    batch TEXT NOT NULL,
    store TEXT NOT NULL,
    zone TEXT NOT NULL,
    shelf TEXT NOT NULL,
    style TEXT NOT NULL,
    expires TEXT NOT NULL,
    prior TEXT NOT NULL,
    worker TEXT NOT NULL,
    source TEXT NOT NULL,
    details TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS by_dispatch ON sign(reference, position);
CREATE INDEX IF NOT EXISTS by_shelf ON sign(store, zone, shelf);
CREATE INDEX IF NOT EXISTS by_product ON sign(sku, barcode, batch);

CREATE TABLE IF NOT EXISTS device_file (
    reference TEXT NOT NULL REFERENCES dispatch(reference),
    station TEXT NOT NULL,
    records INTEGER NOT NULL,
    encoding TEXT NOT NULL,
    content BLOB NOT NULL,
    PRIMARY KEY (reference, station)
);

CREATE TABLE IF NOT EXISTS issue_line (
    id INTEGER PRIMARY KEY,
    serial TEXT NOT NULL REFERENCES sign(serial),
    station TEXT NOT NULL,
    job TEXT NOT NULL,
    reel TEXT NOT NULL,
    slot INTEGER NOT NULL,
    kind TEXT NOT NULL,
    barcode TEXT NOT NULL,
    worker TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS by_sign ON issue_line(serial);

CREATE TABLE IF NOT EXISTS scanner (
    id INTEGER PRIMARY KEY,
    manifest TEXT NOT NULL,
    terminal TEXT NOT NULL,
    serial TEXT NOT NULL,
    stamped TEXT NOT NULL,
    action TEXT NOT NULL,
    operator TEXT NOT NULL,
    store TEXT NOT NULL,
    shelf TEXT NOT NULL,
    barcode TEXT NOT NULL,
    sku TEXT NOT NULL,
    price INTEGER,
    currency TEXT NOT NULL,
    replaced TEXT NOT NULL,
    checked_by TEXT NOT NULL,
    notes TEXT NOT NULL,
    row_number INTEGER NOT NULL,
    UNIQUE(manifest, terminal, row_number)
);

CREATE INDEX IF NOT EXISTS by_scan ON scanner(serial, stamped);

CREATE VIEW IF NOT EXISTS issue_counts AS
    SELECT s.serial, s.reference, s.sku, s.position, s.store, s.zone, s.shelf, s.batch,
           s.displayed AS name, s.price, s.currency, s.barcode, s.style AS template,
           s.worker AS assigned, s.expires AS through,
           coalesce(sum(i.kind = 'printed'), 0) AS printed,
           coalesce(sum(i.kind = 'waste'), 0) AS waste
      FROM sign s LEFT JOIN issue_line i ON i.serial = s.serial
     GROUP BY s.serial;

CREATE VIEW IF NOT EXISTS terminal_batch AS
    SELECT manifest, terminal, min(stamped) AS first, max(stamped) AS last,
           count(1) AS received, count(DISTINCT serial) AS tags,
           count(DISTINCT operator) AS operators
      FROM scanner
     GROUP BY manifest, terminal;

CREATE VIEW IF NOT EXISTS incoming AS
    SELECT q.manifest, q.terminal, q.serial, q.stamped AS at, q.action, q.operator,
           q.store, q.shelf, q.barcode, q.sku, q.price, q.currency,
           q.replaced AS previous, q.checked_by AS witness, q.notes AS note,
           q.row_number AS line, s.reference, s.displayed AS name, q.id
      FROM scanner q LEFT JOIN sign s ON s.serial = q.serial;
