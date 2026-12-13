CREATE TABLE IF NOT EXISTS district_watch (
    run_id TEXT PRIMARY KEY,
    warehouse_id TEXT,
    active INTEGER
);
CREATE TABLE IF NOT EXISTS district_signal (
    position INTEGER PRIMARY KEY,
    warehouse_id TEXT,
    kind TEXT,
    source_no TEXT,
    occurred TEXT
);
CREATE INDEX IF NOT EXISTS district_signals ON district_signal(warehouse_id,position);

CREATE TRIGGER IF NOT EXISTS district_movement AFTER INSERT ON movement
WHEN EXISTS (SELECT 1 FROM district_watch WHERE warehouse_id=NEW.warehouse_id AND active=1)
BEGIN
    INSERT INTO district_signal (warehouse_id,kind,source_no,occurred)
    VALUES (NEW.warehouse_id,'move',NEW.id,NEW.created_at);
END;

CREATE TRIGGER IF NOT EXISTS district_stock AFTER UPDATE OF on_hand_milli,reserved_milli,
    blocked_milli,cost,bin ON balance
WHEN EXISTS (SELECT 1 FROM district_watch WHERE warehouse_id=NEW.warehouse_id AND active=1)
BEGIN
    INSERT INTO district_signal (warehouse_id,kind,source_no,occurred)
    VALUES (NEW.warehouse_id,'stock',NEW.sku,NEW.modified_at);
END;

CREATE TRIGGER IF NOT EXISTS district_product AFTER INSERT ON balance
WHEN EXISTS (SELECT 1 FROM district_watch WHERE warehouse_id=NEW.warehouse_id AND active=1)
BEGIN
    INSERT INTO district_signal (warehouse_id,kind,source_no,occurred)
    VALUES (NEW.warehouse_id,'stock',NEW.sku,NEW.modified_at);
END;
