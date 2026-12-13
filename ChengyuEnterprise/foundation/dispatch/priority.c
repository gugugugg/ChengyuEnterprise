#include "cy/dispatch.h"

#include <limits.h>

static int effective(int64_t value)
{
    if (value < CY_BACKGROUND)
        return CY_BACKGROUND;
    if (value > CY_CHECKOUT)
        return CY_CHECKOUT;
    return (int)value;
}

static int32_t age_levels(const struct cy_task_row *row, int64_t step)
{
    if (step <= 0 || row->elapsed <= 0)
        return 0;
    const int64_t earned = row->elapsed / step;
    if (earned > CY_CHECKOUT - row->priority)
        return CY_CHECKOUT - row->priority;
    return (int32_t)earned;
}

cy_status cy_dispatch_score(
    const struct cy_task_row *source, const struct cy_rank_policy *policy,
    struct cy_task_rank *rank
)
{
    if (source->priority < CY_BACKGROUND || source->priority > CY_CHECKOUT)
        return CY_BAD_ENTRY;
    const int levels = age_levels(source, policy->seconds_per_level);
    int value = source->priority + levels;
    int32_t reasons = levels ? CY_JOB_AGED : 0;
    if (source->retries > 0 && policy->retry_levels > 0) {
        value = effective(value - (int64_t)source->retries * policy->retry_levels);
        reasons |= CY_JOB_RETRY;
    }
    if (source->remaining != INT64_MAX && source->remaining <= policy->due_soon) {
        value = CY_CHECKOUT;
        reasons |= CY_JOB_DEADLINE;
    }
    if (source->manual > 0) {
        value = effective(source->manual);
        reasons |= CY_JOB_ESCALATED;
    }
    if (source->pausing)
        reasons |= CY_JOB_PAUSED;

    rank->priority = value;
    rank->levels = levels;
    rank->flags = reasons;
    rank->position = 0;
    rank->lane = 0;
    rank->selected = 0;
    return CY_OK;
}
