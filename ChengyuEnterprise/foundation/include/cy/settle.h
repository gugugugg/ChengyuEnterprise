#ifndef CY_SETTLE_H
#define CY_SETTLE_H

#include "cy/base.h"

enum cy_pay_class {
    CY_PAY_ALL = 0,
    CY_PAY_GOODS = 1,
    CY_PAY_RESERVE = 2,
    CY_PAY_EXPENSES = 3,
    CY_PAY_SERVICE = 4
};

enum cy_payment_state {
    CY_PAYMENT_POSTED = 0,
    CY_PAYMENT_UNKNOWN = 1,
    CY_PAYMENT_PARTIAL = 2,
    CY_PAYMENT_BLOCKED = 3,
    CY_PAYMENT_REVERSED = 4,
    CY_PAYMENT_DENIED = 5,
    CY_PAYMENT_CANCELLED = 6,
    CY_PAYMENT_LATER = 7
};

enum cy_pay_options {
    CY_COVER_EARLY = 1,
    CY_COVER_WHOLE = 2,
    CY_COVER_RESERVE = 4,
    CY_COVER_CONFIRMED = 8
};

struct cy_obligation {
    int64_t id;
    int64_t party;
    int64_t store;
    int32_t currency;
    int32_t kind;
    int32_t issued;
    int32_t due;
    int32_t release;
    int32_t stopped;
    cy_amount amount;
    cy_amount carried;
    cy_amount frozen;
};

struct cy_payment {
    int64_t party;
    int64_t store;
    int64_t intended;
    int32_t currency;
    int32_t kind;
    int32_t value_day;
    int32_t flags;
    size_t reverse;
    cy_amount gross;
};

struct cy_settled {
    cy_amount paid;
    cy_amount remaining;
    cy_amount available;
    cy_amount restricted;
    cy_amount returned;
    int32_t closed;
    int32_t delay;
    int32_t ready;
    int32_t touched;
};

struct cy_remitted {
    cy_amount processed;
    cy_amount unused;
    cy_amount returned;
    int32_t state;
    int32_t assignments;
};

struct cy_discharge {
    size_t payment;
    size_t line;
    size_t origin;
    cy_amount assigned;
    cy_amount left;
    cy_amount reversed;
    int32_t cleared;
    int32_t early;
};

CY_BEGIN
CY_API cy_status cy_apply_payments(
    int32_t as_of,
    const struct cy_obligation *orders, size_t count,
    const struct cy_payment *payments, size_t changes,
    struct cy_settled *dues, struct cy_remitted *receipts,
    struct cy_discharge *detail, size_t capacity, size_t *written
);
CY_END
#endif
