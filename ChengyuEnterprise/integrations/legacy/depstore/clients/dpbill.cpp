#include "textio.hpp"
#include "DPStore.h"

namespace {
DP_TILL account(const dp::Fields& values)
{
    DP_TILL row = {};
    row.sales = dp::number(values[1]);
    row.refunds = dp::number(values[2]);
    row.cost = dp::number(values[3]);
    row.commission_bp = dp::small(values[4]);
    row.hold_bp = dp::small(values[5]);
    row.tickets = values.size() > 6 ? dp::number(values[6]) : 0;
    return row;
}

void bill(const dp::Rows& orders)
{
    std::cout << "code\tnet\tmargin\tcommission\tretention\tpayable\n";
    for (size_t i = 0; i < orders.size(); ++i) {
        const DP_TILL data = account(orders[i]);
        DP_SETTLEMENT entry = {};
        const DP_STATUS result = dp_bill(&data, &entry);
        if (result != DP_DONE)
            throw dp::Error("unable to settle counter " + orders[i][0]);
        std::cout << orders[i][0] << '\t' << entry.net << '\t' << entry.margin
                  << '\t' << entry.commission << '\t' << entry.retention
                  << '\t' << entry.payable << '\n';
    }
}
}

int main()
{
    try {
        const dp::Rows rows = dp::read(std::cin, 6);
        bill(rows);
    } catch (const std::exception& error) {
        return dp::failure(error);
    }
    return 0;
}
