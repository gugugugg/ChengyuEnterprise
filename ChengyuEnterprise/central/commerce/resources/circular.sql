CREATE TABLE IF NOT EXISTS rd_subscriber (
    store_id        varchar(16) NOT NULL,
    desk            varchar(40) NOT NULL,
    family          varchar(24) NOT NULL,
    title           varchar(150),
    registered      varchar(40),
    recipient       varchar(80),
    state           varchar(20),
    confirmed_no    bigint NOT NULL DEFAULT 0,
    last_packet     varchar(48),
    last_ack        varchar(40),
    PRIMARY KEY(store_id,desk,family)
);

CREATE TABLE IF NOT EXISTS rd_packet (
    id              varchar(48) PRIMARY KEY,
    store_id        varchar(16) NOT NULL,
    desk            varchar(40) NOT NULL,
    family          varchar(24) NOT NULL,
    kind            varchar(24),
    created_at      varchar(40),
    sender          varchar(80),
    title           varchar(160),
    low_mark        bigint NOT NULL,
    high_mark       bigint NOT NULL,
    part_size       int,
    entries         int,
    state           varchar(24),
    delivered       varchar(40),
    accepted        varchar(40),
    operator        varchar(80),
    receipt_no      varchar(48),
    note            text,
    INDEX rd_mailbox(store_id,desk,family,state)
);

CREATE TABLE IF NOT EXISTS rd_detail (
    packet          varchar(48) NOT NULL,
    line_no         int NOT NULL,
    release_no      bigint NOT NULL,
    object_id       bigint NOT NULL,
    revision        int NOT NULL,
    local_no        varchar(100),
    starts          date,
    body            json,
    PRIMARY KEY(packet,line_no),
    INDEX rd_object(packet,object_id)
);

CREATE TABLE IF NOT EXISTS rd_alias (
    packet          varchar(48) NOT NULL,
    object_id       bigint NOT NULL,
    assignment      bigint NOT NULL,
    channel         varchar(32),
    token           varchar(160),
    display_text    varchar(160),
    factor          decimal(14,4),
    starts          date,
    ends            date,
    origin          varchar(40),
    PRIMARY KEY(packet,object_id,assignment)
);

CREATE TABLE IF NOT EXISTS rd_delivery (
    packet          varchar(48) NOT NULL,
    part_no         int NOT NULL,
    first_read      varchar(40),
    last_read       varchar(40),
    requests        int,
    lines_sent      int,
    PRIMARY KEY(packet,part_no)
);

CREATE TABLE IF NOT EXISTS rd_register (
    receipt_no      varchar(48) PRIMARY KEY,
    packet          varchar(48),
    ack_type        varchar(20),
    received_at     varchar(40),
    recipient       varchar(80),
    records         int,
    tokens          int,
    notes           text,
    INDEX rd_proof(packet,received_at)
);
