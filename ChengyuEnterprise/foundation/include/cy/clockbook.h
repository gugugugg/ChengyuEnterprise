#ifndef CY_CLOCKBOOK_H
#define CY_CLOCKBOOK_H

#include "cy/base.h"

enum cy_time_policy {
    CY_HOLE_REJECT = 0,
    CY_HOLE_NEXT = 1,
    CY_HOLE_PREVIOUS = 2,
    CY_HOLE_SLIDE = 3
};

struct cy_offset_change {
    int64_t at;
    int32_t minutes;
};

struct cy_utc_date {
    int64_t utc;
    int64_t wall;
    int64_t adjusted;
    int32_t offset;
    int32_t period;
    int32_t fold;
    int32_t occurrences;
};

struct cy_wall_date {
    int64_t clock;
    int32_t fold;
    int32_t missing;
};

struct cy_date_plan {
    int32_t offset;
    int32_t cutover;
    int32_t boundary_fold;
    int32_t missing;
    int32_t late_margin;
};

struct cy_business_hours {
    int64_t date;
    int64_t starts;
    int64_t stops;
    int64_t seconds;
    int64_t upload_until;
    int32_t opening_offset;
    int32_t closing_offset;
};

CY_BEGIN
CY_API cy_status cy_from_utc(
    const struct cy_offset_change *changes, size_t count,
    int32_t initial, int64_t utc, struct cy_utc_date *result
);
CY_API cy_status cy_from_wall(
    const struct cy_offset_change *changes, size_t count,
    int32_t initial, const struct cy_wall_date *request,
    struct cy_utc_date *result
);
CY_API cy_status cy_trading_hours(
    const struct cy_offset_change *changes, size_t count, const struct cy_date_plan *plan,
    int64_t first, size_t days, struct cy_business_hours *out
);
CY_END
#endif
