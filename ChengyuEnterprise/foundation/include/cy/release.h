#ifndef CY_RELEASE_H
#define CY_RELEASE_H

#include "cy/base.h"

enum cy_issue_rule {
    CY_FEFO = 0,
    CY_FIFO = 1,
    CY_NEAREST = 2
};

enum cy_lot_state {
    CY_READY = 0,
    CY_INSPECT = 1,
    CY_RECALLED = 2,
    CY_BLOCKED = 3,
    CY_DISPOSAL = 4
};

enum cy_lot_decision {
    CY_PICKABLE = 0,
    CY_NOT_RELEASED = 1,
    CY_EXPIRED = 2,
    CY_REMAINING_LIFE = 3,
    CY_NOT_RECEIVED = 4,
    CY_NO_FREE_UNITS = 5,
    CY_OTHER_BATCH = 6,
    CY_REMAINDER_ONLY = 7,
    CY_OTHER_SECTION = 8
};

typedef struct cy_lot {
    int32_t lot_id;
    int32_t section;
    int32_t route;
    int32_t received;
    int32_t expires;
    int32_t status;
    cy_quantity on_hand;
    cy_quantity held;
    cy_quantity own_hold;
    cy_quantity damaged;
    cy_quantity pack;
    cy_amount unit_cost;
} cy_lot;

typedef struct cy_delivery_request {
    int32_t as_of;
    int32_t journey;
    int32_t keep_days;
    int32_t rule;
    int32_t lot_id;
    int32_t section;
    int32_t split;
    int32_t partial;
    cy_quantity need;
} cy_delivery_request;

typedef struct cy_pick_row {
    int32_t lot_id;
    int32_t rank;
    int32_t reason;
    int32_t remaining_days;
    cy_quantity eligible;
    cy_quantity usable;
    cy_quantity picked;
    cy_quantity released;
    cy_quantity balance;
    cy_amount cost;
} cy_pick_row;

typedef struct cy_release_summary {
    cy_quantity physical;
    cy_quantity eligible;
    cy_quantity usable;
    cy_quantity reserved;
    cy_quantity damaged;
    cy_quantity blocked;
    cy_quantity expired;
    cy_quantity picked;
    cy_quantity released;
    cy_quantity shortage;
    cy_amount amount;
    int32_t touched;
    int32_t earliest;
} cy_release_summary;

typedef struct cy_count_movement {
    int32_t occurred;
    int32_t posted;
    int32_t physical;
    int32_t reversal;
    cy_quantity change;
} cy_count_movement;

typedef struct cy_count_snapshot {
    int32_t started;
    int32_t counted;
    int32_t closed;
    int32_t use_scale;
    cy_quantity opening;
    cy_quantity submitted;
    cy_quantity tare;
    cy_quantity tolerance;
    cy_amount cost;
} cy_count_snapshot;

typedef struct cy_variance {
    cy_quantity actual;
    cy_quantity before;
    cy_quantity during;
    cy_quantity after;
    cy_quantity at_count;
    cy_quantity at_close;
    cy_quantity difference;
    cy_quantity change;
    cy_quantity adjusted;
    cy_amount amount;
    int32_t posted_late;
    int32_t requires_review;
} cy_variance;

CY_BEGIN
CY_API cy_status cy_allocate_lots(
    const cy_delivery_request *request, const cy_lot *lots, size_t count,
    cy_pick_row *rows, cy_release_summary *summary
);
CY_API cy_status cy_cycle_count(
    const cy_count_snapshot *snapshot, const cy_count_movement *changes,
    size_t count, cy_variance *result
);
CY_END

#endif
