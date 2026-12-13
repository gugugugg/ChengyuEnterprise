#include "textio.hpp"
#include "DPStore.h"

#include <cstring>

namespace {
int command_delta(const std::string& text)
{
    if (text.size() != 2)
        throw dp::Error("a rate command is a two-digit hexadecimal field");
    char *end = 0;
    const long value = std::strtol(text.c_str(), &end, 16);
    if (!end || *end || value < 0 || value > 255)
        throw dp::Error("invalid hexadecimal adjustment");
    const unsigned char encoded = static_cast<unsigned char>(value);
    char adjustment;
    std::memcpy(&adjustment, &encoded, 1);
    return adjustment;
}

void recalculate(const dp::Rows& rows)
{
    std::cout << "counter\teffective_bp\tcharge\tpayable\n";
    for (size_t n = 0; n < rows.size(); ++n) {
        const dp::Fields& col = rows[n];
        DP_TILL base = {};
        base.sales = dp::number(col[1]);
        const int fee = dp::small(col[2]);
        if (fee < 0 || fee > 10000)
            throw dp::Error("contract rate outside the settlement range");
        base.commission_bp = fee + command_delta(col[3]);
        DP_SETTLEMENT result = {};
        if (dp_bill(&base, &result) != DP_DONE)
            throw dp::Error("change outside the settlement range");
        std::cout << col[0] << '\t' << base.commission_bp << '\t'
                  << result.commission << '\t' << result.payable << '\n';
    }
}
}

int main()
{
    try {
        recalculate(dp::read(std::cin, 4));
        return 0;
    } catch (const std::exception& error) {
        return dp::failure(error);
    }
}
