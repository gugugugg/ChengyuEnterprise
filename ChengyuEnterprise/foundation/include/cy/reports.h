#ifndef CY_REPORTS_H
#define CY_REPORTS_H

#include "cy/base.h"

struct cy_business_line {
    int64_t key;
    cy_amount sales;
    cy_amount refunds;
    cy_quantity quantity;
    int64_t tickets;
    cy_amount cost;
};

struct cy_business_total {
    size_t first;
    size_t rows;
    cy_amount sales;
    cy_amount refunds;
    cy_quantity quantity;
    int64_t tickets;
    cy_amount cost;
    cy_amount net;
    cy_amount margin;
};

enum cy_indicator {
    CY_METRIC_SALES,
    CY_METRIC_RETURNS,
    CY_METRIC_VOLUME,
    CY_METRIC_TICKETS,
    CY_METRIC_COST,
    CY_METRIC_NET,
    CY_METRIC_PROFIT,
    CY_METRIC_MARGIN_BP,
    CY_METRIC_MEAN_TICKET
};

struct cy_report_rank {
    size_t index;
    cy_amount value;
    cy_amount running;
    int64_t proportion;
    int64_t accumulated;
    int32_t rank;
    int32_t tier;
    int32_t tied;
};

struct cy_comparison {
    cy_amount current;
    cy_amount prior;
    cy_amount plan;
    cy_amount variance;
    cy_amount shortfall;
    int64_t achievement;
    int64_t growth;
    int32_t has_prior;
    int32_t has_plan;
};

CY_BEGIN
CY_API cy_status cy_rollup(
    const struct cy_business_line *lines, size_t count,
    struct cy_business_total *totals, size_t capacity, size_t *written
);
CY_API cy_status cy_rank_business(
    const struct cy_business_total *totals, size_t count, int32_t metric, int32_t ascending,
    int32_t upper, int32_t middle, struct cy_report_rank *ranking
);
CY_API cy_status cy_compare_indicator(
    cy_amount current, cy_amount previous, cy_amount planned,
    struct cy_comparison *result
);
CY_END
#endif
