#ifndef CY_RETURNS_H
#define CY_RETURNS_H

#include "cy/base.h"

enum cy_tender_order {
    CY_ORIGINAL_PROPORTION = 0,
    CY_CASH_FIRST = 1,
    CY_CASH_LAST = 2,
    CY_LAST_TENDER = 3
};

typedef struct cy_sale_position {
    int32_t line;
    int32_t period;
    cy_quantity quantity;
    cy_quantity returned;
    cy_amount gross;
    cy_amount discount;
    cy_amount voucher;
    cy_amount tax;
    cy_amount deposit;
    int32_t loyalty;
    int32_t accounted;
} cy_sale_position;

typedef struct cy_return_request {
    int32_t line;
    int32_t cause;
    cy_quantity quantity;
    cy_quantity packaging;
    cy_amount deduction;
} cy_return_request;

typedef struct cy_return_credit {
    int32_t line;
    int32_t cause;
    cy_quantity quantity;
    cy_quantity balance;
    cy_amount gross;
    cy_amount discount;
    cy_amount voucher;
    cy_amount net;
    cy_amount tax;
    cy_amount deposit;
    cy_amount deduction;
    cy_amount payable;
    int64_t points;
    int32_t full_line;
} cy_return_credit;

typedef struct cy_repayment {
    int32_t channel;
    int32_t sequence;
    cy_amount original;
    cy_amount refunded;
    cy_amount held;
} cy_repayment;

typedef struct cy_channel_return {
    int32_t channel;
    int32_t sequence;
    cy_amount available;
    cy_amount transfer;
    cy_amount after;
} cy_channel_return;

CY_BEGIN
CY_API cy_status cy_refund_amount(
    cy_amount paid, cy_quantity sold, cy_quantity previous,
    cy_quantity returned, cy_amount *refund
);
CY_API cy_status cy_reverse_items(
    const cy_sale_position *sales, size_t count,
    const cy_return_request *requests, size_t length, cy_return_credit *credits
);
CY_API cy_status cy_refund_channels(
    const cy_repayment *original, size_t count, int32_t strategy,
    cy_amount requested, cy_channel_return *refunds
);
CY_END
#endif
