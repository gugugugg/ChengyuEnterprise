#include "DPStore.h"
#include <string.h>

/* Column offsets exclude the CR/LF supplied by the transfer unit. */
enum dp_field {
    DP_KIND = 0,
    DP_NUMBER = 2,
    DP_CAPTION = 8,
    DP_SALES = 40,
    DP_REFUNDS = 55,
    DP_COST = 70,
    DP_TICKETS = 85,
    DP_COMMISSION_BP = 95,
    DP_RETENTION_BP = 100,
    DP_FEE = 105,
    DP_HOLD = 120,
    DP_PAYMENT = 135,
    DP_NET = 150,
    DP_MARGIN = 165
};

enum dp_identification {
    DP_SYSTEM = 8,
    DP_BUSINESS_DAY = 16,
    DP_BRANCH = 24,
    DP_EDITION = 40
};

static size_t dp_extent(const char *text, size_t limit)
{
    size_t n;
    for (n = 0; n < limit && text[n]; ++n) {
    }
    return n;
}

static int dp_value(char *out, size_t width, DP_MONEY amount, int with_sign)
{
    uint64_t magnitude;
    size_t i;
    size_t first;
    if (!with_sign && amount < 0)
        return 0;
    if (amount < 0)
        magnitude = (uint64_t)(-(amount + 1)) + 1;
    else
        magnitude = (uint64_t)amount;
    first = with_sign ? 1 : 0;
    if (with_sign)
        out[0] = amount < 0 ? '-' : '+';
    for (i = width; i > first; --i) {
        out[i - 1] = (char)('0' + magnitude % 10);
        magnitude /= 10;
    }
    return magnitude == 0;
}

static int dp_number(const char *text, size_t width, DP_MONEY *result, int with_sign)
{
    int minus;
    DP_MONEY value;
    size_t i;
    if (width > 15)
        return 0;
    minus = 0;
    value = 0;
    i = 0;
    if (with_sign) {
        if (text[0] == '-')
            minus = 1;
        else if (text[0] != '+' && text[0] != ' ')
            return 0;
        ++i;
    }
    for (; i < width; ++i) {
        if (text[i] < '0' || text[i] > '9')
            return 0;
        value = value * 10 + (text[i] - '0');
    }
    *result = minus ? -value : value;
    return 1;
}

static int dp_counter(char *out, const char *value, size_t width)
{
    size_t n;
    n = dp_extent(value, width + 1);
    if (!n || n > width)
        return 0;
    memcpy(out, value, n);
    return 1;
}

static int dp_name(const char *text, size_t width, char *name)
{
    size_t end;
    end = width;
    while (end && text[end - 1] == ' ')
        --end;
    if (end)
        memcpy(name, text, end);
    name[end] = '\0';
    return end != 0;
}

static DP_STATUS dp_introduction(const DP_ROW *record, char *line)
{
    memcpy(line + DP_KIND, "HD", 2);
    memcpy(line + DP_SYSTEM, "DPSTORE ", 8);
    if (dp_extent(record->business_day, DP_DATE + 1) != DP_DATE)
        return DP_FORMAT;
    memcpy(line + DP_BUSINESS_DAY, record->business_day, DP_DATE);
    if (!dp_counter(line + DP_BRANCH, record->store, DP_STORE))
        return DP_BAD_UNIT;
    if (!dp_value(line + DP_EDITION, 2, record->edition, 0))
        return DP_RANGE;
    return DP_DONE;
}

static DP_STATUS dp_intro_read(const char *line, DP_ROW *record)
{
    DP_MONEY version;
    if (memcmp(line + DP_SYSTEM, "DPSTORE ", 8) != 0)
        return DP_FORMAT;
    if (!dp_name(line + DP_BRANCH, DP_STORE, record->store))
        return DP_BAD_UNIT;
    memcpy(record->business_day, line + DP_BUSINESS_DAY, DP_DATE);
    record->business_day[DP_DATE] = '\0';
    if (!dp_number(line + DP_EDITION, 2, &version, 0))
        return DP_FORMAT;
    record->edition = (int32_t)version;
    return DP_DONE;
}

