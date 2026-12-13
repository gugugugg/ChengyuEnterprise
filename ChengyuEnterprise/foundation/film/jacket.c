#include "cy/folio.h"
#include <string.h>

/*
 * 卷标头一行占满八个十六字节字组。柜员手里的回单只写卷号与序号。
 * 柜组、主键与参照号向右补空格，大写店号在带头与卡片上各保留一份。
 */
static const unsigned char series[] = { 'S', 'R', 'J', 'I', 'W', 'C' };

static int accepted(unsigned char code)
{
    size_t i;
    for (i = 0; i < sizeof(series); ++i)
        if (code == series[i])
            return 1;
    return 0;
}

static void place_short(uint8_t *p, uint32_t value)
{
    p[0] = (uint8_t)value;
    p[1] = (uint8_t)(value >> 8);
}

static uint16_t take_short(const uint8_t *p)
{
    return (uint16_t)((p[1] << 8) | p[0]);
}

static void place_long(uint8_t *p, uint32_t value)
{
    place_short(p, value);
    place_short(p + 2, value >> 16);
}

static uint32_t take_long(const uint8_t *p)
{
    return ((uint32_t)take_short(p + 2) << 16) | take_short(p);
}

uint16_t cy_film_clock(uint32_t second)
{
    unsigned int h, m, s;
    h = second / 3600;
    m = second / 60 % 60;
    s = second % 60;
    return (uint16_t)((h << 11) | (m << 5) | (s / 2));
}

uint32_t cy_film_second(uint16_t clock)
{
    return (clock >> 11) * 3600u + ((clock >> 5) & 63) * 60u + (clock & 31) * 2u;
}

static uint8_t pair_of(uint32_t n)
{
    return (uint8_t)(((n / 10 % 10) << 4) | (n % 10));
}

static int read_pair(unsigned char pair)
{
    int upper, lower;
    upper = (pair >> 4) & 15;
    lower = pair & 15;
    if (upper > 9 || lower > 9)
        return -1;
    return upper * 10 + lower;
}

static void place_day(uint8_t *p, uint32_t day)
{
    p[0] = pair_of(day / 1000000u);
    p[1] = pair_of(day / 10000u);
    p[2] = pair_of(day / 100u);
    p[3] = pair_of(day);
}

static uint32_t take_day(const uint8_t *p)
{
    uint32_t day = 0;
    size_t i;
    for (i = 0; i < 4; ++i) {
        int d = read_pair(p[i]);
        if (d < 0)
            return 0;
        day = day * 100u + (unsigned int)d;
    }
    return day;
}

/* 带机上的压缩十进制字段，最右半字节给出符号。 */
static int encode_amount(uint8_t *p, size_t width, int64_t value)
{
    uint64_t magnitude = value < 0 ? 0u - (uint64_t)value : (uint64_t)value;
    p[--width] = (uint8_t)(((magnitude % 10u) << 4) | (value < 0 ? 13u : 12u));
    magnitude /= 10u;
    while (width > 0) {
        p[--width] = pair_of((uint32_t)(magnitude % 100u));
        magnitude /= 100u;
    }
    return magnitude == 0;
}

static int decode_amount(const uint8_t *p, size_t width, int64_t *value)
{
    size_t i;
    int64_t amount = 0;
    int d, sign;
    for (i = 0; i + 1 < width; ++i) {
        d = read_pair(p[i]);
        if (d < 0)
            return 0;
        amount = amount * 100 + d;
    }
    d = p[i] >> 4;
    sign = p[i] & 15;
    if (d > 9 || (sign != 12 && sign != 13 && sign != 15))
        return 0;
    amount = amount * 10 + d;
    *value = sign == 13 ? -amount : amount;
    return 1;
}

static void put_string(uint8_t *p, size_t size, const char *src)
{
    size_t i;
    for (i = 0; i < size && src[i]; ++i)
        p[i] = (unsigned char)src[i];
    while (i < size)
        p[i++] = ' ';
}

static void get_string(char *dst, const uint8_t *p, size_t size)
{
    while (size && (p[size - 1] == ' ' || p[size - 1] == 0))
        --size;
    memcpy(dst, p, size);
    dst[size] = 0;
}

cy_status cy_film_pack(const cy_film_card *card, uint32_t edition, uint8_t *p)
{
    if (edition != CY_JACKET_STORE && edition != CY_JACKET_LEGACY)
        return CY_UNSUPPORTED;
    if (!accepted(card->series) || !card->number || !card->reference[0])
        return CY_BAD_ENTRY;
    p[0] = 'J';
    p[1] = 'B';
    p[2] = (unsigned char)edition;
    p[3] = card->series;
    place_short(p + 4, card->marks);
    place_short(p + 6, cy_film_clock(card->second));
    place_day(p + 8, card->trading_day);
    place_day(p + 12, card->calendar_day);
    place_long(p + 16, card->number);
    place_long(p + 20, card->offset);
    place_long(p + 24, card->length);
    place_long(p + 28, card->lines);
    place_long(p + 32, card->first);
    place_long(p + 36, card->span);
    if (!encode_amount(p + 40, 8, card->amount) ||
        !encode_amount(p + 48, 6, card->tax) ||
        !encode_amount(p + 54, 7, card->units))
        return CY_CAPACITY;
    p[61] = card->decimals;
    put_string(p + 62, 3, card->money);
    put_string(p + 65, 7, card->store);
    put_string(p + 72, CY_JACKET_REFERENCE, card->reference);
    put_string(p + 100, CY_JACKET_REFERENCE, card->parent);
    if (edition == CY_JACKET_LEGACY) {
        p[5] = 0;
        place_day(p + 12, card->trading_day);
        if (card->series == CY_FILM_REFUND)
            p[47] |= 15;
    }
    return CY_OK;
}

cy_status cy_film_read(const uint8_t *p, cy_film_card *out)
{
    cy_film_card card;
    if (p[0] != 'J' || p[1] != 'B' || !accepted(p[3]))
        return CY_INCOMPLETE;
    if (p[2] != CY_JACKET_LEGACY && p[2] != CY_JACKET_STORE)
        return CY_UNSUPPORTED;
    memset(&card, 0, sizeof(card));
    card.series = p[3];
    card.marks = take_short(p + 4);
    card.second = cy_film_second(take_short(p + 6));
    card.trading_day = take_day(p + 8);
    card.calendar_day = take_day(p + 12);
    card.number = take_long(p + 16);
    card.offset = take_long(p + 20);
    card.length = take_long(p + 24);
    card.lines = take_long(p + 28);
    card.first = take_long(p + 32);
    card.span = take_long(p + 36);
    if (!decode_amount(p + 40, 8, &card.amount) ||
        !decode_amount(p + 48, 6, &card.tax) ||
        !decode_amount(p + 54, 7, &card.units))
        return CY_BAD_ENTRY;
    if (p[2] == CY_JACKET_LEGACY && card.series == CY_FILM_REFUND && (p[47] & 15) == 15)
        card.amount = -card.amount;
    card.decimals = p[61];
    get_string(card.money, p + 62, 3);
    get_string(card.store, p + 65, 7);
    get_string(card.reference, p + 72, CY_JACKET_REFERENCE);
    get_string(card.parent, p + 100, CY_JACKET_REFERENCE);
    if (!card.reference[0] || !card.number || !card.trading_day)
        return CY_INCOMPLETE;
    *out = card;
    return CY_OK;
}
