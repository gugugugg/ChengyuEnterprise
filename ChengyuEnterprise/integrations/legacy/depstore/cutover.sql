PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS delivery (
    id INTEGER PRIMARY KEY,
    station TEXT NOT NULL,
    reference TEXT NOT NULL,
    delivered TEXT NOT NULL,
    file_count INTEGER NOT NULL,
    record_count INTEGER NOT NULL,
    bytes INTEGER NOT NULL,
    operator TEXT NOT NULL,
    source TEXT NOT NULL,
    UNIQUE(station, reference)
);

CREATE TABLE IF NOT EXISTS issue (
    id INTEGER PRIMARY KEY,
    delivery_id INTEGER NOT NULL REFERENCES delivery,
    seq INTEGER NOT NULL,
    doc TEXT NOT NULL,
    root TEXT NOT NULL,
    replaces TEXT NOT NULL,
    version TEXT NOT NULL,
    action TEXT NOT NULL,
    original_store TEXT NOT NULL,
    business_day TEXT NOT NULL,
    received TEXT NOT NULL,
    mode TEXT NOT NULL,
    state TEXT NOT NULL,
    reason TEXT NOT NULL,
    net INTEGER NOT NULL,
    tickets INTEGER NOT NULL,
    payable INTEGER NOT NULL,
    record_count INTEGER NOT NULL,
    details TEXT NOT NULL,
    previous INTEGER REFERENCES issue(id),
    UNIQUE(delivery_id, seq)
);

CREATE INDEX IF NOT EXISTS issue_incoming ON issue(doc, received);
CREATE INDEX IF NOT EXISTS issue_current ON issue(root, version);
CREATE INDEX IF NOT EXISTS issue_action ON issue(state, received);

CREATE TABLE IF NOT EXISTS movement (
    issue_id INTEGER NOT NULL REFERENCES issue(id),
    line INTEGER NOT NULL,
    part INTEGER NOT NULL,
    link TEXT NOT NULL,
    original_counter TEXT NOT NULL,
    store TEXT NOT NULL,
    business_day TEXT NOT NULL,
    counter TEXT NOT NULL,
    seller TEXT NOT NULL,
    trade_group TEXT NOT NULL,
    contract TEXT NOT NULL,
    office TEXT NOT NULL,
    commission_bp INTEGER NOT NULL,
    hold_bp INTEGER NOT NULL,
    sales INTEGER NOT NULL,
    refunds INTEGER NOT NULL,
    cost INTEGER NOT NULL,
    tickets INTEGER NOT NULL,
    net INTEGER NOT NULL,
    fee INTEGER NOT NULL,
    retention INTEGER NOT NULL,
    payable INTEGER NOT NULL,
    margin INTEGER NOT NULL,
    PRIMARY KEY(issue_id, line, part)
);

CREATE INDEX IF NOT EXISTS at_store ON movement(store, business_day, counter);

CREATE TABLE IF NOT EXISTS logbook (
    event INTEGER PRIMARY KEY,
    issue_id INTEGER NOT NULL REFERENCES issue(id),
    entry_day TEXT NOT NULL,
    operator TEXT NOT NULL,
    activity TEXT NOT NULL,
    old_state TEXT NOT NULL,
    new_state TEXT NOT NULL,
    note TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS evidence (
    issue_id INTEGER NOT NULL REFERENCES issue(id),
    line INTEGER NOT NULL,
    counter TEXT NOT NULL,
    note TEXT NOT NULL,
    net INTEGER NOT NULL,
    cleared TEXT NOT NULL DEFAULT ''
);

CREATE VIEW IF NOT EXISTS posted_movements AS
    SELECT d.station AS machine, d.reference AS parcel, i.doc AS source_ref,
           i.original_store AS from_store, i.business_day AS original_day,
           i.version, i.root, m.issue_id, m.line AS source_row, m.part AS segment,
           m.link, m.original_counter AS previous, m.store, m.business_day,
           m.counter, m.seller, m.trade_group AS billing_group, m.contract,
           m.office, m.commission_bp, m.hold_bp, m.sales, m.refunds,
           m.cost, m.tickets, m.net, m.fee, m.retention, m.payable, m.margin
      FROM movement m
      JOIN issue i ON i.id = m.issue_id
      JOIN delivery d ON d.id = i.delivery_id
     WHERE i.state = 'posted';

CREATE VIEW IF NOT EXISTS daily_totals AS
    SELECT store, business_day, count(DISTINCT source_ref) AS documents,
           count(DISTINCT counter) AS counters, sum(sales) AS sales,
           sum(refunds) AS refunds, sum(cost) AS cost, sum(net) AS net,
           sum(tickets) AS tickets, sum(fee) AS fee, sum(retention) AS retention,
           sum(payable) AS payable, sum(margin) AS margin
      FROM posted_movements
     GROUP BY store, business_day;

CREATE VIEW IF NOT EXISTS counter_bridge AS
    SELECT from_store, previous, store, counter, link,
           count(DISTINCT source_ref) AS documents,
           min(original_day) AS since, max(original_day) AS through,
           sum(tickets) AS tickets, sum(net) AS net, sum(cost) AS cost,
           sum(fee) AS fee, sum(retention) AS retention, sum(payable) AS payable
      FROM posted_movements
     GROUP BY from_store, previous, store, counter, link;

CREATE VIEW IF NOT EXISTS delivery_status AS
    SELECT d.station AS machine, d.reference AS parcel, d.delivered AS received,
           d.file_count AS documents, d.record_count AS records,
           sum(i.state = 'posted') AS posted,
           sum(i.state = 'voided') AS voided,
           sum(i.state = 'archived') AS superseded,
           sum(i.state = 'pending') AS pending,
           sum(i.state = 'converted') AS converted,
           sum(i.state = 'review') AS review,
           sum(i.state = 'cancelled') AS cancelled,
           sum(i.state = 'duplicate') AS repeated,
           sum(CASE WHEN i.state = 'posted' THEN i.net ELSE 0 END) AS net
      FROM delivery d LEFT JOIN issue i ON d.id = i.delivery_id
     GROUP BY d.id;
