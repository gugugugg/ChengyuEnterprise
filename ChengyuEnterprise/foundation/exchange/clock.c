#include "cy/clockbook.h"

#include <limits.h>

enum chronometry {
    PER_MINUTE = 60,
    PER_DAY = 86400
};

struct table {
    const struct cy_offset_change *changes;
    size_t count;
    int32_t initial;
};

static int32_t offset(const struct table *table, size_t position)
{
    return position == 0 ? table->initial : table->changes[position - 1].minutes;
}

static int64_t delta(const struct table *table, size_t position)
{
    return (int64_t)offset(table, position) * PER_MINUTE;
}

static int store_instant(__int128 value, int64_t *to)
{
    if (value < INT64_MIN || value > INT64_MAX)
        return 0;
    *to = (int64_t)value;
    return 1;
}

static size_t find_period(const struct table *table, int64_t utc)
{
    size_t first = 0;
    size_t end = table->count;
    while (first < end) {
        const size_t mid = first + (end - first) / 2;
        if (table->changes[mid].at <= utc)
            first = mid + 1;
        else
            end = mid;
    }
    return first;
}

static int contains(const struct table *table, size_t period, int64_t utc)
{
    if (period && utc < table->changes[period - 1].at)
        return 0;
    if (period < table->count && utc >= table->changes[period].at)
        return 0;
    return 1;
}

static int occurrence(
    const struct table *table, size_t period, int64_t wall, int64_t *candidate
)
{
    if (!store_instant((__int128)wall - delta(table, period), candidate))
        return 0;
    return contains(table, period, *candidate);
}

static cy_status materialize(
    const struct table *table, int64_t utc, struct cy_utc_date *result
)
{
    const size_t index = find_period(table, utc);
    struct cy_utc_date view = {0};
    view.utc = utc;
    view.period = (int32_t)index;
    view.offset = offset(table, index);
    if (!store_instant((__int128)utc + delta(table, index), &view.wall))
        return CY_CAPACITY;
    view.occurrences = 1;
    int64_t alternate;
    if (index && occurrence(table, index - 1, view.wall, &alternate)) {
        view.fold = 1;
        ++view.occurrences;
    }
    if (index < table->count && occurrence(table, index + 1, view.wall, &alternate))
        ++view.occurrences;
    *result = view;
    return CY_OK;
}

static cy_status adjust_missing(
    const struct table *table, const struct cy_wall_date *request,
    struct cy_utc_date *result
)
{
    if (request->missing == CY_HOLE_REJECT)
        return CY_NOT_FOUND;
    for (size_t i = 0; i < table->count; ++i) {
        const int64_t transition = table->changes[i].at;
        const int64_t before = delta(table, i);
        const int64_t after = delta(table, i + 1);
        if (after <= before)
            continue;
        const __int128 wall = request->clock;
        const __int128 begins = (__int128)transition + before;
        const __int128 ends = (__int128)transition + after;
        if (wall < begins || wall >= ends)
            continue;
        int64_t utc;
        switch (request->missing) {
        case CY_HOLE_NEXT:
            utc = transition;
            break;
        case CY_HOLE_PREVIOUS:
            if (transition == INT64_MIN)
                return CY_CAPACITY;
            utc = transition - 1;
            break;
        case CY_HOLE_SLIDE:
            if (!store_instant(wall - before, &utc))
                return CY_CAPACITY;
            break;
        default:
            return CY_BAD_ENTRY;
        }
        const cy_status rc = materialize(table, utc, result);
        if (rc == CY_OK) {
            if (!store_instant((__int128)result->wall - request->clock, &result->adjusted))
                return CY_CAPACITY;
            result->occurrences = 0;
        }
        return rc;
    }
    return CY_NOT_FOUND;
}

static cy_status resolve(
    const struct table *table, const struct cy_wall_date *request, struct cy_utc_date *result
)
{
    int64_t selected = 0;
    int32_t matched = 0;
    for (size_t i = 0; i <= table->count; ++i) {
        int64_t utc;
        if (occurrence(table, i, request->clock, &utc)) {
            if (matched == 0 || request->fold)
                selected = utc;
            ++matched;
        }
    }
    if (!matched)
        return adjust_missing(table, request, result);
    return materialize(table, selected, result);
}

cy_status cy_from_utc(
    const struct cy_offset_change *changes, size_t count,
    int32_t initial, int64_t utc, struct cy_utc_date *result
)
{
    if (count >= INT32_MAX)
        return CY_CAPACITY;
    const struct table table = {changes, count, initial};
    return materialize(&table, utc, result);
}

cy_status cy_from_wall(
    const struct cy_offset_change *changes, size_t count,
    int32_t initial, const struct cy_wall_date *request, struct cy_utc_date *result
)
{
    if (count >= INT32_MAX)
        return CY_CAPACITY;
    const struct table table = {changes, count, initial};
    return resolve(&table, request, result);
}

cy_status cy_trading_hours(
    const struct cy_offset_change *changes, size_t count,
    const struct cy_date_plan *plan, int64_t first, size_t days,
    struct cy_business_hours *out
)
{
    if (count >= INT32_MAX)
        return CY_CAPACITY;
    if (plan->cutover < 0 || plan->cutover >= PER_DAY)
        return CY_BAD_ENTRY;
    const struct table table = {changes, count, plan->offset};
    const int64_t opening = plan->cutover;
    struct cy_wall_date requested = {0, plan->boundary_fold, plan->missing};
    struct cy_utc_date begin;
    if (!store_instant((__int128)first + opening, &requested.clock))
        return CY_CAPACITY;
    cy_status rc = resolve(&table, &requested, &begin);
    if (rc != CY_OK)
        return rc;

    for (size_t i = 0; i < days; ++i) {
        struct cy_utc_date end;
        struct cy_business_hours *current = &out[i];
        current->date = requested.clock - opening;
        if (!store_instant((__int128)requested.clock + PER_DAY, &requested.clock))
            return CY_CAPACITY;
        rc = resolve(&table, &requested, &end);
        if (rc != CY_OK)
            return rc;
        current->starts = begin.utc;
        current->stops = end.utc;
        current->seconds = end.utc - begin.utc;
        current->opening_offset = begin.offset;
        current->closing_offset = end.offset;
        if (!store_instant((__int128)end.utc + plan->late_margin, &current->upload_until))
            return CY_CAPACITY;
        begin = end;
    }
    return CY_OK;
}
