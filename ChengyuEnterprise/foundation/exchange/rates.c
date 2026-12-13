#include "cy/forex.h"

#include <stdint.h>

#define RATE_SCALE 1000000000LL
#define RATE_CEILING (INT64_MAX / 1000)

static int digit(char ch)
{
    return ch >= '0' && ch <= '9';
}

int32_t cy_currency_scale(int32_t code)
{
    switch (code) {
    case CY_CNY:
    case CY_USD:
        return 100;
    case CY_JPY:
        return 1;
    default:
        return 0;
    }
}

cy_status cy_quote_read(const char *text, int64_t *rate)
{
    const char *next = text;
    int64_t money = 0;
    int64_t unit = RATE_SCALE;
    int decimals = 0;
    int read = 0;
    while (*next == ' ' || *next == '\t')
        ++next;
    if (*next == '+')
        ++next;
    while (digit(*next)) {
        const int64_t d = *next - '0';
        if (money > (RATE_CEILING - d * RATE_SCALE) / 10)
            return CY_CAPACITY;
        money = money * 10 + d * RATE_SCALE;
        ++next;
        ++read;
    }
    if (*next == '.') {
        ++next;
        while (digit(*next)) {
            const int d = *next - '0';
            if (decimals >= 9 && d != 0)
                return CY_UNSUPPORTED;
            unit /= 10;
            money += d * unit;
            ++read;
            ++decimals;
            ++next;
        }
    }
    while (*next == ' ' || *next == '\t')
        ++next;
    if (*next || !read || money <= 0)
        return CY_BAD_ENTRY;
    if (money > RATE_CEILING)
        return CY_CAPACITY;
    *rate = money;
    return CY_OK;
}

static int64_t gcd(int64_t left, int64_t right)
{
    while (right) {
        const int64_t next = left % right;
        left = right;
        right = next;
    }
    return left;
}

static cy_status ratio(
    int64_t value, int64_t multiplier, int64_t denominator,
    int32_t mode, int64_t *booked, int64_t *truncated, int64_t *residue
)
{
    const __int128 complete = (__int128)value * multiplier;
    const __int128 units = complete / denominator;
    const int64_t left = (int64_t)(complete % denominator);
    const int64_t sign = value < 0 ? -1 : 1;
    const int64_t twice = left * sign * 2;
    int adjustment = 0;
    switch (mode) {
    case CY_ROUND_RETAIL:
        if (twice >= denominator)
            adjustment = (int)sign;
        break;
    case CY_ROUND_EVEN:
        if (twice > denominator || (twice == denominator && units % 2))
            adjustment = (int)sign;
        break;
    case CY_ROUND_LOWER:
        if (left < 0)
            adjustment = -1;
        break;
    case CY_ROUND_UPPER:
        if (left > 0)
            adjustment = 1;
        break;
    case CY_ROUND_TRUNC:
        break;
    default:
        return CY_BAD_ENTRY;
    }
    if (units + adjustment < INT64_MIN || units + adjustment > INT64_MAX)
        return CY_CAPACITY;
    *truncated = (int64_t)units;
    if (mode == CY_ROUND_RETAIL)
        *booked = cy_mul_ratio(value, multiplier, denominator);
    else
        *booked = (int64_t)(units + adjustment);
    *residue = left - (int64_t)adjustment * denominator;
    return CY_OK;
}

