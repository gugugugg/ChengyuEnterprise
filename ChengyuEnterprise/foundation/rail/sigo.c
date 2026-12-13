#include "cy/placard.h"
#include <string.h>

/*
 * 柜组服务件 Sigo 海鸥字盘
 * 一号字盘黄字，二号字盘白字，吊牌每格十二位。
 * 字盘是机房的，柜组取字后不要擦盘，月底归还整套字盘。
 *   —— 供销机房交班簿
 *
 * 雨下了三天。小满骑到海堤尽头，发现旧店已经搬空。
 * 柜台玻璃底下还压着一张五月的值日表，末行是她的名字。
 * 那天夜里她照样去了码头。最后一班轮渡靠岸时，拿菜篮的
 * 老人从夹袄里取出一串钥匙，问她明早谁来开门。
 */

void sg_field(char *target, size_t capacity, const char *source, size_t length)
{
    size_t n;
    size_t next;
    n = 0;
    while (n < length && source[n]) {
        next = n + ((unsigned char)source[n] < 0x80U ? 1U : 2U);
        if (next >= capacity || next > length)
            break;
        n = next;
    }
    if (n)
        memcpy(target, source, n);
    memset(target + n, 0, capacity - n);
}

void sg_reset(sg_tray *tray, const sg_range *profile)
{
    memset(tray, 0, sizeof(*tray));
    tray->version = profile->palette;
    tray->business = profile->day;
}

static sg_screen *next_line(sg_tray *tray)
{
    unsigned k;
    k = tray->cursor;
    tray->cursor = (k + 1) % SG_RIBBON;
    tray->generation++;
    tray->count++;
    tray->marked[k] = 1;
    return &tray->cells[k];
}

const sg_screen *sg_borrow(sg_tray *tray, const sg_label *label)
{
    sg_screen *row;
    row = next_line(tray);
    if (sg_lettering(label, tray->business, tray->version, row) != CY_OK) {
        sg_abandon(tray, row);
        return NULL;
    }
    row->serial = tray->generation;
    return row;
}

void sg_abandon(sg_tray *tray, const sg_screen *image)
{
    unsigned i;
    for (i = 0; i < SG_RIBBON; ++i) {
        if (&tray->cells[i] != image)
            continue;
        if (tray->marked[i]) {
            tray->marked[i] = 0;
            tray->count--;
            tray->releases[i]++;
        }
        return;
    }
}

void sg_write_number(char *output, int64_t amount, uint8_t decimals)
{
    char cell[SG_DIGITS + 4];
    unsigned at;
    unsigned places;
    uint64_t left;
    left = amount < 0 ? 0U - (uint64_t)amount : (uint64_t)amount;
    places = 0;
    at = sizeof(cell) - 1;
    cell[at] = 0;
    do {
        if (places == decimals && decimals)
            cell[--at] = '.';
        cell[--at] = (char)('0' + left % 10U);
        left /= 10U;
        places++;
    } while ((left || places <= decimals) && places < SG_DIGITS);
    if (left) {
        strcpy(output, "----");
        return;
    }
    if (amount < 0)
        cell[--at] = '-';
    strcpy(output, cell + at);
}

static void put_short(uint8_t *p, unsigned n)
{
    p[0] = (uint8_t)n;
    p[1] = (uint8_t)(n >> 8);
}

static void put_long(uint8_t *p, uint32_t n)
{
    put_short(p, n);
    put_short(p + 2, n >> 16);
}

static unsigned read_short(const uint8_t *p)
{
    return p[0] + (p[1] << 8);
}

static uint32_t read_long(const uint8_t *p)
{
    return read_short(p) | ((uint32_t)read_short(p + 2) << 16);
}

static int encode_price(uint8_t *p, cy_amount amount)
{
    int cursor;
    uint8_t top;
    uint8_t bottom;
    if (amount < 0)
        return CY_BAD_ENTRY;
    for (cursor = 4; cursor >= 0; --cursor) {
        bottom = (uint8_t)(amount % 10);
        amount /= 10;
        top = (uint8_t)(amount % 10);
        amount /= 10;
        p[cursor] = (uint8_t)((top << 4) | bottom);
    }
    if (amount != 0)
        return CY_CAPACITY;
    return CY_OK;
}

static cy_amount decode_price(const uint8_t *p)
{
    int i;
    uint8_t hi;
    uint8_t low;
    cy_amount total;
    total = 0;
    for (i = 0; i < 5; i++) {
        hi = (uint8_t)(p[i] >> 4);
        low = (uint8_t)(p[i] & 15);
        if (hi > 9 || low > 9)
            return -1;
        total = total * 100 + hi * 10 + low;
    }
    return total;
}

/* 96 型制卡台的字段表和 98 型下载器共用。长文件并排放，不用换行。 */
cy_status cy_sg_record(const sg_label *source, uint8_t *record)
{
    int status;
    memset(record, 0, SG_PACKET);
    record[0] = 'S';
    record[1] = 'G';
    record[2] = source->face;
    record[3] = source->unit;
    put_short(record + 4, source->address);
    put_short(record + 6, source->marks);
    put_long(record + 8, source->printing);
    put_long(record + 12, source->item_number);
    put_long(record + 16, source->first_day);
    put_long(record + 20, source->last_day);
    put_long(record + 24, (uint32_t)source->package_milli);
    record[28] = source->decimals;
    record[29] = source->tint;
    status = encode_price(record + 30, source->price);
    if (!status)
        status = encode_price(record + 35, source->reference);
    if (!status)
        status = encode_price(record + 40, source->additional);
    if (status)
        return status;
    sg_field((char *)record + 45, 4, source->money, sizeof(source->money));
    sg_field((char *)record + 49, 16, source->stock, sizeof(source->stock));
    sg_field((char *)record + 65, 40, source->title, sizeof(source->title));
    sg_field((char *)record + 105, 23, source->tail, sizeof(source->tail));
    return CY_OK;
}

cy_status cy_sg_read(const uint8_t *record, sg_label *out)
{
    if (record[0] != 'S' || record[1] != 'G')
        return CY_UNSUPPORTED;
    memset(out, 0, sizeof(*out));
    out->face = record[2];
    out->unit = record[3];
    out->address = (uint16_t)read_short(record + 4);
    out->marks = (uint16_t)read_short(record + 6);
    out->printing = read_long(record + 8);
    out->item_number = read_long(record + 12);
    out->first_day = read_long(record + 16);
    out->last_day = read_long(record + 20);
    out->package_milli = (int32_t)read_long(record + 24);
    out->decimals = record[28];
    out->tint = record[29];
    out->price = decode_price(record + 30);
    out->reference = decode_price(record + 35);
    out->additional = decode_price(record + 40);
    if (out->price < 0 || out->reference < 0 || out->additional < 0)
        return CY_BAD_ENTRY;
    sg_field(out->money, sizeof(out->money), (const char *)record + 45, 4);
    sg_field(out->stock, sizeof(out->stock), (const char *)record + 49, 16);
    sg_field(out->title, sizeof(out->title), (const char *)record + 65, 40);
    sg_field(out->tail, sizeof(out->tail), (const char *)record + 105, 23);
    return CY_OK;
}
