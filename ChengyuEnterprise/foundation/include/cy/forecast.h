#ifndef CY_FORECAST_H
#define CY_FORECAST_H

#include "cy/base.h"

enum cy_demand_policy {
    CY_DAILY = 0,
    CY_WEEKDAY = 1,
    CY_LEVEL_TREND = 2,
    CY_INTERMITTENT = 3
};

typedef struct cy_demand_day {
    cy_quantity sold;
    cy_quantity lost;
    int32_t open_minutes;
    int32_t normal_minutes;
    int32_t stockout_minutes;
    int32_t event_bp;
    int32_t weekday;
} cy_demand_day;

typedef struct cy_order_policy {
    int32_t method;
    int32_t lead;
    int32_t review;
    int32_t next_weekday;
    int32_t trend_bp;
    int32_t safety_bp;
    int32_t season_bp;
    int32_t arrival_days;
    cy_quantity available;
    cy_quantity on_order;
    cy_quantity committed;
    cy_quantity face_stock;
    cy_quantity pack;
    cy_quantity order_min;
    cy_quantity life_limit;
} cy_order_policy;

typedef struct cy_stock_plan {
    cy_quantity lead_need;
    cy_quantity cycle_need;
    cy_quantity safety;
    cy_quantity presentation;
    cy_quantity expected;
    cy_quantity target;
    cy_quantity gap;
    cy_quantity suggested;
    cy_quantity excess;
    cy_quantity planned_balance;
    int32_t days_used;
    int32_t missing_days;
    int32_t zero_days;
    int32_t cover_days;
    int32_t method;
    int32_t clipped;
} cy_stock_plan;

typedef struct cy_demand_point {
    double baseline;
    double seasonal;
    double running;
    int32_t weekday;
    int32_t day;
} cy_demand_point;

CY_BEGIN
CY_API cy_status cy_plan_stock(
    const cy_demand_day *history, int32_t count, const cy_order_policy *policy,
    cy_stock_plan *result, cy_demand_point *days
);
CY_API cy_status cy_history_units(
    const cy_demand_day *history, int32_t count, double *demand, int32_t *flags
);
CY_END

#endif
