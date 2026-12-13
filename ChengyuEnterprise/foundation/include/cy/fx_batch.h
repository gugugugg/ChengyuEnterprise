#ifndef CY_FX_BATCH_H
#define CY_FX_BATCH_H

#include "cy/forex.h"

struct cy_fx_slice {
    cy_amount given;
    cy_amount initial;
    cy_amount allocated;
    cy_amount shift;
    int64_t numerator;
    int64_t denominator;
    int32_t position;
};

struct cy_fx_head {
    cy_amount given;
    cy_amount rounded_lines;
    cy_amount net;
    cy_amount rounding;
    cy_amount cash;
    cy_amount change;
};

struct cy_fx_return {
    cy_amount paid;
    cy_amount booked;
    cy_amount fee;
    cy_amount returned;
    cy_amount paid_back;
    cy_amount fee_back;
    cy_amount request;
    int32_t step;
    int32_t refundable_bp;
};

struct cy_fx_credit {
    cy_amount receive;
    cy_amount fee;
    cy_amount payable;
    cy_amount outstanding;
    cy_amount open_fee;
    cy_amount balance;
    int32_t closed;
};

struct cy_float_plan {
    cy_amount opening;
    cy_amount target;
    cy_amount minimum;
    cy_amount replenishment;
    cy_amount surplus;
    int32_t busiest;
    int32_t samples;
};

CY_BEGIN
CY_API cy_status cy_fx_allocate(
    const struct cy_fx_item *terms, const cy_amount *amounts, size_t count,
    struct cy_fx_slice *lines, struct cy_fx_head *result
);
CY_API cy_status cy_fx_refund(
    const struct cy_fx_return *source, struct cy_fx_credit *result
);
CY_API cy_status cy_fx_float(
    const cy_amount *incoming, const cy_amount *outgoing, int32_t days, int32_t periods,
    cy_amount cash, cy_amount reserve, int32_t percentile, cy_amount step,
    struct cy_float_plan *plan, cy_amount *draw, cy_amount *typical
);
CY_END
#endif
