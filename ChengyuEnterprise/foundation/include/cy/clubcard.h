#ifndef CY_CLUBCARD_H
#define CY_CLUBCARD_H

#include "cy/base.h"

enum cy_card_result {
    CY_CARD_VISIT = 1,
    CY_CARD_LEVEL = 2,
    CY_CARD_CREDIT = 3,
    CY_CARD_DEBIT = 4,
    CY_CARD_STATUS = 5
};

typedef int32_t (*cy_card_push)(
    void *context, size_t row, int32_t event,
    const char *number, const char *store, const char *stamp,
    int64_t value, const char *memo
);

typedef struct cy_card_batch {
    int64_t lines;
    int64_t skipped;
    int64_t transactions;
    int64_t earned;
    int64_t used;
    int64_t corrections;
} cy_card_batch;

CY_BEGIN
CY_API cy_status cy_read_card_batch(
    const char *text, int32_t revision, cy_card_push flow, void *context,
    cy_card_batch *summary, int32_t *bad_line
);
CY_END
#endif
