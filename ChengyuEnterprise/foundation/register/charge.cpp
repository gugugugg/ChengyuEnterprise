#include <cstring>
#include "cy/register.h"

namespace till {

class Receipt {
public:
    Receipt()
    {
        std::memset(&balance_, 0, sizeof balance_);
    }

    cy_status charge(const cy_rate_line& request, cy_totals& item)
    {
        if (request.discount_bp < 0 || request.discount_bp > CY_BASIS)
            return CY_BAD_ENTRY;
        if (request.tax_bp < 0 || request.tax_bp > CY_BASIS)
            return CY_BAD_ENTRY;
        if (request.unit_price < 0 || request.unit_price > 9999999999LL)
            return CY_BAD_ENTRY;
        if (request.qty_milli < -999999999LL || request.qty_milli > 999999999LL)
            return CY_BAD_ENTRY;

        item.gross = cy_mul_ratio(request.unit_price, request.qty_milli, CY_WHOLE);
        item.discount = cy_mul_ratio(item.gross, request.discount_bp, CY_BASIS);
        item.net = item.gross - item.discount;

        const int divisor = CY_BASIS + request.tax_bp;
        item.tax = cy_mul_ratio(item.net, request.tax_bp, divisor);
        item.ex_tax = item.net - item.tax;

        balance_.gross += item.gross;
        balance_.discount += item.discount;
        balance_.net += item.net;
        balance_.tax += item.tax;
        balance_.ex_tax += item.ex_tax;
        return CY_OK;
    }

    cy_totals close() const
    {
        return balance_;
    }

private:
    cy_totals balance_;
};

} // namespace till

cy_status cy_rate(const cy_rate_line *line, cy_totals *out)
{
    till::Receipt receipt;
    return receipt.charge(*line, *out);
}

cy_status cy_extend(
    const cy_rate_line *lines, size_t count, cy_totals *detail, cy_totals *sum
)
{
    till::Receipt receipt;
    if (count > 9999)
        return CY_CAPACITY;

    for (size_t i = 0; i < count; ++i) {
        const cy_status result = receipt.charge(lines[i], detail[i]);
        if (result != CY_OK)
            return result;
    }

    *sum = receipt.close();
    return CY_OK;
}
