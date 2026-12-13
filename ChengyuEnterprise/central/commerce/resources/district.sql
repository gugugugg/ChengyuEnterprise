CREATE TABLE IF NOT EXISTS hc_run (
    id              varchar(48) PRIMARY KEY,
    store_id        varchar(16) NOT NULL,
    warehouse       varchar(16) NOT NULL,
    label           varchar(160),
    as_of           date NOT NULL,
    first_day       date NOT NULL,
    currency        varchar(8),
    owner           varchar(80),
    state           varchar(24),
    opened          varchar(40),
    changed         varchar(40),
    comment_text    text,
    sequence_no     bigint NOT NULL DEFAULT 0,
    INDEX hc_runs(store_id,state,as_of)
);

CREATE TABLE IF NOT EXISTS hc_stream (
    run_id          varchar(48) NOT NULL,
    book            varchar(24) NOT NULL,
    state           varchar(20),
    opened          varchar(40),
    changed         varchar(40),
    expected_count  bigint DEFAULT 0,
    packets         int DEFAULT 0,
    arrivals        bigint DEFAULT 0,
    posted          bigint DEFAULT 0,
    rejected        bigint DEFAULT 0,
    first_seq       bigint,
    last_seq        bigint,
    last_receipt    varchar(48),
    PRIMARY KEY(run_id,book)
);

CREATE TABLE IF NOT EXISTS hc_history (
    seq             bigint AUTO_INCREMENT PRIMARY KEY,
    run_id          varchar(48),
    book            varchar(24),
    action_code     varchar(32),
    current_state   varchar(24),
    prior_state     varchar(24),
    actor           varchar(80),
    occurred        varchar(40),
    notes           text,
    INDEX hc_trace_run(run_id,seq)
);

CREATE TABLE IF NOT EXISTS hc_packet (
    document        varchar(48) PRIMARY KEY,
    run_id          varchar(48) NOT NULL,
    book            varchar(24) NOT NULL,
    kind            varchar(24),
    store_id        varchar(16) NOT NULL,
    state           varchar(24),
    origin          varchar(48),
    delivered_at    varchar(40),
    opened_at       varchar(40),
    handled_at      varchar(40),
    reply           varchar(48),
    attempt         int NOT NULL DEFAULT 0,
    n_entries       int,
    n_received      int,
    n_posted        int,
    n_held          int,
    n_duplicates    int,
    low_mark        bigint,
    high_mark       bigint,
    operator        varchar(80),
    note            text,
    INDEX hc_packets(run_id,book,state),
    INDEX hc_packet_response(reply)
);

CREATE TABLE IF NOT EXISTS hc_event (
    id              bigint AUTO_INCREMENT PRIMARY KEY,
    run_id          varchar(48) NOT NULL,
    book            varchar(24) NOT NULL,
    origin          varchar(48) NOT NULL,
    sequence_no     bigint NOT NULL,
    kind            varchar(24) NOT NULL,
    ref_no          varchar(100) NOT NULL,
    business_day    date NOT NULL,
    occurred        varchar(40),
    payload         json,
    state           varchar(24) NOT NULL,
    flag            varchar(80),
    complaint       varchar(240),
    handled_at      varchar(40),
    UNIQUE KEY hc_event_no(run_id,sequence_no),
    INDEX hc_packet_handle(origin,state,id),
    INDEX hc_business_ident(run_id,kind,ref_no),
    INDEX hc_business_day(run_id,book,business_day,state)
);

CREATE TABLE IF NOT EXISTS hc_warning (
    id              bigint AUTO_INCREMENT PRIMARY KEY,
    run_id          varchar(48) NOT NULL,
    event_id        bigint NOT NULL,
    category        varchar(32),
    ref_no          varchar(100),
    reason          varchar(300),
    resolved        varchar(24),
    owner           varchar(80),
    created_at      varchar(40),
    processed       varchar(40),
    memo            text,
    INDEX hc_warn_by_run(run_id,resolved,category),
    INDEX hc_warn_by_event(event_id)
);

