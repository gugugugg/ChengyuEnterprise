#include <math.h>
#include <string.h>
#include "cy/forecast.h"

/* Forecasting sheet routines exported by the purchasing office. */
extern void cymean_(int *, double *, int *, double *, double *);
extern void cyweek_(int *, double *, int *, int *, double *, double *);
extern void cyrare_(int *, double *, int *, double *, double *);
extern void cytrend_(int *, double *, int *, double *, double *, double *);
extern void cydraw_(int *, int *, double *, double *, double *, double *);

#define HISTORY_DAYS 1098
#define ORDER_DAYS 366

static int whole_day(const cy_demand_day *day)
{
    return day->open_minutes > 0 && day->normal_minutes > 0;
}

cy_status cy_history_units(
    const cy_demand_day *history, int32_t count, double *demand, int32_t *flags
)
{
    for (int i = 0; i < count; i++) {
        const cy_demand_day *at = history + i;
        if (at->weekday < 0 || at->weekday > 6)
            return CY_BAD_ENTRY;
        if (at->sold < 0 || at->lost < 0 || at->sold > 99999999LL || at->lost > 99999999LL)
            return CY_BAD_ENTRY;
        if (at->open_minutes > 1440 || at->normal_minutes > 1440 ||
            at->stockout_minutes < 0 || at->stockout_minutes > at->open_minutes)
            return CY_BAD_ENTRY;
        if (at->event_bp < 100 || at->event_bp > 1000000)
            return CY_BAD_ENTRY;
        demand[i] = 0.0;
        flags[i] = 0;
        if (!whole_day(at))
            continue;

        int traded = at->open_minutes - at->stockout_minutes;
        double daily;
        if (at->lost || traded == at->open_minutes) {
            daily = (double)(at->sold + at->lost) * at->normal_minutes / at->open_minutes;
        } else if (traded > 0) {
            daily = (double)at->sold * at->normal_minutes / traded;
        } else {
            continue;
        }

        demand[i] = daily * CY_BASIS / at->event_bp;
        flags[i] = 1;
    }
    return CY_OK;
}

static cy_status valid_policy(const cy_order_policy *plan)
{
    if (plan->method < CY_DAILY || plan->method > CY_INTERMITTENT)
        return CY_UNSUPPORTED;
    if (plan->lead < 0 || plan->lead > ORDER_DAYS ||
        plan->review < 0 || plan->review > ORDER_DAYS ||
        plan->lead + plan->review > ORDER_DAYS)
        return CY_BAD_ENTRY;
    if (plan->next_weekday < 0 || plan->next_weekday > 6)
        return CY_BAD_ENTRY;
    if (plan->season_bp < 0 || plan->season_bp > CY_BASIS * 8 ||
        plan->safety_bp < 0 || plan->safety_bp > CY_BASIS * 5 ||
        plan->trend_bp < 0 || plan->trend_bp > CY_BASIS)
        return CY_BAD_ENTRY;
    if (plan->pack <= 0 || plan->order_min < 0 || plan->arrival_days < 0)
        return CY_BAD_ENTRY;
    if (plan->available < -99999999999LL || plan->available > 99999999999LL ||
        plan->on_order < 0 || plan->on_order > 99999999999LL ||
        plan->committed < 0 || plan->committed > 99999999999LL ||
        plan->face_stock < 0 || plan->face_stock > 99999999999LL ||
        plan->order_min > 99999999999LL || plan->pack > 99999999999LL)
        return CY_BAD_ENTRY;
    return CY_OK;
}

static void summarize(
    const double *prediction, int horizon, const cy_order_policy *policy,
    cy_stock_plan *plan, cy_demand_point *sheet
)
{
    double total = 0.0;
    int64_t pending = policy->available - policy->committed;
    plan->cover_days = horizon;
    for (int i = 0; i < horizon; i++) {
        cy_demand_point *point = sheet + i;
        point->day = i + 1;
        point->weekday = (policy->next_weekday + i) % 7;
        point->baseline = prediction[i];
        point->seasonal = prediction[i] * policy->season_bp / CY_BASIS;
        total += point->seasonal;
        point->running = total;

        if (i + 1 == policy->lead)
            plan->lead_need = (int64_t)llround(total);
        if (i == policy->arrival_days)
            pending += policy->on_order;
        if (total > (double)pending && plan->cover_days == horizon)
            plan->cover_days = i;
    }
    plan->cycle_need = (int64_t)llround(total) - plan->lead_need;
    plan->target = plan->lead_need + plan->cycle_need + plan->safety;
    if (plan->target < policy->face_stock) {
        plan->presentation = policy->face_stock - plan->target;
        plan->target = policy->face_stock;
    }
}

static int64_t packed_quantity(int64_t shortage, const cy_order_policy *policy)
{
    if (shortage <= 0)
        return 0;
    int64_t requested = shortage > policy->order_min ? shortage : policy->order_min;
    return ((requested + policy->pack - 1) / policy->pack) * policy->pack;
}

cy_status cy_plan_stock(
    const cy_demand_day *history, int32_t count, const cy_order_policy *policy,
    cy_stock_plan *result, cy_demand_point *days
)
{
    cy_status status = valid_policy(policy);
    if (status != CY_OK)
        return status;
    if (count < 0 || count > HISTORY_DAYS)
        return CY_CAPACITY;
    memset(result, 0, sizeof *result);
    result->method = policy->method;

    double demand[HISTORY_DAYS];
    int32_t used[HISTORY_DAYS];
    int32_t weekday[HISTORY_DAYS];
    status = cy_history_units(history, count, demand, used);
    if (status != CY_OK)
        return status;

    for (int i = 0; i < count; i++) {
        weekday[i] = history[i].weekday;
        if (used[i]) {
            result->days_used++;
            if (demand[i] == 0.0)
                result->zero_days++;
        } else {
            result->missing_days++;
        }
    }

    int first = policy->next_weekday;
    int horizon = policy->lead + policy->review;
    double curve[ORDER_DAYS];
    double weights[7] = {1, 1, 1, 1, 1, 1, 1};
    double mean, sigma, slope = 0.0;
    double alpha = (double)policy->trend_bp / CY_BASIS;

    cymean_(&count, demand, used, &mean, &sigma);
    switch (policy->method) {
    case CY_WEEKDAY:
        cyweek_(&count, demand, used, weekday, &mean, weights);
        break;
    case CY_LEVEL_TREND:
        cytrend_(&count, demand, used, &alpha, &mean, &slope);
        break;
    case CY_INTERMITTENT:
        cyrare_(&count, demand, used, &alpha, &mean);
        break;
    }
    cydraw_(&horizon, &first, &mean, &slope, weights, curve);
    result->safety = (int64_t)ceil(sigma * sqrt(policy->lead) * policy->safety_bp / CY_BASIS);
    summarize(curve, horizon, policy, result, days);

    result->expected = policy->available - policy->committed;
    if (policy->arrival_days <= horizon)
        result->expected += policy->on_order;

    result->gap = result->target - result->expected;
    result->suggested = packed_quantity(result->gap, policy);
    if (policy->life_limit > 0 && result->suggested > policy->life_limit) {
        result->suggested = (policy->life_limit / policy->pack) * policy->pack;
        result->clipped = 1;
    }

    result->planned_balance = result->expected + result->suggested -
        result->lead_need - result->cycle_need;
    result->excess = result->suggested - (result->gap > 0 ? result->gap : 0);
    return CY_OK;
}
