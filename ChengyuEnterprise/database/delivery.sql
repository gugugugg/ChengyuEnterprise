CREATE TABLE IF NOT EXISTS delivery_hub (
    store_id TEXT PRIMARY KEY,
    title TEXT,
    address TEXT,
    east INTEGER,
    north INTEGER,
    dispatch_time TEXT,
    cut_time TEXT,
    timezone TEXT,
    mean_kph REAL,
    min_minutes INTEGER,
    stop_minutes INTEGER,
    radius_km INTEGER
);
CREATE TABLE IF NOT EXISTS delivery_area (
    id TEXT PRIMARY KEY,
    store_id TEXT NOT NULL,
    title TEXT,
    point TEXT,
    aliases TEXT,
    postcode TEXT,
    east INTEGER,
    north INTEGER,
    hub_km REAL,
    open_at TEXT,
    close_at TEXT,
    dwell INTEGER,
    district TEXT,
    restricted TEXT,
    extra INTEGER,
    enabled INTEGER DEFAULT 1,
    created_at TEXT
);
CREATE INDEX IF NOT EXISTS area_desk ON delivery_area(store_id,enabled,postcode);
CREATE TABLE IF NOT EXISTS delivery_carrier (
    id TEXT PRIMARY KEY,
    region TEXT,
    name TEXT,
    self_run INTEGER,
    phone TEXT,
    settlement TEXT,
    supplier TEXT,
    cutoff_day INTEGER,
    temperature TEXT,
    total_limit INTEGER,
    enabled INTEGER DEFAULT 1
);
CREATE TABLE IF NOT EXISTS delivery_permit (
    id TEXT PRIMARY KEY,
    carrier_id TEXT REFERENCES delivery_carrier(id),
    store_id TEXT,
    starts TEXT,
    ends TEXT,
    currency TEXT,
    trip_fee INTEGER,
    stop_fee INTEGER,
    distance_fee INTEGER,
    tonne_fee INTEGER,
    temperature_fee INTEGER,
    minimum INTEGER,
    return_bp INTEGER,
    redelivery_bp INTEGER,
    late_credit INTEGER,
    created_at TEXT,
    actor TEXT
);
CREATE INDEX IF NOT EXISTS delivery_contract ON delivery_permit(store_id,carrier_id,starts);
CREATE TABLE IF NOT EXISTS driver (
    id TEXT PRIMARY KEY,
    carrier_id TEXT REFERENCES delivery_carrier(id),
    station TEXT,
    name TEXT,
    mobile TEXT,
    start_at TEXT,
    end_at TEXT,
    maximum_stops INTEGER,
    vehicle TEXT,
    status TEXT DEFAULT 'available',
    commissioned TEXT,
    revision INTEGER DEFAULT 1
);
CREATE TABLE IF NOT EXISTS delivery_van (
    id TEXT PRIMARY KEY,
    carrier_id TEXT REFERENCES delivery_carrier(id),
    station TEXT,
    plate TEXT,
    kind TEXT,
    capacity_grams INTEGER,
    cold_grams INTEGER,
    frozen_grams INTEGER,
    boxes INTEGER,
    rpm INTEGER,
    distance_km INTEGER,
    state TEXT DEFAULT 'ready',
    mileage INTEGER,
    service_km INTEGER,
    revised TEXT,
    UNIQUE(plate)
);
CREATE TABLE IF NOT EXISTS van_log (
    id TEXT PRIMARY KEY,
    van TEXT REFERENCES delivery_van(id),
    store_id TEXT,
    driver TEXT,
    kind TEXT,
    odometer INTEGER,
    temperature REAL,
    remarks TEXT,
    created_at TEXT
);
CREATE TABLE IF NOT EXISTS run_roster (
    id TEXT PRIMARY KEY,
    driver TEXT REFERENCES driver(id),
    van TEXT REFERENCES delivery_van(id),
    store_id TEXT,
    day TEXT,
    starts TEXT,
    ends TEXT,
    weekday INTEGER,
    note TEXT,
    status TEXT,
    dispatcher TEXT
);
CREATE INDEX IF NOT EXISTS roster_day ON run_roster(store_id,day,status);
CREATE TABLE IF NOT EXISTS delivery_drop (
    note_id TEXT PRIMARY KEY REFERENCES delivery_note(id),
    store_id TEXT,
    customer TEXT,
    location TEXT,
    postcode TEXT,
    area TEXT,
    east INTEGER,
    north INTEGER,
    opens TEXT,
    shuts TEXT,
    service_minutes INTEGER,
    ambient INTEGER,
    cold INTEGER,
    frozen INTEGER,
    crates INTEGER,
    insured INTEGER,
    priority INTEGER,
    contactless INTEGER,
    cash_due INTEGER,
    remark TEXT,
    version INTEGER DEFAULT 1,
    zone TEXT,
    promised TEXT,
    planned_at TEXT
);
CREATE INDEX IF NOT EXISTS drop_plan ON delivery_drop(store_id,promised,area);

CREATE TABLE IF NOT EXISTS delivery_round (
    id TEXT PRIMARY KEY,
    store_id TEXT,
    carrier_id TEXT,
    van TEXT,
    driver TEXT,
    roster TEXT,
    day TEXT,
    name TEXT,
    manifest TEXT,
    objective TEXT,
    pauses TEXT,
    start_at TEXT,
    planned_end TEXT,
    schedule_minutes INTEGER,
    planned_meters INTEGER,
    actual_meters INTEGER,
    started TEXT,
    finished TEXT,
    load_grams INTEGER,
    cold_grams INTEGER,
    frozen_grams INTEGER,
    crates INTEGER,
    drops INTEGER,
    late_minutes INTEGER,
    state TEXT,
    created_at TEXT,
    modified_at TEXT,
    dispatcher TEXT,
    cost_estimate INTEGER DEFAULT 0,
    revision INTEGER DEFAULT 1,
    predecessor TEXT,
    remark TEXT
);
CREATE INDEX IF NOT EXISTS rounds_calendar ON delivery_round(store_id,day,state);

