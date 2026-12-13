#ifndef CY_PERFORMANCE_H
#define CY_PERFORMANCE_H

#include "cy/base.h"

struct cy_visit_line {
    int64_t basket;
    int64_t article;
    cy_quantity quantity;
    cy_amount net;
    cy_amount margin;
};

struct cy_visit_sample {
    size_t baskets;
    size_t distinct_items;
    size_t single;
    size_t shared;
    int64_t kinds;
    cy_quantity volume;
    cy_amount amount;
    cy_amount margin;
};

struct cy_visit_article {
    int64_t article;
    int64_t visits;
    int64_t alone;
    int64_t lines;
    cy_quantity quantity;
    cy_amount net;
    cy_amount margin;
    cy_amount basket_amount;
};

struct cy_visit_link {
    int64_t base;
    int64_t related;
    int64_t together;
    int64_t exposure;
    int64_t coverage;
    int64_t support_bp;
    int64_t confidence_bp;
    int64_t lift_bp;
    cy_amount basket_total;
    cy_amount related_total;
    cy_amount related_margin;
    cy_amount attached;
};

struct cy_trade_history {
    cy_quantity quantity;
    cy_amount net;
    cy_amount cost;
};

struct cy_trade_change {
    cy_amount old_price;
    cy_amount old_cost;
    cy_amount new_price;
    cy_amount new_cost;
    cy_amount opening;
    cy_amount closing;
    cy_amount movement;
    cy_amount volume;
    cy_amount price;
    cy_amount procurement;
    cy_amount added;
    cy_amount removed;
    cy_amount adjustment;
    cy_amount rounding;
    int32_t stage;
};

enum cy_assortment_state {
    CY_ASSORTMENT_KEPT = 1,
    CY_ASSORTMENT_NEW,
    CY_ASSORTMENT_WITHDRAWN,
    CY_ASSORTMENT_SETTLEMENT
};

CY_BEGIN
CY_API cy_status cy_visit_matrix(
    const struct cy_visit_line *lines, size_t count, int64_t minimum,
    struct cy_visit_sample *sample,
    struct cy_visit_article *items, size_t item_count,
    struct cy_visit_link *links, size_t link_capacity, size_t *link_count
);

CY_API cy_status cy_trade_change_batch(
    const struct cy_trade_history *prior,
    const struct cy_trade_history *current,
    size_t count,
    struct cy_trade_change *changes
);
CY_END
#endif
