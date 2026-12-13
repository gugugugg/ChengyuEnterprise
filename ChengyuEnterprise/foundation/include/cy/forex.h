#ifndef CY_FOREX_H
#define CY_FOREX_H

#include "cy/base.h"

enum cy_money_code {
    CY_CNY = 1,
    CY_USD,
    CY_JPY
};

enum cy_round_style {
    CY_ROUND_RETAIL = 0,
    CY_ROUND_EVEN = 1,
    CY_ROUND_LOWER = 2,
    CY_ROUND_UPPER = 3,
    CY_ROUND_TRUNC = 4
};

enum cy_quote_side {
    CY_MID = 0,
    CY_ACQUIRE = 1,
    CY_DISPOSE = 2
};

struct cy_fx_item {
    cy_amount amount;
    int32_t source;
    int32_t target;
    int64_t source_rate;
    int64_t target_rate;
    int32_t rounding;
    int32_t cash_step;
};

struct cy_converted {
    cy_amount exact_minor;
    cy_amount booked;
    cy_amount cash;
    cy_amount adjustment;
    int64_t multiplier;
    int64_t denominator;
    int64_t residue;
    int32_t source_scale;
    int32_t target_scale;
};

struct cy_fx_payment {
    struct cy_fx_item conversion;
    int32_t fee_bp;
    int32_t recovery_bp;
    cy_amount minimum;
    cy_amount maximum;
    cy_amount fixed;
    int32_t inclusive;
    int32_t refund;
};

struct cy_fx_net {
    struct cy_converted tender;
    cy_amount service;
    cy_amount retained;
    cy_amount charged;
    cy_amount credited;
};

struct cy_quote_rate {
    int64_t mid;
    int64_t buy;
    int64_t sell;
    int64_t effective;
    int64_t revoked;
    int32_t currency;
    int32_t region;
    int32_t revision;
    int32_t enabled;
};

struct cy_quote_filter {
    int32_t currency;
    int32_t region;
    int32_t side;
    int64_t at;
    int64_t max_age;
};

struct cy_quote_pick {
    int32_t row;
    int32_t revision;
    int64_t price;
    int64_t age;
    int32_t generic;
};

CY_BEGIN

CY_API cy_status cy_quote_read(const char *text, int64_t *rate);
CY_API int32_t cy_currency_scale(int32_t code);
CY_API cy_status cy_fx_line(
    const struct cy_fx_item *item, struct cy_converted *result
);
CY_API cy_status cy_fx_lines(
    const struct cy_fx_item *items, size_t count, struct cy_converted *result
);
CY_API cy_status cy_fx_fee(
    const struct cy_fx_payment *payment, struct cy_fx_net *result
);
CY_API cy_status cy_find_rate(
    const struct cy_quote_rate *series, size_t count,
    const struct cy_quote_filter *conditions, struct cy_quote_pick *result
);
CY_API cy_status cy_make_spread(
    int64_t middle, int32_t buy_bp, int32_t sell_bp,
    int32_t places, int64_t *buy, int64_t *sell
);

CY_END
#endif
