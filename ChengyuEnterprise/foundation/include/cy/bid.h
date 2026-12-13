#ifndef CY_BID_H
#define CY_BID_H

#include "cy/base.h"

enum cy_purchase_preference {
    CY_LOW_COST = 0,
    CY_FIRST_AVAILABLE = 1,
    CY_WORKING_CAPITAL = 2
};

enum cy_ticket_reason {
    CY_ACCEPTABLE = 0,
    CY_SUPPLY_LIMIT = 1,
    CY_OUTSIDE_DATE = 2,
    CY_PAST_ETA = 3,
    CY_NOT_PACKED = 4,
    CY_OVER_SHELF = 5,
    CY_CREDIT_LIMIT = 6
};

typedef struct cy_demand {
    cy_quantity requested_milli;
    cy_quantity warehouse_limit;
    int32_t order_day;
    int32_t delivery_day;
    int32_t preference;
    int32_t funding_bp;
    int32_t claim_tax;
    int32_t allow_extra;
} cy_demand;

typedef struct cy_bid {
    int32_t bid_id;
    int32_t offer_begins;
    int32_t offer_ends;
    int32_t dispatch_days;
    int32_t journey_days;
    int32_t terms_days;
    int32_t tax_bp;
    int32_t discount_bp;
    int32_t damaged_bp;
    int32_t free_every;
    int32_t free_count;
    cy_quantity pack_milli;
    cy_quantity minimum_milli;
    cy_quantity limit_milli;
    cy_amount pack_cost;
    cy_amount carriage;
    cy_amount free_at;
    cy_amount ship_per_pack;
    cy_amount credit_left;
    cy_amount deposit_per_case;
} cy_bid;

typedef struct cy_break {
    int32_t bid_id;
    int32_t at_packs;
    cy_amount pack_cost;
    int32_t extra_discount_bp;
} cy_break;

typedef struct cy_evaluation {
    int32_t bid_id;
    int32_t rejection;
    int32_t promised_day;
    int32_t due_day;
    int32_t packs;
    int32_t free_packs;
    int32_t range_index;
    cy_quantity delivered_milli;
    cy_quantity damaged_milli;
    cy_quantity acceptable_milli;
    cy_quantity spare_milli;
    cy_amount selected_cost;
    cy_amount goods;
    cy_amount off;
    cy_amount transport;
    cy_amount tax;
    cy_amount recoverable;
    cy_amount deposit;
    cy_amount payable;
    cy_amount landed;
    cy_amount interest;
    cy_amount effective;
    cy_amount per_unit;
} cy_evaluation;

CY_BEGIN
CY_API cy_status cy_compare_bids(
    const cy_demand *need, const cy_bid *bids, size_t count, const cy_break *schedule,
    size_t steps, cy_evaluation *results, int32_t *winner
);
CY_END

#endif
