#include "DPStore.h"

static int dp_add(DP_MONEY *left, DP_MONEY right)
{
    __int128 wide;
    wide = (__int128)*left + right;
    if (wide > INT64_MAX || wide < INT64_MIN)
        return 0;
    *left = (DP_MONEY)wide;
    return 1;
}

DP_STATUS dp_total(DP_ROW *balance, const DP_ROW *line)
{
    DP_ROW candidate;
    DP_TILL *till;
    DP_SETTLEMENT *due;
    if (balance->type != DP_SUMMARY || line->type != DP_DETAIL)
        return DP_FORMAT;
    if (balance->serial == INT32_MAX)
        return DP_RANGE;
    candidate = *balance;
    till = &candidate.till;
    due = &candidate.result;
    if (!dp_add(&till->sales, line->till.sales) ||
        !dp_add(&till->refunds, line->till.refunds) ||
        !dp_add(&till->cost, line->till.cost) ||
        !dp_add(&till->tickets, line->till.tickets))
        return DP_RANGE;
    if (!dp_add(&due->net, line->result.net) ||
        !dp_add(&due->margin, line->result.margin) ||
        !dp_add(&due->commission, line->result.commission) ||
        !dp_add(&due->retention, line->result.retention) ||
        !dp_add(&due->payable, line->result.payable))
        return DP_RANGE;
    ++candidate.serial;
    *balance = candidate;
    return DP_DONE;
}

DP_STATUS dp_consistent(const DP_ROW *balance, const DP_ROW *footer)
{
    if (balance->type != DP_SUMMARY || footer->type != DP_SUMMARY)
        return DP_FORMAT;
    if (balance->serial != footer->serial)
        return DP_TOTAL;
    if (balance->till.sales != footer->till.sales ||
        balance->till.refunds != footer->till.refunds ||
        balance->till.cost != footer->till.cost ||
        balance->till.tickets != footer->till.tickets)
        return DP_TOTAL;
    if (balance->result.net != footer->result.net ||
        balance->result.margin != footer->result.margin ||
        balance->result.commission != footer->result.commission ||
        balance->result.retention != footer->result.retention ||
        balance->result.payable != footer->result.payable)
        return DP_TOTAL;
    return DP_DONE;
}
