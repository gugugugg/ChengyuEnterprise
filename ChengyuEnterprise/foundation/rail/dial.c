#include "cy/placard.h"
#include <string.h>

static uint8_t lettering_width(const sg_label *label)
{
    switch (label->face) {
        case SG_PAPER: return 19;
        case SG_SHELF: return 31;
        case SG_DOUBLE: return 39;
        default: return 0;
    }
}

static cy_amount selling_unit(const sg_label *label, cy_amount value)
{
    if (!value)
        return 0;
    switch (label->unit) {
        case SG_HUNDRED:
            return cy_mul_ratio(value, 100, CY_WHOLE);
        case SG_JIN:
            /* 双屏由秤头计算当地单位，纸签由商场计算。 */
            if (label->face != SG_PAPER)
                return cy_mul_ratio(value, 500, CY_WHOLE);
            return value;
        case SG_PACK:
            return cy_mul_ratio(value, label->package_milli, CY_WHOLE);
        default:
            return value;
    }
}

static uint8_t ink_selector(uint32_t palette, const sg_label *label)
{
    if (palette == 1)
        return 0;
    if (label->tint != 0)
        return label->tint;
    if (label->marks & SG_MEMBER)
        return 2;
    return (label->marks & SG_SPECIAL) ? 1 : 0;
}

static uint8_t use_offer(const sg_label *label, uint32_t day)
{
    if (!(label->marks & (SG_SPECIAL | SG_MEMBER)))
        return 0;
    if (label->first_day && label->first_day > day)
        return 0;
    if (label->last_day && label->last_day < day)
        return 0;
    return 1;
}

static void standard(const sg_label *source, sg_screen *out)
{
    out->amount = selling_unit(source, source->price);
    out->crossed = 0;
    if (source->marks & SG_PRIOR)
        out->crossed = selling_unit(source, source->reference);
    out->alternate = 0;
}

static void price_cut(const sg_label *source, sg_screen *out)
{
    out->amount = selling_unit(source, source->additional);
    out->crossed = selling_unit(source, source->price);
    if (source->face == SG_DOUBLE && (source->marks & SG_PRIOR))
        out->alternate = selling_unit(source, source->reference);
}

static void club_card(const sg_label *source, sg_screen *out)
{
    out->amount = selling_unit(source, source->price);
    out->alternate = selling_unit(source, source->additional);
    out->crossed = 0;
}

static void clear_sign(sg_screen *out)
{
    out->amount = 0;
    out->crossed = 0;
    out->alternate = 0;
    out->visible = 0;
    out->figure[0] = 0;
    out->other[0] = 0;
    out->legend[0] = 0;
    out->tail[0] = 0;
}

static void legend(const sg_label *source, sg_screen *out)
{
    size_t width = out->columns + 1;
    size_t tail = source->face == SG_PAPER ? 13U : sizeof(out->tail);
    sg_field(out->legend, width, source->title, sizeof(source->title));
    sg_field(out->tail, tail, source->tail, sizeof(source->tail));
}

int32_t sg_lettering(const sg_label *label, uint32_t day, uint32_t palette, sg_screen *out)
{
    memset(out, 0, sizeof(*out));
    out->item_number = label->item_number;
    out->printing = label->printing;
    out->day = day;
    out->address = label->address;
    out->marks = label->marks;
    out->unit = label->unit;
    out->columns = lettering_width(label);
    out->ink = ink_selector(palette, label);
    sg_field(out->money, sizeof(out->money), label->money, sizeof(label->money));
    sg_field(out->stock, sizeof(out->stock), label->stock, sizeof(label->stock));
    if (!out->columns)
        return CY_UNSUPPORTED;
    if (label->marks & SG_CLEAR) {
        clear_sign(out);
        return CY_OK;
    }
    out->visible = 1;
    legend(label, out);
    if (label->marks & SG_PAUSED) {
        strcpy(out->figure, "----");
        return CY_OK;
    }
    if (!use_offer(label, day))
        standard(label, out);
    else if (label->marks & SG_MEMBER)
        club_card(label, out);
    else
        price_cut(label, out);
    sg_write_number(out->figure, out->amount, label->decimals);
    if (out->alternate != 0)
        sg_write_number(out->other, out->alternate, label->decimals);
    else if (out->crossed != 0)
        sg_write_number(out->other, out->crossed, label->decimals);
    return CY_OK;
}

cy_status cy_sg_proof(const sg_label *label, uint32_t day, sg_screen *result)
{
    return sg_lettering(label, day, 0, result);
}

/* 盘签时按夹条清单核对，既有的同位不同面不应合并。 */
size_t cy_sg_positions(const sg_label *list, size_t count, uint32_t day, sg_record *result)
{
    size_t index;
    size_t current = 0;
    for (index = 0; index < count; index++) {
        const sg_label *source = list + index;
        sg_record *slot = result + current;
        if (source->marks & SG_CLEAR)
            continue;
        memset(slot, 0, sizeof(*slot));
        slot->input = (uint32_t)(index + 1);
        slot->outlet = source->address / 100U;
        slot->position = source->address % 100U;
        slot->print_id = source->printing;
        slot->address = source->address;
        slot->row = (uint16_t)(current + 1);
        slot->status = cy_sg_proof(source, day, &slot->image);
        ++current;
    }
    return current;
}
