#include "station.h"

#include <string.h>

/* 门店盘点机整单上传记录，HX 接口与柜台板卡共用。 */

enum offset {
    FRAME = 0,
    VERSION = 1,
    KIND = 2,
    FLAGS = 3,
    SEQUENCE = 4,
    STORE = 8,
    TERMINAL = 16,
    ZONE = 22,
    SKU = 28,
    LOT = 46,
    DATE = 56,
    QUANTITY = 62,
    PRICE = 68,
    NAME = 73,
    RESERVED = 91,
    SUM = 94,
    END = 95
};

static void move_text(char *to, const unsigned char *from, size_t count)
{
    size_t n;
    n = count;
    while (n && (from[n - 1] == ' ' || !from[n - 1]))
        --n;
    memcpy(to, from, n);
    to[n] = '\0';
}

static int fill_text(unsigned char *to, const char *from, size_t width)
{
    size_t used;
    for (used = 0; used < width && from[used]; ++used)
        to[used] = (unsigned char)from[used];
    if (used == width && from[used])
        return HDT_WIDTH;
    if (used < width)
        memset(to + used, ' ', width - used);
    return HDT_VALID;
}

const char *hdt_name(int code)
{
    switch (code) {
    case HDT_COUNT:
        return "count";
    case HDT_COUNT_VOID:
        return "count_void";
    case HDT_WASTE:
        return "waste";
    case HDT_MARK:
        return "mark";
    case HDT_DELIVERY:
        return "delivery";
    case HDT_TRANSFER_IN:
        return "transfer_in";
    case HDT_TRANSFER_OUT:
        return "transfer_out";
    case HDT_RETURN:
        return "return";
    case HDT_ORDER:
        return "order";
    case HDT_ADJUST:
        return "adjust";
    }
    return 0;
}

const char *hdt_message(int code)
{
    switch (code) {
    case HDT_VALID:
        return "已接收";
    case HDT_FIELD:
        return "记录头或记录尾不完整";
    case HDT_SIGN:
        return "数值方向与接口设置不符";
    case HDT_DIGIT:
        return "字段中含非十进制数字";
    case HDT_WIDTH:
        return "字段超出手持机宽度";
    case HDT_TYPE:
        return "手持机版本或作业类型未登记";
    case HDT_CHECK:
        return "上传记录校验和不符";
    case HDT_PARTIAL:
        return "尚未收到完整的一条记录";
    case HDT_DATE:
        return "手持机时钟未校准";
    }
    return "未识别的手持机状态";
}

static uint32_t read_sequence(const unsigned char *field)
{
    uint32_t number;
    int i;
    number = 0;
    for (i = 3; i >= 0; --i)
        number = number * 256U + field[i];
    return number;
}

static void write_sequence(unsigned char *field, uint32_t value)
{
    int i;
    for (i = 0; i < 4; ++i) {
        field[i] = (unsigned char)(value & 255U);
        value >>= 8;
    }
}

int hdt_read_record(const unsigned char *source, size_t bytes, hdt_record *row)
{
    int rc;
    if (bytes < HDT_SIZE)
        return HDT_PARTIAL;
    if (source[FRAME] != 2 || source[END] != 3)
        return HDT_FIELD;
    if (source[SUM] != hdt_lrc(source + VERSION, SUM - VERSION))
        return HDT_CHECK;
    if (!hdt_name(source[KIND]) || source[VERSION] < 1 || source[VERSION] > 2)
        return HDT_TYPE;
    row->revision = source[VERSION];
    row->kind = source[KIND];
    row->flags = source[FLAGS];
    row->sequence = read_sequence(source + SEQUENCE);
    move_text(row->store, source + STORE, HDT_STORE);
    move_text(row->terminal, source + TERMINAL, HDT_TERM);
    move_text(row->sku, source + SKU, HDT_SKU);
    move_text(row->lot, source + LOT, HDT_LOT);
    move_text(row->zone, source + ZONE, HDT_ZONE);
    move_text(row->name, source + NAME, HDT_NAME);
    rc = hdt_read_date(source + DATE, &row->day, &row->time);
    if (rc)
        return rc;
    rc = hdt_packed(source + QUANTITY, 6, &row->quantity);
    if (rc)
        return rc;
    return hdt_packed(source + PRICE, 5, &row->price);
}

int hdt_write_record(unsigned char *output, size_t bytes, const hdt_record *row)
{
    int rc;
    if (bytes < HDT_SIZE)
        return HDT_PARTIAL;
    if (!hdt_name(row->kind) || row->revision < 1 || row->revision > 2)
        return HDT_TYPE;
    output[FRAME] = 2;
    output[END] = 3;
    output[VERSION] = (unsigned char)row->revision;
    output[KIND] = (unsigned char)row->kind;
    output[FLAGS] = (unsigned char)row->flags;
    write_sequence(output + SEQUENCE, row->sequence);
    if (fill_text(output + STORE, row->store, HDT_STORE) ||
        fill_text(output + TERMINAL, row->terminal, HDT_TERM) ||
        fill_text(output + SKU, row->sku, HDT_SKU) ||
        fill_text(output + LOT, row->lot, HDT_LOT) ||
        fill_text(output + ZONE, row->zone, HDT_ZONE) ||
        fill_text(output + NAME, row->name, HDT_NAME))
        return HDT_WIDTH;
    rc = hdt_write_date(output + DATE, row->day, row->time);
    if (rc)
        return rc;
    rc = hdt_decimal(output + QUANTITY, 6, row->quantity, row->revision);
    if (rc)
        return rc;
    rc = hdt_decimal(output + PRICE, 5, row->price, row->revision);
    if (rc)
        return rc;
    memset(output + RESERVED, 0, SUM - RESERVED);
    output[SUM] = hdt_lrc(output + VERSION, SUM - VERSION);
    return HDT_VALID;
}