static DP_STATUS dp_balances(const DP_ROW *record, char *line)
{
    const DP_TILL *till;
    const DP_SETTLEMENT *settlement;
    till = &record->till;
    settlement = &record->result;
    if (!dp_value(line + DP_SALES, 15, till->sales, 1) ||
        !dp_value(line + DP_REFUNDS, 15, till->refunds, 1) ||
        !dp_value(line + DP_COST, 15, till->cost, 1))
        return DP_RANGE;
    if (!dp_value(line + DP_TICKETS, 10, till->tickets, 1))
        return DP_RANGE;
    if (!dp_value(line + DP_COMMISSION_BP, 5, till->commission_bp, 0) ||
        !dp_value(line + DP_RETENTION_BP, 5, till->hold_bp, 0))
        return DP_RANGE;
    if (!dp_value(line + DP_FEE, 15, settlement->commission, 1) ||
        !dp_value(line + DP_HOLD, 15, settlement->retention, 1) ||
        !dp_value(line + DP_PAYMENT, 15, settlement->payable, 1) ||
        !dp_value(line + DP_NET, 15, settlement->net, 1) ||
        !dp_value(line + DP_MARGIN, 15, settlement->margin, 1))
        return DP_RANGE;
    return DP_DONE;
}

static DP_STATUS dp_balances_read(const char *line, DP_ROW *record)
{
    DP_TILL *till;
    DP_SETTLEMENT *settlement;
    DP_MONEY commission;
    DP_MONEY hold;
    till = &record->till;
    settlement = &record->result;
    if (!dp_number(line + DP_SALES, 15, &till->sales, 1) ||
        !dp_number(line + DP_REFUNDS, 15, &till->refunds, 1) ||
        !dp_number(line + DP_COST, 15, &till->cost, 1))
        return DP_FORMAT;
    if (!dp_number(line + DP_TICKETS, 10, &till->tickets, 1))
        return DP_FORMAT;
    if (!dp_number(line + DP_COMMISSION_BP, 5, &commission, 0) ||
        !dp_number(line + DP_RETENTION_BP, 5, &hold, 0))
        return DP_FORMAT;
    till->commission_bp = (int32_t)commission;
    till->hold_bp = (int32_t)hold;
    if (!dp_number(line + DP_FEE, 15, &settlement->commission, 1) ||
        !dp_number(line + DP_HOLD, 15, &settlement->retention, 1) ||
        !dp_number(line + DP_PAYMENT, 15, &settlement->payable, 1) ||
        !dp_number(line + DP_NET, 15, &settlement->net, 1) ||
        !dp_number(line + DP_MARGIN, 15, &settlement->margin, 1))
        return DP_FORMAT;
    return DP_DONE;
}

DP_STATUS dp_write(const DP_ROW *record, char *line, size_t capacity)
{
    if (capacity < DP_RECORD)
        return DP_RANGE;
    memset(line, ' ', DP_RECORD);
    if (!dp_value(line + DP_NUMBER, 6, record->serial, 0))
        return DP_RANGE;
    switch (record->type) {
    case DP_INTRO:
        return dp_introduction(record, line);
    case DP_DETAIL:
        memcpy(line, "DT", 2);
        if (!dp_counter(line + DP_CAPTION, record->counter, DP_NAME))
            return DP_BAD_UNIT;
        break;
    case DP_SUMMARY:
        memcpy(line, "ZZ", 2);
        memcpy(line + DP_CAPTION, "TOTAL", 5);
        break;
    default:
        return DP_FORMAT;
    }
    return dp_balances(record, line);
}

DP_STATUS dp_read(const char *line, size_t length, DP_ROW *record)
{
    DP_MONEY sequence;
    if (!length)
        return DP_EMPTY;
    if (length != DP_RECORD)
        return DP_FORMAT;
    memset(record, 0, sizeof(*record));
    if (!dp_number(line + DP_NUMBER, 6, &sequence, 0))
        return DP_FORMAT;
    record->serial = (int32_t)sequence;
    if (memcmp(line, "HD", 2) == 0) {
        record->type = DP_INTRO;
        return dp_intro_read(line, record);
    }
    if (memcmp(line, "DT", 2) == 0) {
        record->type = DP_DETAIL;
        if (!dp_name(line + DP_CAPTION, DP_NAME, record->counter))
            return DP_BAD_UNIT;
    } else if (memcmp(line, "ZZ", 2) == 0) {
        record->type = DP_SUMMARY;
    } else {
        return DP_FORMAT;
    }
    return dp_balances_read(line, record);
}

const char *dp_text(DP_STATUS code)
{
    switch (code) {
    case DP_EMPTY: return "empty record";
    case DP_DONE: return "done";
    case DP_FORMAT: return "missing column";
    case DP_TOTAL: return "inconsistent totals";
    case DP_RANGE: return "number too long";
    case DP_BAD_UNIT: return "bad counter or rate";
    case DP_STALE: return "old statement";
    default: return "unassigned response";
    }
}
