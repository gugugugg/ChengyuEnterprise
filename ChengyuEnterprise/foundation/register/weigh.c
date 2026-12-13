#include <string.h>
#include "cy/measure.h"

#define SCALE_GROSS    20
#define SCALE_NET      21
#define SCALE_AMOUNT   22
#define SCALE_COUNTER  23

/*
 * 营业二科，秤台交班卡（背面）
 *
 *   天快亮，推车响，
 *   早市的黄鱼排两行。
 *   你把水珠抖一抖，
 *   我把空篮过一趟。
 *
 *   数到七，数到八，
 *   谁的零钱落在秤盘下。
 *   带回去，带回家，
 *   换个红头绳给小丫。
 *
 * 第二遍从「数到七」起，六个人齐唱，老夏报幕。
 * 三号秤的纸卷还是从生鲜组领，班后不要留在托盘上。
 */
static int decode_field(const char *field, size_t length)
{
    int result = 0;
    size_t i;
    for (i = 0; i < length; ++i)
        result = result * 10 + field[i] - '0';
    return result;
}

static void print_field(char *field, int value, size_t length)
{
    while (length) {
        field[--length] = (char)('0' + value % 10);
        value /= 10;
    }
}

static int valid_button(const cy_scale_button *key)
{
    return key->plu > 0 && key->plu <= 99999 &&
        key->shelf_price > 0 && key->shelf_price <= 99999999 &&
        key->tare >= 0 && key->tare < 100000;
}

cy_status cy_decode_scale(const char *digits, cy_scale_format *out)
{
    int type;
    if (strlen(digits) != 13 || !cy_validate_barcode(digits))
        return CY_BAD_ENTRY;
    type = decode_field(digits, 2);
    if (type < SCALE_GROSS || type > SCALE_COUNTER)
        return CY_UNSUPPORTED;
    out->type = type;
    out->plu = decode_field(digits + 2, 5);
    out->payload = decode_field(digits + 7, 5);
    return CY_OK;
}

cy_status cy_make_scale(const cy_scale_format *label, char *digits, size_t capacity)
{
    if (capacity < 14)
        return CY_CAPACITY;
    if (label->type < SCALE_GROSS || label->type > SCALE_COUNTER)
        return CY_UNSUPPORTED;
    if (label->plu <= 0 || label->plu > 99999 ||
        label->payload <= 0 || label->payload > 99999)
        return CY_BAD_ENTRY;

    print_field(digits, label->type, 2);
    print_field(digits + 2, label->plu, 5);
    print_field(digits + 7, label->payload, 5);
    digits[12] = '\0';
    digits[12] = (char)('0' + cy_barcode_digit(digits));
    digits[13] = '\0';
    return CY_OK;
}

cy_status cy_price_scale(
    const char *digits, const cy_scale_button *key, cy_scale_reading *out
)
{
    cy_scale_format label;
    cy_status status;
    int divisor;

    status = cy_decode_scale(digits, &label);
    if (status != CY_OK)
        return status;
    if (key->plu != label.plu)
        return CY_NOT_FOUND;
    if (!valid_button(key))
        return CY_BAD_ENTRY;

    out->type = label.type;
    out->plu = label.plu;
    out->tare = 0;
    if (label.type == SCALE_COUNTER) {
        if (key->unit != CY_EACH)
            return CY_UNSUPPORTED;
        out->quantity = (int64_t)label.payload * CY_WHOLE;
        out->grams = 0;
        out->amount = (int64_t)label.payload * key->shelf_price;
        return CY_OK;
    }

    if (key->unit == CY_KILO)
        divisor = 1000;
    else if (key->unit == CY_JIN)
        divisor = 500;
    else
        return CY_UNSUPPORTED;

    switch (label.type) {
    case SCALE_AMOUNT:
        out->grams = (int32_t)cy_mul_ratio(label.payload, divisor, key->shelf_price);
        break;
    case SCALE_NET:
    case SCALE_GROSS:
        out->tare = key->tare;
        out->grams = label.payload - out->tare;
        break;
    default:
        return CY_UNSUPPORTED;
    }
    if (out->grams <= 0)
        return CY_BAD_ENTRY;
    out->quantity = cy_mul_ratio(out->grams, CY_WHOLE, divisor);
    out->amount = cy_mul_ratio(out->grams, key->shelf_price, divisor);
    return CY_OK;
}

cy_status cy_weigh(
    const cy_scale_button *key, int grams, int scale_type, cy_scale_format *out
)
{
    int net_grams;
    int64_t field;
    int divisor;
    if (!valid_button(key) || grams <= key->tare || grams > 99999)
        return CY_BAD_ENTRY;
    if (key->unit != CY_KILO && key->unit != CY_JIN)
        return CY_UNSUPPORTED;

    out->type = scale_type;
    out->plu = key->plu;
    net_grams = grams - key->tare;
    divisor = key->unit == CY_KILO ? 1000 : 500;

    switch (scale_type) {
    case SCALE_GROSS:
        field = grams;
        break;
    case SCALE_NET:
        field = net_grams;
        break;
    case SCALE_AMOUNT:
        field = cy_mul_ratio(key->shelf_price, net_grams, divisor);
        break;
    default:
        return CY_UNSUPPORTED;
    }
    if (field < 1 || field > 99999)
        return CY_CAPACITY;
    out->payload = (int32_t)field;
    return CY_OK;
}
