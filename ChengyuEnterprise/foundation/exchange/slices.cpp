#include "cy/fx_batch.h"

#include <algorithm>
#include <cstdint>
#include <limits>
#include <numeric>
#include <vector>

namespace {

using Wide = __int128;
using Index = size_t;
using Amount = cy_amount;

static bool fits(Wide total)
{
    return total >= std::numeric_limits<Amount>::min() &&
           total <= std::numeric_limits<Amount>::max();
}

class Ledger {
public:
    Ledger(const cy_fx_item& terms, cy_fx_slice *lines)
        : terms_(terms), rows_(lines)
    {
    }

    cy_status read(Amount amount, Index i)
    {
        cy_converted exchange;
        terms_.amount = amount;
        const auto status = cy_fx_line(&terms_, &exchange);
        if (status != CY_OK)
            return status;
        auto& slice = rows_[i];
        slice.given = amount;
        slice.initial = exchange.booked;
        slice.allocated = slice.initial;
        slice.shift = 0;
        slice.numerator = exchange.residue;
        slice.denominator = exchange.denominator;
        slice.position = 0;
        received_ += amount;
        balance_ += exchange.booked;
        if (exchange.residue != 0)
            eligible_.push_back(i);
        return CY_OK;
    }

    cy_status allocate(cy_fx_head& head)
    {
        if (!fits(received_) || !fits(balance_))
            return CY_CAPACITY;
        terms_.amount = static_cast<Amount>(received_);
        cy_converted total;
        if (const auto rc = cy_fx_line(&terms_, &total); rc != CY_OK)
            return rc;
        const Wide change = Wide(total.booked) - balance_;
        if (!fits(change))
            return CY_CAPACITY;
        head.given = terms_.amount;
        head.rounded_lines = static_cast<Amount>(balance_);
        head.net = total.booked;
        head.rounding = static_cast<Amount>(change);
        head.cash = total.cash;
        head.change = total.adjustment;
        if (!change)
            return CY_OK;

        const int direction = change > 0 ? 1 : -1;
        const Wide shifts = change * direction;
        if (shifts > Wide(eligible_.size()))
            return CY_INCONSISTENT;
        std::stable_sort(eligible_.begin(), eligible_.end(), [this, direction](Index a, Index b) {
            const auto& first = rows_[a];
            const auto& second = rows_[b];
            const Wide left = Wide(first.numerator) * second.denominator;
            const Wide right = Wide(second.numerator) * first.denominator;
            return direction > 0 ? left > right : left < right;
        });
        for (Index k = 0; k < Index(shifts); ++k) {
            auto& selected = rows_[eligible_[k]];
            if (!fits(Wide(selected.initial) + direction))
                return CY_CAPACITY;
            selected.shift = direction;
            selected.allocated = selected.initial + direction;
            selected.position = static_cast<int32_t>(k + 1);
        }
        return CY_OK;
    }

private:
    cy_fx_item terms_;
    cy_fx_slice *rows_;
    Wide received_ = 0;
    Wide balance_ = 0;
    std::vector<Index> eligible_;
};

Amount proportional(Amount paid, Amount returned, Amount booked, int32_t step)
{
    const Wide divisor = Wide(booked) * step;
    const Wide total = Wide(paid) * returned;
    const Wide units = (total + divisor / 2) / divisor;
    const Wide result = units * step;
    return static_cast<Amount>(std::min<Wide>(paid, result));
}

} // namespace

cy_status cy_fx_allocate(
    const cy_fx_item *terms, const cy_amount *amounts, size_t count,
    cy_fx_slice *lines, cy_fx_head *result
)
{
    if (count > static_cast<size_t>(INT32_MAX))
        return CY_CAPACITY;
    try {
        Ledger ledger(*terms, lines);
        for (Index i = 0; i < count; ++i) {
            if (const auto status = ledger.read(amounts[i], i); status != CY_OK)
                return status;
        }
        return ledger.allocate(*result);
    } catch (const std::bad_alloc&) {
        return CY_CAPACITY;
    }
}

cy_status cy_fx_refund(const cy_fx_return *source, cy_fx_credit *result)
{
    const auto& order = *source;
    if (order.paid < 0 || order.booked <= 0 || order.request < 0 ||
        order.returned < 0 || order.paid_back < 0 || order.fee_back < 0 ||
        order.fee < 0 || order.step <= 0)
        return CY_BAD_ENTRY;
    if (order.refundable_bp < 0 || order.refundable_bp > CY_BASIS)
        return CY_BAD_ENTRY;
    if (order.request > order.booked - order.returned || order.paid_back > order.paid)
        return CY_INCONSISTENT;
    const Amount cumulative = order.returned + order.request;
    const bool closed = cumulative == order.booked;
    const Amount fee = cy_mul_ratio(order.fee, order.refundable_bp, CY_BASIS);
    if (order.fee_back > fee)
        return CY_INCONSISTENT;

    const Amount paid_due = closed ? order.paid :
        proportional(order.paid, cumulative, order.booked, order.step);
    const Amount fee_due = closed ? fee :
        proportional(fee, cumulative, order.booked, 1);

    cy_fx_credit credit{};
    credit.receive = std::max<Amount>(0, paid_due - order.paid_back);
    credit.fee = std::max<Amount>(0, fee_due - order.fee_back);
    if (!fits(Wide(credit.receive) + credit.fee))
        return CY_CAPACITY;
    credit.payable = credit.receive + credit.fee;
    credit.outstanding = order.paid - order.paid_back - credit.receive;
    credit.open_fee = fee - order.fee_back - credit.fee;
    credit.balance = order.booked - cumulative;
    credit.closed = closed;
    *result = credit;
    return CY_OK;
}
