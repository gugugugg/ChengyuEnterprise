#include <cstring>
#include <limits>
#include "cy/tariff.h"

namespace till {

enum Refusal {
    Valid = 0,
    NotStarted,
    Expired,
    WrongDay,
    OutsideHours,
    WrongMember,
    NotEnough,
    NeedsOverride,
    MissingPrice
};

class Window {
public:
    explicit Window(const cy_offer& rule) : rule_(rule) {}

    bool includes(int minute) const
    {
        if (rule_.opening == rule_.closing)
            return true;
        if (rule_.opening < rule_.closing)
            return minute >= rule_.opening && minute < rule_.closing;
        return minute >= rule_.opening || minute < rule_.closing;
    }

    Refusal active(const cy_visit& client) const
    {
        if (rule_.valid_from && client.date < rule_.valid_from)
            return NotStarted;
        if (rule_.valid_until && client.date > rule_.valid_until)
            return Expired;
        if (!(rule_.weekdays & (1 << client.weekday)))
            return WrongDay;
        if (!includes(client.minute))
            return OutsideHours;
        return Valid;
    }

private:
    const cy_offer& rule_;
};

class Tariff {
public:
    explicit Tariff(const cy_visit& at)
        : visit_(at)
    {
    }

    Refusal evaluate(const cy_offer& rule) const
    {
        const Refusal active = Window(rule).active(visit_);
        if (active != Valid)
            return active;
        if (rule.level > visit_.level)
            return WrongMember;
        if (visit_.quantity < rule.threshold)
            return NotEnough;
        if (rule.type == CY_SUPERVISOR && !visit_.manual)
            return NeedsOverride;
        if (rule.bundle_qty > 0 && visit_.quantity < rule.bundle_qty)
            return NotEnough;
        if (rule.fixed_price < 0 && rule.discount_bp <= 0 && rule.bundle_qty <= 0)
            return MissingPrice;
        return Valid;
    }

    cy_status base(cy_selection& source) const
    {
        std::memset(&source, 0, sizeof source);
        source.priority = std::numeric_limits<int32_t>::min();
        source.price = visit_.shelf_price;
        source.loose = visit_.quantity;
        cy_rate_line request;
        request.unit_price = visit_.shelf_price;
        request.qty_milli = visit_.quantity;
        request.discount_bp = 0;
        request.tax_bp = visit_.tax_bp;
        return cy_rate(&request, &source.totals);
    }

    cy_status extend(const cy_offer& rule, cy_selection& option) const
    {
        const cy_status status = base(option);
        if (status != CY_OK)
            return status;
        if (rule.discount_bp < 0 || rule.discount_bp > CY_BASIS ||
            rule.fixed_price > 9999999999LL || rule.bundle_price > 999999999LL)
            return CY_BAD_ENTRY;

        option.ticket = rule.ticket;
        option.type = rule.type;
        option.priority = rule.priority;

        if (rule.fixed_price >= 0)
            option.price = rule.fixed_price;
        if (rule.bundle_qty > 0) {
            if (rule.bundle_price < 0)
                return CY_BAD_ENTRY;
            option.sets = visit_.quantity / rule.bundle_qty;
            option.loose = visit_.quantity % rule.bundle_qty;
        }

        const cy_amount loose = cy_mul_ratio(option.price, option.loose, CY_WHOLE);
        const cy_amount amount = loose + option.sets * rule.bundle_price;
        option.totals.net = amount - cy_mul_ratio(amount, rule.discount_bp, CY_BASIS);
        option.totals.discount = option.totals.gross - option.totals.net;
        const int denominator = CY_BASIS + visit_.tax_bp;
        option.totals.tax = cy_mul_ratio(option.totals.net, visit_.tax_bp, denominator);
        option.totals.ex_tax = option.totals.net - option.totals.tax;
        return CY_OK;
    }

    static bool better(const cy_selection& old, const cy_selection& next)
    {
        if (next.type != CY_SUPERVISOR && next.totals.net > next.totals.gross)
            return false;
        if (old.priority != next.priority)
            return next.priority > old.priority;
        if (next.totals.net != old.totals.net)
            return next.totals.net < old.totals.net;
        return next.ticket < old.ticket;
    }

private:
    const cy_visit& visit_;
};

} // namespace till

static bool date_entry(const cy_visit& visit)
{
    return visit.weekday >= 0 && visit.weekday <= 6 &&
           visit.minute >= 0 && visit.minute < 1440 && visit.quantity > 0;
}

cy_status cy_choose_offer(
    const cy_visit *visit, const cy_offer *list, size_t count, cy_selection *decision
)
{
    if (!date_entry(*visit))
        return CY_BAD_ENTRY;
    till::Tariff tariff(*visit);
    cy_status status = tariff.base(*decision);
    if (status != CY_OK)
        return status;
    int match_count = 0;
    for (size_t i = 0; i < count; ++i) {
        if (tariff.evaluate(list[i]) != till::Valid)
            continue;
        cy_selection candidate;
        status = tariff.extend(list[i], candidate);
        if (status != CY_OK)
            return status;
        ++match_count;
        if (till::Tariff::better(*decision, candidate))
            *decision = candidate;
    }
    decision->matched = match_count;
    return CY_OK;
}

cy_status cy_examine_offer(
    const cy_visit *visit, const cy_offer *list, size_t count, int32_t *reasons
)
{
    if (!date_entry(*visit))
        return CY_BAD_ENTRY;
    till::Tariff tariff(*visit);
    for (size_t i = 0; i < count; ++i)
        reasons[i] = tariff.evaluate(list[i]);
    return CY_OK;
}
