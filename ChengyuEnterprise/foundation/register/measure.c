#include "cy/measure.h"

enum dimension {
    NUMBER,
    MASS,
    VOLUME,
    DISTANCE
};

struct unit_ratio {
    int unit;
    int dimension;
    int32_t base;
    int32_t presentation;
};

static const struct unit_ratio unit_table[] = {
    { CY_EACH,       NUMBER,   1,    1 },
    { CY_BOX,        NUMBER,   1,    1 },
    { CY_CASE,       NUMBER,   1,    1 },
    { CY_GRAM,       MASS,     1,  100 },
    { CY_KILO,       MASS,  1000,    1 },
    { CY_JIN,        MASS,   500,    1 },
    { CY_MILLILITRE, VOLUME,   1,  100 },
    { CY_LITRE,      VOLUME,1000,    1 },
    { CY_CENTIMETRE, DISTANCE, 1,   10 },
    { CY_METRE,      DISTANCE,100,   1 }
};

static const struct unit_ratio *lookup(int unit)
{
    size_t index;
    for (index = 0; index < sizeof(unit_table) / sizeof(unit_table[0]); index++) {
        if (unit_table[index].unit == unit)
            return &unit_table[index];
    }
    return NULL;
}

static int64_t unit_size(const struct unit_ratio *unit, const cy_pack *pack)
{
    int64_t count = unit->base;
    if (unit->unit == CY_CASE)
        count *= pack->boxes_per_case;
    if (unit->unit == CY_CASE || unit->unit == CY_BOX)
        count *= pack->units_per_box;
    return count;
}

static int sellable_pack(const cy_pack *pack)
{
    return pack->units_per_box >= 1 && pack->boxes_per_case >= 1 &&
        pack->units_per_box <= 10000 && pack->boxes_per_case <= 10000;
}

cy_status cy_change_measure(
    int64_t raw, int source, int target, const cy_pack *pack, int64_t *value
)
{
    const struct unit_ratio *from;
    const struct unit_ratio *to;
    from = lookup(source);
    to = lookup(target);
    if (!from || !to || from->dimension != to->dimension)
        return CY_UNSUPPORTED;
    if (from->dimension == NUMBER && !sellable_pack(pack))
        return CY_BAD_ENTRY;
    if (raw < -9999999999LL || raw > 9999999999LL)
        return CY_BAD_ENTRY;

    *value = cy_mul_ratio(raw, unit_size(from, pack), unit_size(to, pack));
    return CY_OK;
}

cy_status cy_label_basis(
    cy_amount price, int sell_unit, int print_unit, const cy_pack *pack, cy_amount *value
)
{
    cy_status status;
    const struct unit_ratio *tag;

    tag = lookup(print_unit);
    if (!tag)
        return CY_UNSUPPORTED;

    status = cy_change_measure(price, print_unit, sell_unit, pack, value);
    if (status != CY_OK)
        return status;
    *value *= tag->presentation;
    return CY_OK;
}

cy_status cy_pack_breakdown(cy_quantity quantity, const cy_pack *pack, cy_pack_split *detail)
{
    int64_t units, boxes;

    if (!sellable_pack(pack) || quantity > 9999999999LL || quantity < -9999999999LL)
        return CY_BAD_ENTRY;
    units = quantity / CY_WHOLE;
    detail->fraction = (int32_t)(quantity % CY_WHOLE);
    detail->pieces = (int32_t)(units % pack->units_per_box);
    boxes = units / pack->units_per_box;
    detail->boxes = (int32_t)(boxes % pack->boxes_per_case);
    detail->cases = (int32_t)(boxes / pack->boxes_per_case);
    return CY_OK;
}

cy_status cy_pack_join(
    const cy_pack_split *detail, const cy_pack *pack, cy_quantity *quantity
)
{
    int64_t boxes;
    int64_t pieces;
    if (!sellable_pack(pack))
        return CY_BAD_ENTRY;
    if (detail->cases > 999999 || detail->cases < -999999)
        return CY_CAPACITY;
    if (detail->fraction <= -CY_WHOLE || detail->fraction >= CY_WHOLE)
        return CY_BAD_ENTRY;

    boxes = (int64_t)detail->cases * pack->boxes_per_case + detail->boxes;
    pieces = boxes * pack->units_per_box + detail->pieces;
    *quantity = pieces * CY_WHOLE + detail->fraction;
    return CY_OK;
}

cy_status cy_sell_increment(
    cy_quantity quantity, const cy_pack *pack, int allow_split, cy_quantity *minimum
)
{
    int64_t step;
    if (quantity < 0 || quantity > 9999999999LL || !sellable_pack(pack))
        return CY_BAD_ENTRY;

    step = pack->min_sale_milli;
    if (step < 1)
        step = CY_WHOLE;
    if (!allow_split && step < (int64_t)pack->units_per_box * CY_WHOLE)
        step = (int64_t)pack->units_per_box * CY_WHOLE;

    *minimum = ((quantity + step - 1) / step) * step;
    return CY_OK;
}
