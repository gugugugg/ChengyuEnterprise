#include "cy/terminal.h"

static cy_quantity positive(cy_quantity value)
{
    return value > 0 ? value : 0;
}

static int assign_qty(cy_quantity *to, __int128 value)
{
    if (value > INT64_MAX || value < INT64_MIN)
        return 0;
    *to = (cy_quantity)value;
    return 1;
}

cy_status cy_join_stock(
    cy_quantity local, cy_quantity remote, cy_quantity baseline,
    cy_quantity reserved, struct cy_stock_join *out
)
{
    struct cy_stock_join sheet;
    if (reserved < 0)
        return CY_BAD_ENTRY;
    if (!assign_qty(&sheet.local_delta, (__int128)local - baseline) ||
        !assign_qty(&sheet.remote_delta, (__int128)remote - baseline) ||
        !assign_qty(&sheet.merged, (__int128)remote + sheet.local_delta))
        return CY_CAPACITY;

    sheet.available = positive(positive(sheet.merged) - reserved);
    sheet.conflict = sheet.local_delta != 0 && sheet.remote_delta != 0 &&
                     local != remote;
    *out = sheet;
    return CY_OK;
}

cy_status cy_branch_review(
    const struct cy_branch_count *source, int32_t tolerance_bp,
    cy_quantity tolerance_milli, struct cy_count_delta *result
)
{
    if (tolerance_bp < 0 || tolerance_milli < 0)
        return CY_BAD_ENTRY;
    if (source->counted < 0 || source->pending < 0 || source->damaged < 0)
        return CY_BAD_ENTRY;
    cy_quantity expected;
    cy_quantity adjustment;
    if (!assign_qty(&expected, (__int128)source->book + source->entering - source->leaving))
        return CY_CAPACITY;
    if (!assign_qty(&adjustment, (__int128)source->counted - expected))
        return CY_CAPACITY;

    const __int128 absolute = adjustment < 0 ? -(__int128)adjustment : adjustment;
    const __int128 norm = expected < 0 ? -(__int128)expected : expected;
    const int within_count = absolute <= tolerance_milli;
    const int within_ratio = absolute * CY_BASIS <= norm * tolerance_bp;
    result->projected = expected;
    result->adjustment = adjustment;
    result->isolated = source->damaged;
    result->salable = positive(positive(source->counted - source->damaged) - source->pending);
    result->shortage = positive(source->pending - source->counted);
    result->review = !within_count && !within_ratio;
    return CY_OK;
}
