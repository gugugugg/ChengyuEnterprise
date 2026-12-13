CREATE TABLE IF NOT EXISTS cf_mandate (
    id             varchar(48) PRIMARY KEY,
    home           varchar(16) NOT NULL,
    label          varchar(140),
    run_id         varchar(48) NOT NULL,
    currency       varchar(8),
    warehouse      varchar(16),
    issuer         varchar(100),
    contact        varchar(120),
    started        varchar(40),
    state          varchar(20),
    effective      date,
    valid_until    date,
    rule_note      text,
    comparison     varchar(60),
    review_note    text,
    confirmed      varchar(40),
    reviewed_by    varchar(100),
    INDEX cf_mandate_store(home,effective),
    INDEX cf_mandate_run(run_id,state)
);

CREATE TABLE IF NOT EXISTS cf_counter (
    mandate        varchar(48) NOT NULL,
    book           varchar(24) NOT NULL,
    office         varchar(64),
    scope_id       varchar(40),
    service        varchar(32),
    mode           varchar(20),
    clerk          varchar(100),
    allowance      bigint,
    validity       int,
    accepts_remote boolean,
    notes          text,
    PRIMARY KEY(mandate,book),
    INDEX cf_counter_scope(book,scope_id)
);

CREATE TABLE IF NOT EXISTS cf_register (
    seq            bigint PRIMARY KEY AUTO_INCREMENT,
    mandate        varchar(48) NOT NULL,
    business       varchar(24),
    action         varchar(32),
    before_state   varchar(24),
    after_state    varchar(24),
    acted          varchar(40),
    operator       varchar(100),
    notes          text,
    INDEX cf_register_mandate(mandate,seq)
);

CREATE TABLE IF NOT EXISTS cf_return (
    id             varchar(48) PRIMARY KEY,
    mandate        varchar(48) NOT NULL,
    run_id         varchar(48) NOT NULL,
    outlet         varchar(16) NOT NULL,
    sale_store     varchar(16) NOT NULL,
    ticket         varchar(100) NOT NULL,
    order_day      date,
    business_day   date,
    member_id      varchar(100),
    customer       varchar(140),
    contact        varchar(140),
    state          varchar(32),
    category       varchar(48),
    reason         text,
    disposition    varchar(32),
    method         varchar(40),
    currency       varchar(8),
    amount         bigint,
    tax            bigint,
    item_count     int,
    local_case     varchar(100),
    operator       varchar(100),
    created_at     varchar(40),
    changed_at     varchar(40),
    expires_at     varchar(40),
    reviewer       varchar(100),
    review_time    varchar(40),
    comment_text   text,
    assignee       varchar(100),
    refund_no      varchar(100),
    paid_at        varchar(40),
    paid_amount    bigint,
    invoice        varchar(80),
    voucher        varchar(100),
    INDEX cf_sale_returns(sale_store,ticket,state),
    INDEX cf_received(outlet,business_day,state),
    INDEX cf_signed(refund_no),
    INDEX cf_operator(assignee,state)
);

CREATE TABLE IF NOT EXISTS cf_selection (
    application    varchar(48) NOT NULL,
    line           int NOT NULL,
    original       int NOT NULL,
    sku            varchar(100) NOT NULL,
    article        varchar(220),
    measure        varchar(60),
    qty_milli      bigint,
    disposition    varchar(32),
    amount         bigint,
    tax            bigint,
    cost           bigint,
    movement       varchar(100),
    batch          varchar(160),
    PRIMARY KEY(application,line),
    INDEX cf_articles(sku,disposition)
);

CREATE TABLE IF NOT EXISTS cf_route (
    application    varchar(48) NOT NULL,
    position_no    int NOT NULL,
    method         varchar(40),
    original       varchar(160),
    proposed       bigint,
    paid           bigint,
    payment_ref    varchar(180),
    PRIMARY KEY(application,position_no)
);

CREATE TABLE IF NOT EXISTS cf_visit (
    seq            bigint PRIMARY KEY AUTO_INCREMENT,
    application    varchar(48) NOT NULL,
    action_code    varchar(40),
    original       varchar(40),
    resulting      varchar(40),
    title          varchar(180),
    store_id       varchar(16),
    operator       varchar(100),
    recorded       varchar(40),
    details        json,
    INDEX cf_visit_case(application,seq)
);

CREATE TABLE IF NOT EXISTS cf_agreement (
    id             varchar(48) PRIMARY KEY,
    origin         varchar(16) NOT NULL,
    beneficiary    varchar(16) NOT NULL,
    currency       varchar(8),
    title          varchar(180),
    start_date     date,
    through        date,
    method         varchar(40),
    status         varchar(40),
    opened         varchar(40),
    maker          varchar(100),
    amount         bigint,
    tax            bigint,
    goods          bigint,
    commission     bigint,
    payable        bigint,
    daily_rate     bigint,
    approved_by    varchar(100),
    approved_at    varchar(40),
    remarks        text,
    INDEX cf_pair(origin,beneficiary,status)
);

CREATE TABLE IF NOT EXISTS cf_refund_offset (
    agreement      varchar(48) NOT NULL,
    application    varchar(48) NOT NULL,
    refund_no      varchar(100),
    ticket         varchar(100),
    business_day   date,
    amount         bigint,
    tax            bigint,
    goods          bigint,
    commission     bigint,
    payable        bigint,
    PRIMARY KEY(agreement,application),
    INDEX cf_source_case(application)
);

CREATE TABLE IF NOT EXISTS cf_settlement (
    agreement      varchar(48) NOT NULL,
    journal_type   varchar(36) NOT NULL,
    store_id       varchar(16),
    reference      varchar(120),
    amount         bigint,
    business_day   date,
    operator       varchar(100),
    created_at     varchar(40),
    memo           text,
    PRIMARY KEY(agreement,journal_type)
);
