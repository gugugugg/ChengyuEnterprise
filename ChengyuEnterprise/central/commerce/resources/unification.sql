CREATE TABLE IF NOT EXISTS un_batch (
    id              varchar(48) PRIMARY KEY,
    store_id        varchar(16) NOT NULL,
    source          varchar(40) NOT NULL,
    family          varchar(24) NOT NULL,
    title           varchar(180),
    as_of           date NOT NULL,
    collector       varchar(80),
    state           varchar(20) NOT NULL,
    planned         int,
    received        int NOT NULL DEFAULT 0,
    opened_at       varchar(40),
    submitted_at    varchar(40),
    confirmed_at    varchar(40),
    confirmed_by    varchar(80),
    label           varchar(80),
    notes           text,
    INDEX un_branch_list(store_id,family,as_of)
);

CREATE TABLE IF NOT EXISTS un_part (
    batch_id        varchar(48) NOT NULL,
    part_no         int NOT NULL,
    first_line      int NOT NULL,
    last_line       int NOT NULL,
    accepted        int NOT NULL,
    remark          varchar(200),
    received_at     varchar(40),
    PRIMARY KEY(batch_id,part_no)
);

CREATE TABLE IF NOT EXISTS un_entry (
    seq             bigint AUTO_INCREMENT PRIMARY KEY,
    batch_id        varchar(48) NOT NULL,
    line_no         int NOT NULL,
    part_no         int NOT NULL,
    source_no       varchar(100),
    source_title    varchar(220),
    discriminator   varchar(220),
    ref_key         varchar(160),
    body            json,
    proposal        json,
    outcome         varchar(24) NOT NULL,
    flag            varchar(60),
    comment_text    varchar(400),
    destination     bigint,
    base_revision   int,
    checked_by      varchar(80),
    checked_at      varchar(40),
    UNIQUE KEY un_batch_order(batch_id,line_no),
    INDEX un_batch_outcome(batch_id,outcome,seq),
    INDEX un_batch_source(batch_id,source_no),
    INDEX un_batch_match(batch_id,discriminator),
    INDEX un_backtrack(destination,batch_id)
);

CREATE TABLE IF NOT EXISTS un_object (
    object_id       bigint PRIMARY KEY,
    store_id        varchar(16) NOT NULL,
    family          varchar(24) NOT NULL,
    title           varchar(220),
    discriminator   varchar(220),
    ref_key         varchar(160),
    local_no        varchar(100),
    state           varchar(24),
    revision        int NOT NULL,
    effective       date NOT NULL,
    last_batch      varchar(48),
    body            json,
    INDEX un_find_by_ref(store_id,family,ref_key),
    INDEX un_find_by_name(store_id,family,discriminator),
    INDEX un_find_by_no(store_id,family,local_no)
);

CREATE TABLE IF NOT EXISTS un_revision (
    object_id       bigint NOT NULL,
    revision        int NOT NULL,
    batch_id        varchar(48),
    effective       date NOT NULL,
    changed_at      varchar(40),
    editor          varchar(80),
    reason          varchar(320),
    body            json,
    PRIMARY KEY(object_id,revision),
    INDEX un_as_of(object_id,effective,revision),
    INDEX un_issue_order(batch_id)
);

CREATE TABLE IF NOT EXISTS un_identity (
    store_id        varchar(16) NOT NULL,
    family          varchar(24) NOT NULL,
    source          varchar(40) NOT NULL,
    source_no       varchar(100) NOT NULL,
    object_id       bigint NOT NULL,
    first_batch     varchar(48),
    current_batch   varchar(48),
    PRIMARY KEY(store_id,family,source,source_no),
    INDEX un_object_alias(object_id)
);

CREATE TABLE IF NOT EXISTS un_alias (
    object_id       bigint NOT NULL,
    store_id        varchar(16) NOT NULL,
    family          varchar(24) NOT NULL,
    channel         varchar(32),
    token           varchar(160) NOT NULL,
    display_text    varchar(160),
    factor          decimal(14,4),
    starts          date NOT NULL,
    ends            date,
    origin          varchar(40),
    issuer          varchar(80),
    assignment      bigint AUTO_INCREMENT PRIMARY KEY,
    INDEX un_query_alias(store_id,family,token,starts),
    INDEX un_alias_origin(object_id,origin,channel)
);

CREATE TABLE IF NOT EXISTS un_opinion (
    no              bigint AUTO_INCREMENT PRIMARY KEY,
    entry_no        bigint NOT NULL,
    action_name     varchar(24),
    operator        varchar(80),
    discussed       varchar(40),
    memo            text,
    target          bigint,
    amendment       json,
    INDEX un_review_cycle(entry_no,no)
);

CREATE TABLE IF NOT EXISTS un_release (
    no              bigint AUTO_INCREMENT PRIMARY KEY,
    store_id        varchar(16) NOT NULL,
    family          varchar(24) NOT NULL,
    kind            varchar(24),
    object_id       bigint NOT NULL,
    revision        int,
    document        varchar(48),
    effective       date,
    publisher       varchar(80),
    ready_at        varchar(40),
    INDEX un_release_queue(store_id,family,no),
    INDEX un_release_object(object_id,revision)
);
