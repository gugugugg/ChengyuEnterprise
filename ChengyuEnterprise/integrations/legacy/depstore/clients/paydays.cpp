#include "dates.hpp"
#include "DPBands.h"
#include "DPBusiness.h"

namespace {
const dp_contract& contract(const std::string& code)
{
    for (size_t i = 0; i < DP_COUNT(dp_contracts); ++i) {
        if (code == dp_contracts[i].code)
            return dp_contracts[i];
    }
    throw dp::Error("unassigned contract: " + code);
}

bool open(const dp::Day& day)
{
    for (size_t i = 0; i < DP_COUNT(dp_bank_hours); ++i) {
        if (dp_bank_hours[i].day == day.key())
            return dp_bank_hours[i].open != 0;
    }
    const int weekday = day.weekday();
    return weekday > 0 && weekday < 6;
}

std::string due(dp::Day issue, int period)
{
    issue.advance(period);
    while (!open(issue))
        issue.next();
    return issue.display();
}

void write_calendar(const dp::Rows& records)
{
    std::cout << "serial\tcontract\tissued\tpayment_day\trelease_day\n";
    for (size_t i = 0; i < records.size(); ++i) {
        const dp::Fields& row = records[i];
        const dp_contract& schedule = contract(row[1]);
        const dp::Day sale(row[2]);
        std::cout << row[0] << '\t' << schedule.code << '\t' << sale.display()
                  << '\t' << due(sale, schedule.delay) << '\t';
        if (schedule.hold)
            std::cout << due(sale, schedule.released);
        std::cout << '\n';
    }
}
}

int main()
{
    try {
        write_calendar(dp::read(std::cin, 3));
        return 0;
    } catch (const std::exception& error) {
        return dp::failure(error);
    }
}