cy_status cy_fx_line(const struct cy_fx_item *item, struct cy_converted *result)
{
    const int source = cy_currency_scale(item->source);
    const int target = cy_currency_scale(item->target);
    if (!source || !target)
        return CY_UNSUPPORTED;
    if (item->cash_step <= 0 || item->source_rate < 1 || item->target_rate < 1)
        return CY_BAD_ENTRY;
    if (item->source_rate > RATE_CEILING || item->target_rate > RATE_CEILING)
        return CY_CAPACITY;
    const int64_t numerator = item->source_rate * target;
    const int64_t denominator = item->target_rate * source;
    const int64_t divisor = gcd(numerator, denominator);
    struct cy_converted line = {0};
    line.source_scale = source;
    line.target_scale = target;
    line.multiplier = numerator / divisor;
    line.denominator = denominator / divisor;
    const cy_status rc = ratio(
        item->amount, line.multiplier, line.denominator, item->rounding,
        &line.booked, &line.exact_minor, &line.residue
    );
    if (rc != CY_OK)
        return rc;
    const int64_t step = item->cash_step;
    const int64_t steps = step == 1 ? line.booked : cy_mul_ratio(line.booked, 1, step);
    const __int128 tender = (__int128)steps * step;
    if (tender > INT64_MAX || tender < INT64_MIN)
        return CY_CAPACITY;
    line.cash = (int64_t)tender;
    line.adjustment = line.cash - line.booked;
    *result = line;
    return CY_OK;
}

cy_status cy_fx_lines(
    const struct cy_fx_item *items, size_t count, struct cy_converted *result
)
{
    for (size_t i = 0; i < count; ++i) {
        const cy_status rc = cy_fx_line(&items[i], &result[i]);
        if (rc != CY_OK)
            return rc;
    }
    return CY_OK;
}

cy_status cy_fx_fee(const struct cy_fx_payment *payment, struct cy_fx_net *result)
{
    struct cy_fx_net line = {0};
    const cy_status rc = cy_fx_line(&payment->conversion, &line.tender);
    if (rc != CY_OK)
        return rc;
    if (payment->fee_bp < 0 || payment->fee_bp > CY_BASIS ||
        payment->recovery_bp < 0 || payment->recovery_bp > CY_BASIS ||
        payment->minimum < 0 || payment->maximum < 0 || payment->fixed < 0)
        return CY_BAD_ENTRY;
    const cy_amount total = line.tender.cash;
    if (total == INT64_MIN)
        return CY_CAPACITY;
    const cy_amount base = total < 0 ? -total : total;
    const int64_t pct = cy_mul_ratio(base, payment->fee_bp, CY_BASIS);
    if (payment->fixed > INT64_MAX - pct)
        return CY_CAPACITY;
    cy_amount fee = pct + payment->fixed;
    if (payment->refund)
        fee = cy_mul_ratio(fee, payment->recovery_bp, CY_BASIS);
    if (fee < payment->minimum)
        fee = payment->minimum;
    if (payment->maximum && fee > payment->maximum)
        fee = payment->maximum;
    if (!base)
        fee = 0;
    if (!payment->inclusive && fee > INT64_MAX - base)
        return CY_CAPACITY;
    line.service = total < 0 ? -fee : fee;
    line.charged = payment->inclusive ? total : total + line.service;
    line.credited = payment->inclusive ? total - line.service : total;
    line.retained = line.charged - line.credited;
    *result = line;
    return CY_OK;
}

cy_status cy_make_spread(
    int64_t middle, int32_t buy_bp, int32_t sell_bp,
    int32_t places, int64_t *buy, int64_t *sell
)
{
    if (middle <= 0 || middle > RATE_CEILING || places < 0 || places > 9)
        return CY_BAD_ENTRY;
    if (buy_bp < 0 || buy_bp >= CY_BASIS || sell_bp < 0 || sell_bp >= CY_BASIS)
        return CY_BAD_ENTRY;
    int64_t increment = RATE_SCALE;
    for (int i = 0; i < places; ++i)
        increment /= 10;
    *buy = cy_mul_ratio(middle, CY_BASIS - buy_bp, CY_BASIS * increment) * increment;
    *sell = cy_mul_ratio(middle, CY_BASIS + sell_bp, CY_BASIS * increment) * increment;
    if (*buy < 1)
        return CY_BAD_ENTRY;
    if (*sell > RATE_CEILING)
        return CY_CAPACITY;
    return CY_OK;
}