CREATE TABLE IF NOT EXISTS hc_sale (
    run_id          varchar(48) NOT NULL,
    ticket          varchar(100) NOT NULL,
    event_id        bigint,
    store_id        varchar(16) NOT NULL,
    business_day    date,
    shift_no        varchar(80),
    source          varchar(24),
    operator        varchar(80),
    member_id       varchar(100),
    gross           bigint,
    discount        bigint,
    net             bigint,
    tax             bigint,
    ex_tax          bigint,
    change_due      bigint,
    refunded        bigint DEFAULT 0,
    points          int,
    coupons         json,
    currency        varchar(8),
    paid_at         varchar(40),
    PRIMARY KEY(run_id,ticket),
    INDEX hc_sale_day(run_id,business_day,source),
    INDEX hc_sale_member(run_id,member_id,business_day),
    INDEX hc_shift(run_id,shift_no)
);

CREATE TABLE IF NOT EXISTS hc_sale_line (
    run_id          varchar(48) NOT NULL,
    ticket          varchar(100) NOT NULL,
    position_no     int NOT NULL,
    sku             varchar(100) NOT NULL,
    barcode         varchar(100),
    product         varchar(220),
    measure         varchar(40),
    qty_milli       bigint,
    rate            bigint,
    cost            bigint,
    gross           bigint,
    discount        bigint,
    net             bigint,
    tax_bp          int,
    tax             bigint,
    returned_milli  bigint DEFAULT 0,
    returned        bigint DEFAULT 0,
    PRIMARY KEY(run_id,ticket,position_no),
    INDEX hc_product_turn(run_id,sku,ticket)
);

CREATE TABLE IF NOT EXISTS hc_cash (
    run_id          varchar(48) NOT NULL,
    document        varchar(100) NOT NULL,
    position_no     int NOT NULL,
    business_day    date,
    operation       varchar(16),
    shift_no        varchar(80),
    method          varchar(24),
    reference       varchar(160),
    amount          bigint,
    net             bigint,
    PRIMARY KEY(run_id,document,position_no),
    INDEX hc_tender(run_id,business_day,method)
);

CREATE TABLE IF NOT EXISTS hc_refund (
    run_id          varchar(48) NOT NULL,
    refund_no       varchar(100) NOT NULL,
    event_id        bigint,
    ticket          varchar(100),
    outlet          varchar(16),
    sale_store      varchar(16),
    business_day    date,
    shift_no        varchar(80),
    member_id       varchar(100),
    operator        varchar(80),
    method          varchar(24),
    amount          bigint,
    tax             bigint,
    currency        varchar(8),
    reason          text,
    disposition     varchar(40),
    status          varchar(24),
    issued          varchar(40),
    PRIMARY KEY(run_id,refund_no),
    INDEX hc_refund_day(run_id,business_day),
    INDEX hc_refund_ticket(run_id,ticket)
);

CREATE TABLE IF NOT EXISTS hc_refund_line (
    run_id          varchar(48) NOT NULL,
    refund_no       varchar(100) NOT NULL,
    position_no     int NOT NULL,
    original        int,
    sku             varchar(100),
    article         varchar(220),
    qty_milli       bigint,
    amount          bigint,
    tax             bigint,
    cost            bigint,
    lot             varchar(160),
    disposition     varchar(60),
    movement        varchar(100),
    PRIMARY KEY(run_id,refund_no,position_no),
    INDEX hc_return_item(run_id,sku)
);

CREATE TABLE IF NOT EXISTS hc_book (
    run_id          varchar(48) NOT NULL,
    voucher         varchar(100) NOT NULL,
    event_id        bigint,
    sequence_no     bigint,
    business_day    date,
    store_id        varchar(16),
    kind            varchar(40),
    reference       varchar(120),
    currency        varchar(8),
    memo            text,
    operator        varchar(80),
    state           varchar(24),
    reversed_by     varchar(100),
    debit           bigint,
    credit          bigint,
    source          varchar(48),
    recorded_at     varchar(40),
    PRIMARY KEY(run_id,voucher),
    INDEX hc_book_day(run_id,business_day,kind),
    INDEX hc_book_ref(run_id,reference)
);

