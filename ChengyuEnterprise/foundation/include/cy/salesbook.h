#ifndef CY_SALESBOOK_H
#define CY_SALESBOOK_H

#include "cy/base.h"

enum cy_branch_mode {
    CY_BRANCH = 1,
    CY_CONCESSION = 2,
    CY_RENTAL = 3,
    CY_COUNTER = 4
};

typedef struct cy_period {
    int32_t first;
    int32_t next;
    int32_t extra_period;
    int32_t weeks[12];
} cy_period;

typedef struct cy_day_info {
    int32_t day;
    int32_t weekday;
    int32_t week;
    int32_t period;
    int32_t quarter;
    int32_t part;
    int32_t day_of_period;
    int32_t first_day;
    int32_t last_day;
    int32_t next;
    int32_t extra;
} cy_day_info;

typedef struct cy_concession_entry {
    int32_t mode;
    int32_t event;
    cy_amount face;
    cy_amount allowance;
    cy_amount coupon;
    cy_amount delivery;
    cy_amount refund;
    cy_amount compensation;
} cy_concession_entry;

typedef struct cy_concession_totals {
    cy_amount sale;
    cy_amount paid;
    cy_amount basis;
    cy_amount collection;
    cy_amount subsidy;
    cy_amount rebate;
    cy_amount shipping;
    cy_amount reversed;
    cy_amount invoice;
} cy_concession_totals;

typedef struct cy_statement_tier {
    cy_amount after;
    int32_t rate_bp;
} cy_statement_tier;

typedef struct cy_statement {
    int32_t mode;
    int32_t calculation;
    int32_t rate_bp;
    int32_t tax_bp;
    int32_t withholding_bp;
    cy_amount allowance;
    cy_amount cap;
    cy_amount minimum;
    cy_amount advance;
    cy_amount guarantee;
} cy_statement;

typedef struct cy_statement_result {
    cy_amount reported;
    cy_amount basis;
    cy_amount fee;
    cy_amount floor_difference;
    cy_amount waived;
    cy_amount recovered_tax;
    cy_amount reserve;
    cy_amount unearned;
    cy_amount channel;
    cy_amount net;
} cy_statement_result;

CY_BEGIN
CY_API int32_t cy_trading_day(int32_t civil, int32_t minute, int32_t opening);
CY_API cy_status cy_period_lookup(const cy_period *calendar, int32_t date, cy_day_info *info);
CY_API cy_status cy_counter_record(
    const cy_concession_entry *entry, cy_concession_totals *totals
);
CY_API cy_status cy_counter_statement(
    const cy_statement *contract, cy_amount sales, const cy_statement_tier *tiers,
    size_t count, cy_amount *pieces, cy_statement_result *result
);
CY_END

#endif
