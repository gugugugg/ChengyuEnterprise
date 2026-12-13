#ifndef CY_PRICEBOARD_H
#define CY_PRICEBOARD_H

#include "cy/base.h"

enum cy_key_outcome {
    CY_KEY_REQUESTED = 1,
    CY_KEY_RETAINED,
    CY_KEY_NEW,
    CY_KEY_MOVED,
    CY_KEY_NO_SPACE,
    CY_KEY_DUPLICATE,
    CY_KEY_OFFLINE,
    CY_KEY_LOCKED
};

struct cy_product_key {
    int32_t product;
    int32_t department;
    int32_t desired;
    int32_t current;
    int32_t locked;
    int32_t enabled;
    int32_t width;
    int32_t route;
    int64_t tickets;
};

struct cy_key_plan {
    int32_t first;
    int32_t last;
    int32_t page;
    int32_t row;
    int32_t column;
    int32_t result;
};

struct cy_panel {
    int32_t pages;
    int32_t rows;
    int32_t columns;
    int32_t first_key;
    int32_t preserve;
};

struct cy_panel_area {
    int32_t department;
    int32_t first;
    int32_t last;
};

CY_BEGIN
CY_API cy_status cy_panel_keys(
    const struct cy_panel *panel,
    const struct cy_panel_area *areas, size_t groups,
    const int32_t *reserved, size_t locks,
    const struct cy_product_key *products, size_t count,
    struct cy_key_plan *result
);

CY_API cy_status cy_short_code(
    const char *sku, const char *letters, int32_t digits,
    char *output, size_t capacity
);
CY_END
#endif
