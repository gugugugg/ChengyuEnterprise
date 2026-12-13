#ifndef DP_STORE_H
#define DP_STORE_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/*
 * Exchange spool, one 180-byte record per physical line.
 * DP_STATUS describes the outcome of the call. One means a completed row.
 */
typedef int32_t DP_STATUS;
typedef int64_t DP_MONEY;

enum dp_class {
    DP_EMPTY = 0,
    DP_DONE = 1,
    DP_FORMAT = 2,
    DP_TOTAL = 3,
    DP_RANGE = 4,
    DP_BAD_UNIT = 5,
    DP_STALE = 7
};

enum dp_length {
    DP_NAME = 32,
    DP_STORE = 16,
    DP_DATE = 8,
    DP_RECORD = 180
};

enum dp_type {
    DP_INTRO = 1,
    DP_DETAIL = 2,
    DP_SUMMARY = 3
};

typedef struct dp_till {
    DP_MONEY sales;
    DP_MONEY refunds;
    DP_MONEY cost;
    int64_t tickets;
    int32_t commission_bp;
    int32_t hold_bp;
} DP_TILL;

typedef struct dp_settlement {
    DP_MONEY net;
    DP_MONEY margin;
    DP_MONEY commission;
    DP_MONEY retention;
    DP_MONEY payable;
} DP_SETTLEMENT;

typedef struct dp_row {
    char counter[DP_NAME + 1];
    char store[DP_STORE + 1];
    char business_day[DP_DATE + 1];
    int32_t type;
    int32_t serial;
    int32_t edition;
    DP_TILL till;
    DP_SETTLEMENT result;
} DP_ROW;

#ifndef DP_FUNCTION
#define DP_FUNCTION dp_bill
#endif

DP_STATUS DP_FUNCTION(const DP_TILL *till, DP_SETTLEMENT *result);
DP_STATUS dp_read(const char *line, size_t length, DP_ROW *record);
DP_STATUS dp_write(const DP_ROW *record, char *line, size_t capacity);
DP_STATUS dp_total(DP_ROW *balance, const DP_ROW *line);
DP_STATUS dp_consistent(const DP_ROW *balance, const DP_ROW *footer);
const char *dp_text(DP_STATUS code);

#ifdef __cplusplus
}
#endif

#endif
