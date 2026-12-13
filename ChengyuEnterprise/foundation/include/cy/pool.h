#ifndef CY_POOL_H
#define CY_POOL_H

#include "cy/dispatch.h"

enum cy_work_step {
    CY_TASK_WAITING,
    CY_TASK_CLAIMED,
    CY_TASK_SUCCESS,
    CY_TASK_RECOVERABLE,
    CY_TASK_FAILED,
    CY_TASK_SKIPPED,
    CY_TASK_DEPENDENCY,
    CY_TASK_NO_DEVICE,
    CY_TASK_WITHDRAWN,
    CY_TASK_HELD
};

enum cy_work_flag {
    CY_QUIET = 1,
    CY_REQUIRES_PREVIOUS = 2,
    CY_PINNED = 4,
    CY_SHARE_STATION = 8
};

struct cy_operator {
    int32_t store;
    int32_t desk;
    int32_t clerk;
    int32_t department;
    int32_t shift;
    int32_t window;
    int32_t language;
    int32_t account;
};

struct cy_work_item {
    struct cy_task_row rank;
    struct cy_operator owner;
    int32_t device;
    int32_t channel;
    int32_t flags;
    int32_t withdrawn;
    int32_t predecessor;
    int32_t attempts;
    int32_t callback;
    int32_t station;
};

struct cy_assignment {
    struct cy_operator owner;
    int32_t index;
    int32_t worker;
    int32_t attempt;
    int32_t dispatch;
    int32_t priority;
    int32_t device;
    int32_t channel;
    int32_t callback;
    int64_t handle;
};

struct cy_work_result {
    struct cy_operator owner;
    int32_t worker;
    int32_t state;
    int32_t status;
    int32_t attempts;
    int32_t dispatch;
    int32_t completed;
    int32_t priority;
    int32_t flags;
    int32_t callback;
    int32_t previous;
    int64_t elapsed_us;
    int64_t handle;
};

struct cy_machine {
    int32_t id;
    int32_t capacity;
    int32_t online;
    int32_t assigned;
};

struct cy_pool_options {
    int32_t workers;
    int32_t default_capacity;
    struct cy_rank_policy order;
};

struct cy_pool_metrics {
    int32_t workers;
    int32_t ready;
    int32_t success;
    int32_t skipped;
    int32_t failure;
    int32_t postponed;
    int32_t peak;
    int32_t devices;
    int64_t elapsed_us;
};

typedef cy_status (*cy_work_handler)(void *target, const struct cy_assignment *item);

CY_BEGIN

void cy_pool_begin(int32_t worker);
void cy_pool_switch(const struct cy_operator *owner, struct cy_operator *current);
void cy_pool_end(void);

CY_API cy_status cy_run_group(
    const struct cy_work_item *jobs, size_t count,
    const struct cy_machine *machines, size_t size,
    const struct cy_pool_options *settings, cy_work_handler process, void *target,
    struct cy_work_result *results, struct cy_pool_metrics *metrics
);

CY_END
#endif
