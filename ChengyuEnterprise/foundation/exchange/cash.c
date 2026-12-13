#include "cy/fx_batch.h"

#include <stdlib.h>

extern void fxdraw_(
    const int64_t *incoming, const int64_t *outgoing,
    const int32_t *days, const int32_t *periods, int64_t *draw, int32_t *peak
);
extern void fxrank_(
    const int64_t *values, const int32_t *size, int32_t *order, int32_t *temporary
);
extern void fxhour_(
    const int64_t *incoming, const int64_t *outgoing, const int32_t *days,
    const int32_t *periods, const int32_t *k, int64_t *column,
    int32_t *order, int32_t *temporary, int64_t *profile
);

static cy_status check_drawers(
    const int64_t *incoming, const int64_t *outgoing, int32_t days, int32_t periods
)
{
    for (int32_t day = 0; day < days; ++day) {
        __int128 balance = 0;
        for (int32_t period = 0; period < periods; ++period) {
            const size_t index = (size_t)day * periods + period;
            if (incoming[index] < 0 || outgoing[index] < 0)
                return CY_BAD_ENTRY;
            balance += incoming[index];
            if (balance > INT64_MAX)
                return CY_CAPACITY;
            balance -= outgoing[index];
            if (balance <= INT64_MIN)
                return CY_CAPACITY;
        }
    }
    return CY_OK;
}

cy_status cy_fx_float(
    const cy_amount *incoming, const cy_amount *outgoing, int32_t days, int32_t periods,
    cy_amount cash, cy_amount reserve, int32_t percentile, cy_amount step,
    struct cy_float_plan *plan, cy_amount *draw, cy_amount *typical
)
{
    if (days <= 0 || periods <= 0 || step <= 0 || percentile < 1 || percentile > 100)
        return CY_BAD_ENTRY;
    if (cash < 0 || reserve < 0)
        return CY_BAD_ENTRY;
    if (days >= INT32_MAX / 2 || periods == INT32_MAX)
        return CY_CAPACITY;
    const cy_status rc = check_drawers(incoming, outgoing, days, periods);
    if (rc != CY_OK)
        return rc;
    int32_t *scratch = calloc((size_t)days * 3, sizeof(int32_t));
    int64_t *column = calloc((size_t)days, sizeof(int64_t));
    if (!scratch || !column) {
        free(scratch);
        free(column);
        return CY_CAPACITY;
    }
    int32_t *indices = scratch + days;
    int32_t *work = indices + days;
    fxdraw_(incoming, outgoing, &days, &periods, draw, scratch);
    fxrank_(draw, &days, indices, work);
    const int32_t k = (int32_t)(((int64_t)percentile * days + 99) / 100);
    const int32_t selected = indices[k - 1] - 1;
    const int64_t daily = draw[selected];
    plan->busiest = scratch[selected];
    fxhour_(incoming, outgoing, &days, &periods, &k, column, indices, work, typical);
    free(scratch);
    free(column);
    const __int128 required = (__int128)daily + reserve;
    const __int128 target = ((required + step - 1) / step) * step;
    if (target > INT64_MAX)
        return CY_CAPACITY;
    plan->opening = cash;
    plan->minimum = (int64_t)required;
    plan->target = (int64_t)target;
    plan->replenishment = cash < target ? plan->target - cash : 0;
    plan->surplus = cash > target ? cash - plan->target : 0;
    plan->samples = days;
    return CY_OK;
}
