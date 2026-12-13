#include <algorithm>
#include <cstring>
#include "cy/salesbook.h"

namespace floorbook {

class Agreement {
public:
    explicit Agreement(const cy_statement& terms)
        : terms_(terms)
    {
    }

    cy_amount view(cy_amount base) const
    {
        if (terms_.mode == CY_CONCESSION)
            return cy_mul_ratio(base, 1000, 1037);
        return base;
    }

    cy_amount threshold(
        cy_amount basis, const cy_statement_tier *steps, size_t length, cy_amount *pieces
    ) const
    {
        size_t selected = 0;
        for (size_t i = 0; i < length; ++i) {
            if (basis <= steps[i].after)
                break;
            selected = i;
        }
        cy_amount fee = cy_mul_ratio(basis, steps[selected].rate_bp, CY_BASIS);
        pieces[selected] = fee;
        return fee;
    }

    cy_amount graduated(
        cy_amount basis, const cy_statement_tier *steps, size_t length, cy_amount *pieces
    ) const
    {
        cy_amount fee = 0;
        for (size_t i = 0; i < length && basis > steps[i].after; ++i) {
            cy_amount through = basis;
            if (i + 1 < length)
                through = std::min(through, steps[i + 1].after);
            const cy_amount span = through - steps[i].after;
            pieces[i] = cy_mul_ratio(span, steps[i].rate_bp, CY_BASIS);
            fee += pieces[i];
        }
        return fee;
    }

    void finalize(cy_statement_result& result) const
    {
        if (result.basis > 0) {
            if (result.fee < terms_.minimum) {
                result.floor_difference = terms_.minimum - result.fee;
                result.fee = terms_.minimum;
            }
            if (terms_.cap && result.fee > terms_.cap) {
                result.waived = result.fee - terms_.cap;
                result.fee = terms_.cap;
            }
        }

        result.recovered_tax = cy_mul_ratio(result.fee, terms_.tax_bp, CY_BASIS + terms_.tax_bp);
        result.reserve = cy_mul_ratio(std::max<cy_amount>(result.basis, 0),
            terms_.withholding_bp, CY_BASIS);
        const cy_amount proceeds = result.basis - result.fee - result.reserve;
        result.unearned = std::min(std::max<cy_amount>(proceeds, 0), terms_.advance);
        result.channel = result.fee + result.reserve + result.unearned;
        result.net = proceeds - result.unearned + terms_.guarantee;
    }

private:
    const cy_statement& terms_;
};

} // namespace floorbook

static bool valid_commission(const cy_statement& terms)
{
    return terms.rate_bp >= 0 && terms.rate_bp <= CY_BASIS &&
        terms.tax_bp >= 0 && terms.tax_bp <= CY_BASIS &&
        terms.withholding_bp >= 0 && terms.withholding_bp <= CY_BASIS &&
        terms.minimum >= 0 && terms.minimum <= 999999999999LL &&
        terms.allowance >= 0 && terms.allowance <= 999999999999LL &&
        terms.guarantee >= 0 && terms.guarantee <= 999999999999LL &&
        terms.advance >= 0 && (!terms.cap || terms.cap >= terms.minimum);
}

cy_status cy_counter_statement(
    const cy_statement *contract, cy_amount sales, const cy_statement_tier *tiers,
    size_t count, cy_amount *pieces, cy_statement_result *result
)
{
    if (!valid_commission(*contract) || sales < -99999999999999LL || sales > 99999999999999LL)
        return CY_BAD_ENTRY;
    for (size_t i = 0; i < count; ++i) {
        if (tiers[i].rate_bp < 0 || tiers[i].rate_bp > CY_BASIS)
            return CY_BAD_ENTRY;
        if (i && tiers[i - 1].after >= tiers[i].after)
            return CY_INCONSISTENT;
        if (!i && tiers[i].after)
            return CY_INCONSISTENT;
        pieces[i] = 0;
    }

    std::memset(result, 0, sizeof *result);
    floorbook::Agreement agreement(*contract);
    result->reported = sales;
    result->basis = agreement.view(sales);
    cy_amount chargeable = result->basis;
    if (chargeable > 0)
        chargeable -= std::min(chargeable, contract->allowance);

    if (count && chargeable > 0) {
        if (contract->calculation == 1)
            result->fee = agreement.threshold(chargeable, tiers, count, pieces);
        else
            result->fee = agreement.graduated(chargeable, tiers, count, pieces);
    } else {
        result->fee = cy_mul_ratio(chargeable, contract->rate_bp, CY_BASIS);
    }
    agreement.finalize(*result);
    return CY_OK;
}
