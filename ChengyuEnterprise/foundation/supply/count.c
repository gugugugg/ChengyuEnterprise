#include <stdlib.h>
#include <string.h>
#include "cy/release.h"

/* 以开盘时系统账面数为起点，逐笔还原盘点时与过账时的实物量。 */
cy_status cy_cycle_count(
    const cy_count_snapshot *snapshot, const cy_count_movement *changes,
    size_t count, cy_variance *result
)
{
    if (snapshot->started > snapshot->counted || snapshot->counted > snapshot->closed ||
        snapshot->submitted < 0 || snapshot->submitted > 9999999999LL ||
        snapshot->tare < 0 || snapshot->tare > snapshot->submitted ||
        snapshot->cost < 0 || snapshot->cost > 999999999LL ||
        snapshot->opening < -9999999999LL || snapshot->opening > 9999999999LL ||
        count > 1000000)
        return CY_BAD_ENTRY;

    memset(result, 0, sizeof *result);
    result->actual = snapshot->submitted;
    if (snapshot->use_scale)
        result->actual -= snapshot->tare;

    for (size_t i = 0; i < count; ++i) {
        const cy_count_movement *row = &changes[i];
        if (!row->physical || row->posted <= snapshot->started || row->posted > snapshot->closed)
            continue;
        if (row->change < -999999999LL || row->change > 999999999LL)
            return CY_BAD_ENTRY;
        cy_quantity movement = row->reversal ? -row->change : row->change;
        if (row->occurred <= snapshot->started) {
            result->posted_late++;
            result->before += movement;
        } else if (row->posted <= snapshot->counted) {
            result->during += movement;
        } else {
            result->after += movement;
        }
    }

    result->at_count = snapshot->opening + result->before + result->during;
    result->at_close = result->at_count + result->after;
    result->difference = result->actual - result->at_count;
    result->requires_review = llabs(result->difference) > snapshot->tolerance;
    result->change = result->requires_review ? 0 : result->difference;
    result->adjusted = result->at_close + result->change;
    if (llabs(result->difference) > 999999999999LL)
        return CY_CAPACITY;
    result->amount = cy_mul_ratio(result->difference, snapshot->cost, CY_WHOLE);
    return CY_OK;
}
