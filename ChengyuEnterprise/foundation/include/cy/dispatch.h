#ifndef CY_DISPATCH_H
#define CY_DISPATCH_H

#include "cy/base.h"

enum cy_priority_level {
    CY_BACKGROUND = 1,
    CY_REGULAR = 5,
    CY_CHECKOUT = 9
};

enum cy_job_note {
    CY_JOB_ESCALATED = 1,
    CY_JOB_AGED = 2,
    CY_JOB_DEADLINE = 4,
    CY_JOB_RETRY = 8,
    CY_JOB_PAUSED = 16,
    CY_JOB_YIELDED = 32,
    CY_JOB_STORE_LIMIT = 64,
    CY_JOB_LANE_LIMIT = 128
};

struct cy_task_row {
    int64_t sequence;
    int64_t elapsed;
    int64_t remaining;
    int32_t priority;
    int32_t store;
    int32_t kind;
    int32_t retries;
    int32_t pausing;
    int32_t manual;
};

struct cy_rank_policy {
    int64_t seconds_per_level;
    int64_t due_soon;
    int32_t store_run;
    int32_t kind_run;
    int32_t retry_levels;
    int32_t maximum;
};

struct cy_task_rank {
    size_t index;
    int32_t priority;
    int32_t levels;
    int32_t flags;
    int32_t lane;
    int32_t position;
    int32_t selected;
};

struct cy_active_lane {
    int32_t store;
    int32_t kind;
    int32_t running;
    int32_t capacity;
};

CY_BEGIN

cy_status cy_dispatch_score(
    const struct cy_task_row *source,
    const struct cy_rank_policy *policy, struct cy_task_rank *rank
);
CY_API cy_status cy_task_order(
    const struct cy_task_row *rows, size_t count, const struct cy_rank_policy *policy,
    const struct cy_active_lane *lanes, size_t lane_count, struct cy_task_rank *result
);

CY_END
#endif
