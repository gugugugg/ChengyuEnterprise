CREATE TABLE IF NOT EXISTS branch_calendar (
    store TEXT PRIMARY KEY,
    opens TEXT NOT NULL,
    closes TEXT NOT NULL,
    first TEXT,
    last TEXT,
    weekdays TEXT NOT NULL,
    area INTEGER NOT NULL,
    manager TEXT,
    weights TEXT NOT NULL,
    profile TEXT NOT NULL,
    unit INTEGER NOT NULL,
    updated TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS trading_notice (
    id TEXT PRIMARY KEY,
    store TEXT,
    region TEXT,
    day TEXT NOT NULL,
    through TEXT,
    action TEXT NOT NULL,
    opens TEXT,
    closes TEXT,
    weight INTEGER,
    uplift_bp INTEGER,
    reason TEXT NOT NULL,
    approved_by TEXT,
    approved_at TEXT,
    state TEXT
);
CREATE INDEX IF NOT EXISTS trading_notice_start ON trading_notice(day,store);
CREATE TABLE IF NOT EXISTS staff_terms (
    staff TEXT PRIMARY KEY REFERENCES roster(code),
    kind TEXT,
    till_name TEXT,
    max_week INTEGER,
    max_day INTEGER,
    target_week INTEGER,
    break_after INTEGER,
    premium_bp INTEGER,
    commission_bp INTEGER,
    available_from TEXT,
    available_until TEXT,
    days TEXT,
    last_day TEXT,
    progress TEXT,
    contact TEXT,
    supervisor TEXT,
    modified_at TEXT
);
CREATE TABLE IF NOT EXISTS staff_assignment (
    id TEXT PRIMARY KEY,
    staff TEXT REFERENCES roster(code),
    store_id TEXT NOT NULL,
    role TEXT,
    area TEXT,
    starts TEXT NOT NULL,
    ends TEXT,
    reference TEXT,
    state TEXT,
    notes TEXT
);
CREATE INDEX IF NOT EXISTS staff_post ON staff_assignment(staff,starts);
CREATE TABLE IF NOT EXISTS staff_grade (
    id TEXT PRIMARY KEY,
    staff TEXT REFERENCES roster(code),
    skill TEXT,
    level INTEGER,
    granted TEXT NOT NULL,
    expires TEXT,
    issuer TEXT,
    evidence TEXT,
    enabled INTEGER
);
CREATE INDEX IF NOT EXISTS staff_ability ON staff_grade(staff,skill);
CREATE TABLE IF NOT EXISTS staff_rate (
    id TEXT PRIMARY KEY,
    staff TEXT REFERENCES roster(code),
    since TEXT NOT NULL,
    hourly INTEGER NOT NULL,
    premium_bp INTEGER,
    commission_bp INTEGER,
    currency TEXT,
    reason TEXT,
    operator TEXT,
    submitted TEXT
);
CREATE INDEX IF NOT EXISTS staff_rate_start ON staff_rate(staff,since);
CREATE TABLE IF NOT EXISTS staff_absence (
    id TEXT PRIMARY KEY,
    staff TEXT REFERENCES roster(code),
    store_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    starts TEXT NOT NULL,
    ends TEXT NOT NULL,
    paid INTEGER,
    reason TEXT,
    approver TEXT,
    processed TEXT,
    created TEXT,
    state TEXT,
    response TEXT
);
CREATE INDEX IF NOT EXISTS staff_absence_time ON staff_absence(staff,starts,ends);
CREATE TABLE IF NOT EXISTS shift_pattern (
    store_id TEXT NOT NULL,
    code TEXT NOT NULL,
    name TEXT,
    role TEXT,
    area TEXT,
    starts TEXT NOT NULL,
    ends TEXT NOT NULL,
    rest TEXT,
    skills TEXT,
    capacity INTEGER,
    fixed INTEGER,
    premium_bp INTEGER,
    closes_till INTEGER,
    weekdays TEXT,
    priority INTEGER,
    enabled INTEGER,
    PRIMARY KEY(store_id,code)
);
CREATE TABLE IF NOT EXISTS staffing_plan (
    id TEXT PRIMARY KEY,
    store_id TEXT NOT NULL,
    name TEXT,
    begins TEXT NOT NULL,
    ends TEXT NOT NULL,
    revision INTEGER,
    method TEXT,
    clerk TEXT,
    created TEXT,
    submitted TEXT,
    approved TEXT,
    approver TEXT,
    note TEXT,
    target INTEGER,
    currency TEXT,
    stage TEXT,
    source TEXT
);
CREATE INDEX IF NOT EXISTS rota_store ON staffing_plan(store_id,begins,ends);
CREATE TABLE IF NOT EXISTS staffing_duty (
    id TEXT PRIMARY KEY,
    plan TEXT NOT NULL REFERENCES staffing_plan(id),
    store_id TEXT NOT NULL,
    day TEXT NOT NULL,
    pattern TEXT,
    title TEXT,
    staff TEXT REFERENCES roster(code),
    role TEXT,
    area TEXT,
    skills TEXT,
    starts TEXT,
    ends TEXT,
    breaks TEXT,
    minutes INTEGER,
    paid INTEGER,
    hourly INTEGER,
    premium_bp INTEGER,
    fixed INTEGER,
    allowance INTEGER,
    note TEXT,
    source TEXT,
    state TEXT,
    priority INTEGER,
    locked INTEGER NOT NULL,
    operator TEXT,
    stamp TEXT
);
CREATE INDEX IF NOT EXISTS duty_plan ON staffing_duty(plan,day);
CREATE INDEX IF NOT EXISTS duty_staff_time ON staffing_duty(staff,starts,ends);
CREATE INDEX IF NOT EXISTS duty_store ON staffing_duty(store_id,day);
CREATE TABLE IF NOT EXISTS duty_swap (
    id TEXT PRIMARY KEY,
    first_duty TEXT NOT NULL,
    second_duty TEXT,
    first_staff TEXT,
    second_staff TEXT,
    reason TEXT,
    created TEXT,
    state TEXT,
    confirmation TEXT,
    approved TEXT,
    operator TEXT,
    advice TEXT
);
CREATE TABLE IF NOT EXISTS staffing_log (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    plan TEXT NOT NULL,
    duty TEXT,
    event TEXT NOT NULL,
    staff TEXT,
    by_user TEXT NOT NULL,
    stamp TEXT,
    message TEXT,
    record TEXT
);
CREATE INDEX IF NOT EXISTS duty_notes ON staffing_log(plan,seq);
CREATE TABLE IF NOT EXISTS clock_record (
    id TEXT PRIMARY KEY,
    store_id TEXT NOT NULL,
    staff TEXT NOT NULL REFERENCES roster(code),
    duty TEXT,
    token TEXT,
    event TEXT NOT NULL,
    at TEXT NOT NULL,
    local TEXT NOT NULL,
    channel TEXT NOT NULL,
    effective INTEGER NOT NULL,
    correction_of TEXT,
    reason TEXT,
    clerk TEXT,
    created TEXT
);
CREATE INDEX IF NOT EXISTS staff_clock ON clock_record(staff,local);
CREATE INDEX IF NOT EXISTS duty_clock ON clock_record(duty,at);
CREATE TABLE IF NOT EXISTS timecard (
    id TEXT PRIMARY KEY REFERENCES attendance(id),
    staff TEXT NOT NULL,
    duty TEXT,
    breaks TEXT,
    source TEXT,
    planned INTEGER,
    actual INTEGER,
    overtime INTEGER,
    carry INTEGER,
    adjustment INTEGER,
    arriving INTEGER,
    leaving INTEGER,
    late INTEGER,
    early INTEGER,
    role TEXT,
    state TEXT,
    confirmed TEXT,
    confirmed_by TEXT,
    reason TEXT,
    sheet TEXT,
    store_id TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS timecard_duty ON timecard(duty);
CREATE TABLE IF NOT EXISTS wage_sheet (
    id TEXT PRIMARY KEY,
    store_id TEXT NOT NULL,
    starts TEXT,
    ends TEXT,
    title TEXT,
    prepared TEXT,
    creator TEXT,
    confirmed TEXT,
    approver TEXT,
    state TEXT,
    content TEXT,
    amount INTEGER,
    currency TEXT,
    posted TEXT,
    expense TEXT
);
CREATE TABLE IF NOT EXISTS wage_person (
    sheet TEXT REFERENCES wage_sheet(id),
    staff TEXT,
    position INTEGER,
    workdays INTEGER,
    minutes INTEGER,
    basic INTEGER,
    premium INTEGER,
    allowances INTEGER,
    commission INTEGER,
    amendments INTEGER,
    total INTEGER,
    details TEXT,
    PRIMARY KEY(sheet,staff)
);
CREATE TABLE IF NOT EXISTS wage_amendment (
    id TEXT PRIMARY KEY,
    sheet TEXT REFERENCES wage_sheet(id),
    staff TEXT,
    reason TEXT,
    amount INTEGER,
    clerk TEXT,
    created TEXT,
    kind TEXT
);
CREATE TABLE IF NOT EXISTS entry_meter (
    store_id TEXT NOT NULL,
    entrance TEXT NOT NULL,
    style TEXT NOT NULL,
    incoming INTEGER,
    outgoing INTEGER,
    employee_bp INTEGER,
    group_bp INTEGER,
    modulus INTEGER,
    active INTEGER,
    source TEXT,
    updated TEXT,
    PRIMARY KEY(store_id,entrance)
);
CREATE TABLE IF NOT EXISTS meter_posting (
    id TEXT PRIMARY KEY,
    store_id TEXT NOT NULL,
    entrance TEXT NOT NULL,
    at TEXT NOT NULL,
    incoming INTEGER,
    outgoing INTEGER,
    staff INTEGER,
    reset INTEGER,
    revision INTEGER,
    skip INTEGER,
    memo TEXT,
    source TEXT,
    created TEXT
);
CREATE INDEX IF NOT EXISTS door_event ON meter_posting(store_id,at,entrance);
CREATE TABLE IF NOT EXISTS demand_sheet (
    id TEXT PRIMARY KEY,
    title TEXT,
    store_id TEXT NOT NULL,
    starts TEXT,
    ends TEXT,
    creation TEXT,
    author TEXT,
    conditions TEXT,
    rule TEXT,
    summary TEXT,
    source TEXT,
    stage TEXT,
    plan TEXT
);
CREATE TABLE IF NOT EXISTS demand_station (
    sheet TEXT REFERENCES demand_sheet(id),
    seq INTEGER,
    day TEXT,
    opens TEXT,
    closes TEXT,
    role TEXT,
    base INTEGER,
    transactions INTEGER,
    parties INTEGER,
    load INTEGER,
    available INTEGER,
    requested INTEGER,
    assigned INTEGER,
    actual INTEGER,
    overridden INTEGER,
    note TEXT,
    PRIMARY KEY(sheet,seq)
);
