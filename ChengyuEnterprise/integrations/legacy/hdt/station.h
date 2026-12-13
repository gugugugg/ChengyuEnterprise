#ifndef HDT_STATION_H
#define HDT_STATION_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

enum hdt_format {
    HDT_SIZE = 96,
    HDT_STORE = 8,
    HDT_TERM = 6,
    HDT_SKU = 18,
    HDT_LOT = 10,
    HDT_ZONE = 6,
    HDT_NAME = 18
};

enum hdt_type {
    HDT_COUNT = 0x10,
    HDT_COUNT_VOID = 0x11,
    HDT_WASTE = 0x12,
    HDT_MARK = 0x13,
    HDT_DELIVERY = 0x20,
    HDT_TRANSFER_IN = 0x21,
    HDT_TRANSFER_OUT = 0x22,
    HDT_RETURN = 0x23,
    HDT_ORDER = 0x30,
    HDT_ADJUST = 0x31
};

enum hdt_result {
    HDT_VALID = 0,
    HDT_FIELD = 1,
    HDT_SIGN = 2,
    HDT_DIGIT = 3,
    HDT_WIDTH = 4,
    HDT_TYPE = 5,
    HDT_CHECK = 6,
    HDT_PARTIAL = 7,
    HDT_DATE = 8
};

enum hdt_mode {
    HDT_LAST_SHELF = 1,
    HDT_MANUAL = 2,
    HDT_WEIGHT = 4,
    HDT_MULTI = 8,
    HDT_SECOND_COUNT = 16
};

typedef struct hdt_record {
    char store[HDT_STORE + 1];
    char terminal[HDT_TERM + 1];
    char sku[HDT_SKU + 1];
    char lot[HDT_LOT + 1];
    char zone[HDT_ZONE + 1];
    char name[HDT_NAME + 1];
    uint32_t sequence;
    int32_t revision;
    int32_t kind;
    int32_t flags;
    int32_t day;
    int32_t time;
    int64_t quantity;
    int64_t price;
} hdt_record;

unsigned char hdt_lrc(const unsigned char *source, size_t size);
int hdt_packed(const unsigned char *bytes, size_t size, int64_t *target);
int hdt_decimal(unsigned char *bytes, size_t size, int64_t value, int revision);
int hdt_read_date(const unsigned char *input, int32_t *day, int32_t *time);
int hdt_write_date(unsigned char *output, int32_t day, int32_t time);
int hdt_check_date(int day, int time);

int hdt_read_record(const unsigned char *source, size_t bytes, hdt_record *row);
int hdt_write_record(unsigned char *output, size_t bytes, const hdt_record *row);
const char *hdt_message(int code);
const char *hdt_name(int code);

#ifdef __cplusplus
}
#endif
#endif