CREATE TABLE IF NOT EXISTS round_stop (
    id TEXT PRIMARY KEY,
    round_id TEXT NOT NULL REFERENCES delivery_round(id),
    position INTEGER,
    note TEXT,
    address TEXT,
    customer TEXT,
    phone TEXT,
    east INTEGER,
    north INTEGER,
    leg_meters INTEGER,
    drive_minutes INTEGER,
    pause_minutes INTEGER,
    planned_in TEXT,
    planned_out TEXT,
    visited_at TEXT,
    late_minutes INTEGER,
    status TEXT,
    completed_at TEXT,
    received_by TEXT,
    actual_meters INTEGER,
    problem TEXT,
    rescheduled TEXT,
    load_order INTEGER,
    sequence_label TEXT
);
CREATE INDEX IF NOT EXISTS trip_progress ON round_stop(round_id,position);
CREATE INDEX IF NOT EXISTS trip_shipments ON round_stop(note,status);
CREATE TABLE IF NOT EXISTS route_box (
    id TEXT,
    note TEXT,
    stop_id TEXT,
    round_id TEXT,
    parcel_no INTEGER,
    sku_count INTEGER,
    grams INTEGER,
    class TEXT,
    seal TEXT,
    loaded TEXT,
    unloaded TEXT,
    load_state TEXT,
    exception TEXT,
    PRIMARY KEY(round_id,id)
);
CREATE TABLE IF NOT EXISTS driver_action (
    seq INTEGER PRIMARY KEY,
    round_id TEXT,
    store_id TEXT,
    stop_id TEXT,
    note TEXT,
    box TEXT,
    action TEXT,
    explanation TEXT,
    terminal TEXT,
    driver TEXT,
    actor TEXT,
    happened TEXT,
    received TEXT,
    external_id TEXT,
    outcome TEXT,
    metadata TEXT
);
CREATE INDEX IF NOT EXISTS trip_trace ON driver_action(round_id,seq);
CREATE INDEX IF NOT EXISTS drop_trace ON driver_action(note,seq);
CREATE TABLE IF NOT EXISTS drop_signature (
    id TEXT PRIMARY KEY,
    round_id TEXT,
    stop_id TEXT,
    note TEXT,
    customer TEXT,
    recipient TEXT,
    relation TEXT,
    crates INTEGER,
    condition TEXT,
    place TEXT,
    received INTEGER,
    cash INTEGER,
    remarks TEXT,
    occurred TEXT,
    driver TEXT
);
CREATE TABLE IF NOT EXISTS temperature_point (
    id TEXT PRIMARY KEY,
    round_id TEXT,
    van TEXT,
    sensor TEXT,
    compartment TEXT,
    degrees TEXT,
    captured_at TEXT,
    uploaded TEXT,
    source TEXT,
    trip_minutes INTEGER,
    verdict TEXT,
    comment TEXT
);
CREATE INDEX IF NOT EXISTS van_degrees ON temperature_point(round_id,compartment,captured_at);
CREATE TABLE IF NOT EXISTS freight_case (
    id TEXT PRIMARY KEY,
    store_id TEXT,
    round_id TEXT,
    stop_id TEXT,
    order_id TEXT,
    note TEXT,
    driver TEXT,
    reason TEXT,
    description TEXT,
    reported TEXT,
    opened_by TEXT,
    action TEXT,
    conclusion TEXT,
    status TEXT,
    owner TEXT,
    promised_on TEXT,
    closed_at TEXT,
    follow_up TEXT,
    responsibility TEXT,
    settlement INTEGER
);
CREATE INDEX IF NOT EXISTS case_board ON freight_case(store_id,status,reported);
CREATE TABLE IF NOT EXISTS freight_event (
    seq INTEGER PRIMARY KEY,
    report_id TEXT,
    stage TEXT,
    business_date TEXT,
    recorded TEXT,
    actor TEXT,
    memo TEXT,
    amount INTEGER
);
CREATE TABLE IF NOT EXISTS dispatch_charge (
    id TEXT PRIMARY KEY,
    round_id TEXT,
    store_id TEXT,
    carrier_id TEXT,
    permit TEXT,
    item TEXT,
    basis TEXT,
    units INTEGER,
    amount INTEGER,
    currency TEXT,
    invoiced TEXT,
    due_on TEXT,
    batch TEXT,
    state TEXT,
    raised_by TEXT,
    reference TEXT
);
CREATE INDEX IF NOT EXISTS freight_account ON dispatch_charge(carrier_id,store_id,due_on,state);
CREATE TABLE IF NOT EXISTS dispatch_statement (
    id TEXT PRIMARY KEY,
    store_id TEXT,
    carrier_id TEXT,
    period_from TEXT,
    period_to TEXT,
    currency TEXT,
    gross INTEGER,
    reduction INTEGER,
    net INTEGER,
    approved INTEGER,
    batch_size INTEGER,
    created_at TEXT,
    posted_at TEXT,
    confirmed_at TEXT,
    created_by TEXT,
    confirmed_by TEXT,
    status TEXT,
    voucher TEXT,
    note TEXT
);
