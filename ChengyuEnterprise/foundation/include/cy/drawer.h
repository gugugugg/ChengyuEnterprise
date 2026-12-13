#ifndef CY_DRAWER_H
#define CY_DRAWER_H

#include "cy/base.h"

enum cy_kind {
    CY_SALE = 1,
    CY_REVERSAL = 2,
    CY_REFUND = 3,
    CY_FLOAT_IN = 4,
    CY_SAFE_DROP = 5,
    CY_EXPENSE = 6,
    CY_EXPENSE_REIMBURSED = 7,
    CY_FLOAT_RETURN = 8
};

enum cy_payment_kind {
    CY_CASH = 1,
    CY_CARD = 2,
    CY_WALLET = 3,
    CY_GIFT = 4,
    CY_ACCOUNT = 5,
    CY_PAPER = 6
};

typedef struct cy_tender {
    int32_t channel;
    int32_t number;
    cy_amount received;
} cy_tender;

typedef struct cy_drawer_entry {
    int32_t operation;
    int32_t channel;
    cy_amount received;
    cy_amount change;
    int32_t number;
    int32_t part;
} cy_drawer_entry;

typedef struct cy_invoice_payment {
    cy_amount sale;
    cy_amount paid;
    cy_amount change;
    cy_amount outstanding;
    cy_amount non_cash;
    cy_amount applied_cash;
    cy_amount credit;
    int32_t components;
} cy_invoice_payment;

typedef struct cy_drawer_balance {
    cy_amount opening;
    cy_amount cash_in;
    cy_amount cash_reversed;
    cy_amount change;
    cy_amount cash_out;
    cy_amount card;
    cy_amount wallet;
    cy_amount gift;
    cy_amount account;
    cy_amount paper;
    cy_amount deposits;
    cy_amount drops;
    cy_amount expenses;
    cy_amount returned;
    cy_amount sales;
    cy_amount reversals;
    cy_amount refunds;
    cy_amount expected;
    cy_amount counted;
    cy_amount over_short;
    int32_t tickets;
    int32_t voids;
    int32_t credits;
} cy_drawer_balance;

typedef struct cy_note_count {
    int32_t value;
    int32_t total;
    int32_t reserve;
    int32_t soiled;
} cy_note_count;

typedef struct cy_cash_pick {
    cy_amount requested;
    cy_amount supplied;
    cy_amount missing;
    int32_t units;
} cy_cash_pick;

CY_BEGIN
CY_API cy_status cy_apply_tenders(
    cy_amount due, const cy_tender *rows, size_t count, cy_invoice_payment *payment,
    cy_drawer_entry *details
);
CY_API cy_status cy_drawer_close(
    cy_amount initial, const cy_drawer_entry *rows, size_t count,
    const cy_note_count *stock, size_t note_count, cy_drawer_balance *balance
);
CY_API cy_status cy_count_change(
    cy_amount target, const cy_note_count *stock, size_t count, int32_t *issued, cy_cash_pick *plan
);
CY_END

#endif
