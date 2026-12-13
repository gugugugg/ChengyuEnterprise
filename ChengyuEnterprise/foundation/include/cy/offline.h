#ifndef CY_OFFLINE_H
#define CY_OFFLINE_H

#include "cy/base.h"

enum cy_page_state {
    CY_PAGE_NEW = 0,
    CY_PAGE_READY,
    CY_PAGE_KNOWN,
    CY_PAGE_REPEAT,
    CY_PAGE_OUTSIDE,
    CY_PAGE_HELD,
    CY_PAGE_CONFLICT
};

struct cy_page {
    int32_t source;
    int32_t session;
    int32_t content;
    int32_t revision;
    int64_t sequence;
    int64_t clock;
};

struct cy_checkpoint {
    int32_t source;
    int32_t session;
    int64_t confirmed;
};

struct cy_page_decision {
    int32_t state;
    int32_t position;
    int64_t first_missing;
    int64_t last_missing;
    int64_t confirmed;
};

enum cy_movement_kind {
    CY_MOVE_SALE = 1,
    CY_MOVE_RETURN,
    CY_MOVE_STOCK_IN,
    CY_MOVE_STOCK_OUT,
    CY_MOVE_BOOK,
    CY_MOVE_UNBOOK,
    CY_MOVE_PICKUP,
    CY_MOVE_ADJUST,
    CY_MOVE_DAMAGE,
    CY_MOVE_RESTORE,
    CY_MOVE_TRANSFER,
    CY_MOVE_ARRIVAL,
    CY_MOVE_COUNT,
    CY_MOVE_DISCARD
};

struct cy_branch_event {
    int32_t stock_key;
    int32_t branch;
    int32_t kind;
    int32_t document;
    int32_t slot;
    int32_t locked;
    cy_quantity units;
    cy_amount unit_cost;
};

struct cy_branch_opening {
    int32_t stock_key;
    int32_t branch;
    cy_quantity units;
    cy_quantity booked;
    cy_quantity isolated;
    cy_quantity transit;
    cy_amount unit_cost;
};

struct cy_event_effect {
    cy_quantity inventory;
    cy_quantity booking;
    cy_quantity isolated;
    cy_quantity in_transit;
    cy_quantity available;
    cy_quantity allocated;
    cy_quantity balance;
    cy_amount value;
    cy_amount unit_cost;
    int32_t state;
    int32_t review;
};

enum cy_move_reason {
    CY_BOOK_OK = 0,
    CY_BOOK_EXHAUSTED,
    CY_BOOK_WRONG_ORDER,
    CY_BOOK_CLOSED,
    CY_BOOK_UNKNOWN,
    CY_BOOK_SHORT,
    CY_BOOK_OVERFLOW,
    CY_BOOK_NOT_ARRIVED
};

CY_BEGIN

CY_API cy_status cy_organize_pages(
    const struct cy_page *pages, size_t count,
    const struct cy_checkpoint *start, size_t streams,
    int64_t through, int32_t accept_partial,
    struct cy_page_decision *decisions
);
CY_API cy_status cy_branch_post(
    const struct cy_branch_opening *opening, size_t count,
    const struct cy_branch_event *events, size_t movements,
    struct cy_event_effect *effects
);

CY_END
#endif
