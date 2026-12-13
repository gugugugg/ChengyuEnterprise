CREATE TABLE IF NOT EXISTS counter_trial (
    id TEXT PRIMARY KEY,
    store_id TEXT NOT NULL,
    desk TEXT NOT NULL,
    name TEXT,
    state TEXT,
    previous TEXT,
    owner TEXT,
    from_date TEXT,
    to_date TEXT,
    starts TEXT,
    ends TEXT,
    priority INTEGER,
    fallback INTEGER,
    created TEXT,
    changed TEXT,
    note TEXT
);
CREATE INDEX IF NOT EXISTS counter_scope ON counter_trial(store_id,state,from_date);

CREATE TABLE IF NOT EXISTS trial_service (
    trial TEXT REFERENCES counter_trial(id),
    family TEXT,
    channel TEXT,
    PRIMARY KEY(trial,family,channel)
);

CREATE TABLE IF NOT EXISTS trial_selection (
    trial TEXT REFERENCES counter_trial(id),
    family TEXT,
    kind TEXT,
    value TEXT,
    disposition TEXT,
    PRIMARY KEY(trial,family,kind,value)
);

CREATE TABLE IF NOT EXISTS trial_decision (
    seq INTEGER PRIMARY KEY,
    trial TEXT REFERENCES counter_trial(id),
    action TEXT,
    previous TEXT,
    target TEXT,
    reason TEXT,
    changed_at TEXT,
    operator TEXT,
    detail TEXT
);

CREATE TABLE IF NOT EXISTS trial_survey (
    id TEXT PRIMARY KEY,
    trial TEXT REFERENCES counter_trial(id),
    family TEXT,
    operation TEXT,
    as_of TEXT,
    created_at TEXT,
    clerk TEXT,
    criteria TEXT,
    inspected INTEGER,
    agreed INTEGER,
    absent INTEGER,
    added INTEGER,
    changed INTEGER,
    last_release INTEGER
);

CREATE TABLE IF NOT EXISTS trial_question (
    survey TEXT REFERENCES trial_survey(id),
    position INTEGER NOT NULL,
    local_no TEXT,
    title TEXT,
    category TEXT,
    outcome TEXT,
    field TEXT,
    source TEXT,
    proposal TEXT,
    impact TEXT,
    resolution TEXT,
    responsible TEXT,
    actioned TEXT,
    comment TEXT,
    PRIMARY KEY(survey,position)
);
CREATE INDEX IF NOT EXISTS survey_question ON trial_question(survey,resolution,local_no);

CREATE TABLE IF NOT EXISTS trial_correction (
    id TEXT PRIMARY KEY,
    survey TEXT,
    position INTEGER,
    remedy TEXT,
    operator TEXT,
    created_at TEXT,
    description TEXT,
    reference TEXT,
    FOREIGN KEY(survey,position) REFERENCES trial_question(survey,position)
);
