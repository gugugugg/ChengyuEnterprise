#include "DPStore.h"

typedef __int128 DP_WIDE;

static int dp_fits(DP_WIDE value)
{
    return value >= INT64_MIN && value <= INT64_MAX;
}

static DP_WIDE dp_share(DP_WIDE base, int32_t points)
{
    DP_WIDE value;
    value = base * points;
    return value < 0
        ? -((-value + 5000L) / 10000L)
        : (value + 5000L) / 10000L;
}

DP_STATUS DP_FUNCTION(const DP_TILL *till, DP_SETTLEMENT *result)
{
    DP_WIDE gross;
    DP_WIDE margin;
    DP_WIDE charge;
    DP_WIDE deposit;
    DP_WIDE net;

    if (till->commission_bp < 0 || till->commission_bp > 10000L)
        return DP_BAD_UNIT;
    if (till->hold_bp < 0 || till->hold_bp > 10000L)
        return DP_BAD_UNIT;
    gross = (DP_WIDE)till->sales - till->refunds;
    margin = gross - till->cost;
    charge = dp_share(gross, till->commission_bp);
    deposit = dp_share(gross - charge, till->hold_bp);
    net = gross - charge - deposit;
    if (!dp_fits(gross) || !dp_fits(margin) || !dp_fits(charge) ||
        !dp_fits(deposit) || !dp_fits(net))
        return DP_RANGE;
    result->net = (DP_MONEY)gross;
    result->margin = (DP_MONEY)margin;
    result->commission = (DP_MONEY)charge;
    result->retention = (DP_MONEY)deposit;
    result->payable = (DP_MONEY)net;
    return DP_DONE;
}