CREATE TABLE IF NOT EXISTS hc_posting (
    run_id          varchar(48) NOT NULL,
    voucher         varchar(100) NOT NULL,
    position_no     int NOT NULL,
    account         varchar(48),
    debit           bigint,
    credit          bigint,
    dimension_name  varchar(180),
    memo            text,
    counterpart     varchar(180),
    PRIMARY KEY(run_id,voucher,position_no),
    INDEX hc_post_account(run_id,account,voucher)
);

CREATE TABLE IF NOT EXISTS hc_member (
    run_id          varchar(48) NOT NULL,
    member_id       varchar(100) NOT NULL,
    home            varchar(16),
    name            varchar(160),
    tier            varchar(40),
    state           varchar(24),
    currency        varchar(8),
    opening_points  bigint,
    opening_funds   bigint,
    points          bigint,
    funds           bigint,
    lifetime_visits bigint,
    lifetime_spend  bigint,
    last_sale       varchar(40),
    last_number     bigint,
    PRIMARY KEY(run_id,member_id),
    INDEX hc_card_group(run_id,home,state)
);

CREATE TABLE IF NOT EXISTS hc_club_entry (
    run_id          varchar(48) NOT NULL,
    operation       varchar(24) NOT NULL,
    slip            varchar(100) NOT NULL,
    event_id        bigint,
    member_id       varchar(100),
    store_id        varchar(16),
    business_day    date,
    kind            varchar(40),
    reference       varchar(120),
    method          varchar(40),
    currency        varchar(8),
    amount          bigint,
    current_value   bigint,
    expiry          date,
    memo            text,
    operator        varchar(80),
    occurred        varchar(40),
    PRIMARY KEY(run_id,operation,slip),
    INDEX hc_member_day(run_id,member_id,operation,business_day),
    INDEX hc_operation_ref(run_id,reference)
);

CREATE TABLE IF NOT EXISTS hc_stock (
    run_id          varchar(48) NOT NULL,
    warehouse       varchar(16) NOT NULL,
    sku             varchar(100) NOT NULL,
    section         varchar(60),
    opened_milli    bigint,
    on_hand         bigint,
    reserved_qty    bigint,
    blocked_qty     bigint,
    rate            bigint,
    location        varchar(64),
    last_number     bigint,
    last_seen       varchar(40),
    PRIMARY KEY(run_id,warehouse,sku),
    INDEX hc_stock_area(run_id,section)
);

CREATE TABLE IF NOT EXISTS hc_move (
    run_id          varchar(48) NOT NULL,
    transfer_no     varchar(100) NOT NULL,
    event_id        bigint,
    warehouse       varchar(16),
    sku             varchar(100),
    business_day    date,
    kind            varchar(40),
    qty             bigint,
    on_hand         bigint,
    rate            bigint,
    source          varchar(120),
    lot             text,
    memo            text,
    operator        varchar(80),
    occurred        varchar(40),
    PRIMARY KEY(run_id,transfer_no),
    INDEX hc_move_by_sku(run_id,sku,business_day),
    INDEX hc_move_by_source(run_id,source)
);

CREATE TABLE IF NOT EXISTS hc_lot (
    run_id          varchar(48) NOT NULL,
    transfer_no     varchar(100) NOT NULL,
    position_no     int NOT NULL,
    lot_id          varchar(100),
    batch           varchar(120),
    location        varchar(64),
    rate            bigint,
    qty             bigint,
    expiry          date,
    PRIMARY KEY(run_id,transfer_no,position_no),
    INDEX hc_batch_moves(run_id,batch)
);
