#include <algorithm>
#include <map>
#include <vector>

#include "cy/drawer.h"
#include "cy/returns.h"

namespace returns {

class Portion {
public:
    Portion(cy_quantity issued, cy_quantity prior, cy_quantity change)
        : denominator_(issued), former_(prior), current_(prior + change)
    {
    }

    cy_amount amount(cy_amount face) const
    {
        const cy_amount previous = cy_mul_ratio(face, former_, denominator_);
        const cy_amount through = cy_mul_ratio(face, current_, denominator_);
        return through - previous;
    }

private:
    cy_quantity denominator_;
    cy_quantity former_;
    cy_quantity current_;
};

class SoldLine {
public:
    explicit SoldLine(const cy_sale_position& row)
        : sale_(row), reversed_(row.returned)
    {
    }

    cy_status credit(const cy_return_request& ask, cy_return_credit& result)
    {
        if (ask.quantity <= 0 || ask.quantity > sale_.quantity - reversed_)
            return CY_NO_STOCK;
        if (ask.packaging < 0 || ask.packaging > ask.quantity ||
            ask.deduction < 0 || ask.deduction > sale_.gross)
            return CY_BAD_ENTRY;

        Portion share(sale_.quantity, reversed_, ask.quantity);
        result.line = sale_.line;
        result.cause = ask.cause;
        result.quantity = ask.quantity;
        result.balance = sale_.quantity - reversed_ - ask.quantity;
        result.full_line = result.balance == 0;
        result.gross = share.amount(sale_.gross);
        result.discount = share.amount(sale_.discount);
        result.voucher = share.amount(sale_.voucher);
        result.net = share.amount(sale_.gross - sale_.discount - sale_.voucher);
        result.tax = share.amount(sale_.tax);
        result.deposit = cy_mul_ratio(sale_.deposit, ask.packaging, sale_.quantity);
        result.points = share.amount(sale_.loyalty);
        result.deduction = ask.deduction;
        result.payable = result.net + result.deposit - result.deduction;
        if (result.payable < 0)
            return CY_INCONSISTENT;
        reversed_ += ask.quantity;
        return CY_OK;
    }

private:
    cy_sale_position sale_;
    cy_quantity reversed_;
};

struct Route {
    size_t index;
    int priority;
    int sequence;

    bool operator<(const Route& candidate) const
    {
        if (priority != candidate.priority)
            return priority < candidate.priority;
        if (sequence != candidate.sequence)
            return sequence > candidate.sequence;
        return index < candidate.index;
    }
};

static int weight(int method, int type)
{
    if (type == CY_CASH_FIRST)
        return method == CY_CASH ? 0 : 1;
    if (type == CY_CASH_LAST)
        return method == CY_CASH ? 1 : 0;
    return 0;
}

static cy_status distribute(
    cy_channel_return *parts, std::vector<Route>& routing, int strategy, cy_amount needed
)
{
    cy_amount capacity = 0;
    for (size_t j = 0; j < routing.size(); ++j)
        capacity += parts[j].available;
    if (needed > capacity)
        return CY_INCOMPLETE;
    if (!needed)
        return CY_OK;

    std::sort(routing.begin(), routing.end());
    cy_amount remaining = needed;
    if (strategy == CY_ORIGINAL_PROPORTION) {
        for (size_t j = 0; j < routing.size(); ++j) {
            cy_channel_return& line = parts[routing[j].index];
            line.transfer = cy_trunc_ratio(line.available, needed, capacity);
            remaining -= line.transfer;
        }
    }
    for (size_t j = 0; j < routing.size(); ++j) {
        cy_channel_return& line = parts[routing[j].index];
        cy_amount payment = std::min(remaining, line.available - line.transfer);
        line.transfer += payment;
        remaining -= payment;
        line.after = line.available - line.transfer;
    }
    return remaining == 0 ? CY_OK : CY_INCOMPLETE;
}

} // namespace returns

cy_status cy_refund_amount(
    cy_amount paid, cy_quantity sold, cy_quantity previous,
    cy_quantity returned, cy_amount *refund
)
{
    if (sold <= 0 || paid < 0 || previous < 0 || returned < 0)
        return CY_BAD_ENTRY;
    if (previous > sold || returned > sold - previous)
        return CY_NO_STOCK;
    const returns::Portion share(sold, previous, returned);
    *refund = share.amount(paid);
    return CY_OK;
}

cy_status cy_reverse_items(
    const cy_sale_position *sales, size_t count,
    const cy_return_request *requests, size_t length, cy_return_credit *credits
)
{
    typedef std::map<int, returns::SoldLine> Sale;
    Sale sale;
    for (size_t i = 0; i < count; ++i) {
        const cy_sale_position& row = sales[i];
        if (row.quantity <= 0 || row.returned < 0 || row.returned > row.quantity)
            return CY_BAD_ENTRY;
        if (row.gross < 0 || row.gross > 9999999999999LL || row.discount < 0 ||
            row.discount > row.gross || row.voucher < 0 ||
            row.voucher > row.gross - row.discount ||
            row.deposit < 0 || row.deposit > 99999999999LL || row.tax < 0)
            return CY_INCONSISTENT;
        if (!sale.insert(std::make_pair(row.line, returns::SoldLine(row))).second)
            return CY_DUPLICATED;
    }
    for (size_t i = 0; i < length; ++i) {
        Sale::iterator match = sale.find(requests[i].line);
        if (match == sale.end())
            return CY_NOT_FOUND;
        const cy_status status = match->second.credit(requests[i], credits[i]);
        if (status != CY_OK)
            return status;
    }
    return CY_OK;
}

cy_status cy_refund_channels(
    const cy_repayment *original, size_t count, int32_t strategy,
    cy_amount requested, cy_channel_return *refunds
)
{
    if (requested < 0 || strategy < CY_ORIGINAL_PROPORTION ||
        strategy > CY_LAST_TENDER || count > 9999)
        return CY_BAD_ENTRY;
    std::vector<returns::Route> route;
    for (size_t j = 0; j < count; ++j) {
        const cy_repayment& row = original[j];
        if (row.original < 0 || row.original > 999999999999LL ||
            row.refunded < 0 || row.refunded > row.original ||
            row.held < 0 || row.held > row.original - row.refunded)
            return CY_INCONSISTENT;

        cy_channel_return& line = refunds[j];
        line.channel = row.channel;
        line.sequence = row.sequence;
        line.available = row.original - row.refunded - row.held;
        line.transfer = 0;
        line.after = line.available;
        returns::Route path;
        path.index = j;
        path.priority = returns::weight(line.channel, strategy);
        path.sequence = line.sequence;
        route.push_back(path);
    }
    return returns::distribute(refunds, route, strategy, requested);
}
