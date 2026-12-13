#include "textio.hpp"
#include "DPController.h"
#include "DPStore.h"

#include <map>

namespace {
struct Branch {
    long long receipts;
    __int128 amount;
    __int128 returned;
    __int128 charge;
    __int128 due;

    Branch(): receipts(0), amount(0), returned(0), charge(0), due(0) {}

    void add(const DP_TILL& slip, const DP_SETTLEMENT& settlement)
    {
        ++receipts;
        amount += slip.sales;
        returned += slip.refunds;
        charge += settlement.commission;
        due += settlement.payable;
    }
};

const dp_terminal& find(const std::string& store)
{
    for (size_t i = 0; i < DP_TERMINAL_COUNT; ++i) {
        if (store == dp_terminals[i].number)
            return dp_terminals[i];
    }
    throw dp::Error("branch is not included in this installation: " + store);
}

long long as_money(__int128 amount)
{
    if (amount > LLONG_MAX || amount < LLONG_MIN)
        throw dp::Error("batch amount is too large");
    return static_cast<long long>(amount);
}

void post(std::istream& stream, std::ostream& output)
{
    typedef std::map<std::string, Branch> Ledger;
    Ledger report;
    const dp::Rows incoming = dp::read(stream, 3);
    for (size_t i = 0; i < incoming.size(); ++i) {
        const dp::Fields& receipt = incoming[i];
        const dp_terminal& desk = find(receipt[0]);
        DP_TILL till = {};
        DP_SETTLEMENT entry = {};
        till.sales = dp::number(receipt[1]);
        till.refunds = dp::number(receipt[2]);
        till.commission_bp = desk.commission;
        till.hold_bp = desk.hold;
        if (dp_bill(&till, &entry) != DP_DONE)
            throw dp::Error("unable to settle: " + receipt[0]);
        report[desk.number].add(till, entry);
    }
    output << "store\tcontract\treceipts\tsales\trefunds\tcommission\tpayable\n";
    for (Ledger::const_iterator row = report.begin(); row != report.end(); ++row) {
        const dp_terminal& desk = find(row->first);
        const Branch& value = row->second;
        output << row->first << '\t' << desk.agreement << '\t' << value.receipts
               << '\t' << as_money(value.amount) << '\t' << as_money(value.returned)
               << '\t' << as_money(value.charge) << '\t' << as_money(value.due) << '\n';
    }
}
}

int main()
{
    try {
        post(std::cin, std::cout);
        return 0;
    } catch (const std::exception& error) {
        return dp::failure(error);
    }
}
