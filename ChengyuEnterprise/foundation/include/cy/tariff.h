#ifndef CY_TARIFF_H
#define CY_TARIFF_H

#include "cy/register.h"

enum cy_rate_type {
    CY_TAG = 0,
    CY_MEMBER = 1,
    CY_EVENT = 2,
    CY_CLEARANCE = 3,
    CY_CASE_PRICE = 4,
    CY_SUPERVISOR = 5
};

typedef struct cy_offer {
    int32_t ticket;
    int32_t type;
    int32_t level;
    int32_t priority;
    int32_t valid_from;
    int32_t valid_until;
    int32_t weekdays;
    int32_t opening;
    int32_t closing;
    int32_t discount_bp;
    cy_quantity threshold;
    cy_amount fixed_price;
    cy_quantity bundle_qty;
    cy_amount bundle_price;
} cy_offer;

typedef struct cy_visit {
    int32_t date;
    int32_t weekday;
    int32_t minute;
    int32_t level;
    cy_amount shelf_price;
    cy_quantity quantity;
    int32_t tax_bp;
    int32_t manual;
} cy_visit;

typedef struct cy_selection {
    int32_t ticket;
    int32_t type;
    int32_t priority;
    int32_t matched;
    cy_amount price;
    int64_t sets;
    cy_quantity loose;
    cy_totals totals;
} cy_selection;

CY_BEGIN
CY_API cy_status cy_choose_offer(
    const cy_visit *visit, const cy_offer *list, size_t count, cy_selection *decision
);
CY_API cy_status cy_examine_offer(
    const cy_visit *visit, const cy_offer *list, size_t count, int32_t *reasons
);
CY_END
#endif
