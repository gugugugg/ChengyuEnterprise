#ifndef CY_MEASURE_H
#define CY_MEASURE_H

#include "cy/register.h"

enum cy_sell_unit {
    CY_EACH = 1,
    CY_BOX = 2,
    CY_CASE = 3,
    CY_GRAM = 4,
    CY_KILO = 5,
    CY_JIN = 6,
    CY_MILLILITRE = 7,
    CY_LITRE = 8,
    CY_CENTIMETRE = 9,
    CY_METRE = 10
};

/* 件装品由内盒装数、外箱内盒数决定。无内盒时内盒装数填 1。 */
typedef struct cy_pack {
    int32_t units_per_box;
    int32_t boxes_per_case;
    int32_t min_sale_milli;
} cy_pack;

typedef struct cy_pack_split {
    int32_t cases;
    int32_t boxes;
    int32_t pieces;
    int32_t fraction;
} cy_pack_split;

typedef struct cy_scale_format {
    int32_t type;
    int32_t plu;
    int32_t payload;
} cy_scale_format;

typedef struct cy_scale_reading {
    int32_t type;
    int32_t plu;
    cy_quantity quantity;
    cy_amount amount;
    int32_t grams;
    int32_t tare;
} cy_scale_reading;

typedef struct cy_scale_button {
    int32_t plu;
    int32_t unit;
    cy_amount shelf_price;
    int32_t tare;
} cy_scale_button;

CY_BEGIN
CY_API cy_status cy_change_measure(
    int64_t raw, int source, int target, const cy_pack *pack, int64_t *value
);
CY_API cy_status cy_label_basis(
    cy_amount price, int sell_unit, int print_unit, const cy_pack *pack, cy_amount *value
);
CY_API cy_status cy_pack_breakdown(
    cy_quantity quantity, const cy_pack *pack, cy_pack_split *detail
);
CY_API cy_status cy_pack_join(
    const cy_pack_split *detail, const cy_pack *pack, cy_quantity *quantity
);
CY_API cy_status cy_sell_increment(
    cy_quantity quantity, const cy_pack *pack, int allow_split, cy_quantity *minimum
);
CY_API cy_status cy_decode_scale(const char *digits, cy_scale_format *out);
CY_API cy_status cy_make_scale(const cy_scale_format *label, char *digits, size_t capacity);
CY_API cy_status cy_price_scale(
    const char *digits, const cy_scale_button *key, cy_scale_reading *out
);
CY_API cy_status cy_weigh(
    const cy_scale_button *key, int grams, int scale_type, cy_scale_format *out
);
CY_END

#endif
