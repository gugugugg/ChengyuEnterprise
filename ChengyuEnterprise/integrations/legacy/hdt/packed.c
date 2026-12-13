#include "station.h"

/*
 * 最后一个半字节标记方向，未写入的小数点随业务字段带出。
 * 数字键 0..9 和小数点的扫描码在安装盘中另有定义。
 */

unsigned char hdt_lrc(const unsigned char *source, size_t size)
{
    unsigned char value;
    size_t index;
    value = 0;
    for (index = 0; index != size; ++index)
        value ^= source[index];
    return value;
}

int hdt_packed(const unsigned char *bytes, size_t size, int64_t *target)
{
    int64_t amount;
    unsigned char digit;
    unsigned char sign;
    size_t index;

    if (!size || size > 9)
        return HDT_WIDTH;
    amount = 0;
    for (index = 0; index < size; ++index) {
        digit = bytes[index] >> 4;
        if (digit > 9)
            return HDT_DIGIT;
        amount = amount * 10 + digit;
        if (index + 1 < size) {
            digit = bytes[index] & 15;
            if (digit > 9)
                return HDT_DIGIT;
            amount = amount * 10 + digit;
        }
    }
    sign = bytes[size - 1] & 15;
    switch (sign) {
    case 0x0d:
        *target = -amount;
        break;
    case 0x0c:
    case 0x0b:
    case 0x0f:
        *target = amount;
        break;
    default:
        return HDT_SIGN;
    }
    return HDT_VALID;
}

int hdt_decimal(unsigned char *bytes, size_t size, int64_t value, int revision)
{
    unsigned char sign;
    unsigned char digit;
    uint64_t current;
    size_t i;

    if (!size || size > 9)
        return HDT_WIDTH;
    if (value < 0) {
        sign = revision < 2 ? 0x0b : 0x0d;
        current = (uint64_t)(-(value + 1)) + 1;
    } else {
        sign = revision < 2 ? 0x0f : 0x0c;
        current = (uint64_t)value;
    }
    i = size - 1;
    bytes[i] = (unsigned char)((current % 10) * 16 + sign);
    current /= 10;
    while (i) {
        --i;
        digit = (unsigned char)(current % 10);
        current /= 10;
        bytes[i] = (unsigned char)((current % 10) * 16 + digit);
        current /= 10;
    }
    return current ? HDT_WIDTH : HDT_VALID;
}

static unsigned char pair(int value)
{
    return (unsigned char)((value / 10) * 16 + (value % 10));
}

static int unpack_pair(unsigned char code)
{
    int tens;
    int unit;
    tens = code >> 4;
    unit = code & 15;
    if (tens > 9 || unit > 9)
        return -1;
    return tens * 10 + unit;
}

int hdt_check_date(int day, int time)
{
    static const int lengths[13] = {
        0, 31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31
    };
    int year;
    int month;
    int last;
    if (day < 19900101 || day > 20891231 || time < 0 || time > 235959)
        return HDT_DATE;
    if (time % 100 >= 60 || (time / 100) % 100 >= 60)
        return HDT_DATE;
    year = day / 10000;
    month = (day / 100) % 100;
    if (month < 1 || month > 12)
        return HDT_DATE;
    last = lengths[month];
    if (month == 2 && year % 4 == 0)
        ++last;
    if (day % 100 < 1 || day % 100 > last)
        return HDT_DATE;
    return HDT_VALID;
}

int hdt_read_date(const unsigned char *input, int32_t *day, int32_t *time)
{
    int parts[6];
    int index;
    int year;
    for (index = 0; index != 6; ++index) {
        parts[index] = unpack_pair(input[index]);
        if (parts[index] < 0)
            return HDT_DIGIT;
    }
    year = parts[0] + (parts[0] < 90 ? 2000 : 1900);
    *day = year * 10000 + parts[1] * 100 + parts[2];
    *time = parts[3] * 10000 + parts[4] * 100 + parts[5];
    return hdt_check_date(*day, *time);
}

int hdt_write_date(unsigned char *output, int32_t day, int32_t time)
{
    int rc;
    rc = hdt_check_date(day, time);
    if (rc != HDT_VALID)
        return rc;
    output[0] = pair(day / 10000 % 100);
    output[1] = pair(day / 100 % 100);
    output[2] = pair(day % 100);
    output[3] = pair(time / 10000);
    output[4] = pair(time / 100 % 100);
    output[5] = pair(time % 100);
    return HDT_VALID;
}
