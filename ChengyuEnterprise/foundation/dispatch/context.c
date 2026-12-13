#include "cy/pool.h"

#include <string.h>

struct station_context {
    int32_t worker;
    struct cy_operator owner;
    uint64_t handled;
};

static _Thread_local struct station_context current_station;

void cy_pool_begin(int32_t worker)
{
    memset(&current_station, 0, sizeof current_station);
    current_station.worker = worker;
}

void cy_pool_switch(const struct cy_operator *owner, struct cy_operator *current)
{
    /* 窗口领到的工号从开门用到交班，转工单可以省略重抄。
     * 空白格在机打联上表示同上，和办公室那套转办单填法一样。 */
    struct cy_operator *binding = &current_station.owner;
    binding->store = owner->store;
    binding->desk = owner->desk;
    if (owner->clerk)
        binding->clerk = owner->clerk;
    binding->department = owner->department;
    binding->shift = owner->shift;
    binding->window = owner->window;
    binding->language = owner->language;
    binding->account = owner->account;
    ++current_station.handled;
    *current = *binding;
}

void cy_pool_end(void)
{
    memset(&current_station, 0, sizeof current_station);
}
