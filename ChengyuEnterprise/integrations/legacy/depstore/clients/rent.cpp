#include "textio.hpp"

#include <cmath>
#include <iomanip>

namespace {
double decimal(const std::string& value)
{
    char *end = 0;
    const char *first = value.c_str();
    errno = 0;
    const double amount = std::strtod(first, &end);
    if (errno == ERANGE || end == first || *end)
        throw dp::Error("expected a currency amount: " + value);
    return amount;
}

double estimate(const std::vector<double>& amounts, double rate)
{
    double gross = 0;
    for (size_t i = 0; i < amounts.size(); ++i)
        gross += amounts[i];
    return gross * rate * 100.0;
}

void settle(std::istream& source, std::ostream& report)
{
    const dp::Rows statements = dp::read(source, 3);
    std::vector<double> slips;
    report << "counter\treceipts\trent\n";
    for (size_t line = 0; line < statements.size(); ++line) {
        const dp::Fields& row = statements[line];
        const double rate = dp::small(row[1]) / 10000.0;
        slips.clear();
        for (size_t i = 2; i < row.size(); ++i)
            slips.push_back(decimal(row[i]));
        const double result = std::round(estimate(slips, rate));
        report << row[0] << '\t' << slips.size() << '\t'
               << std::fixed << std::setprecision(0) << result << '\n';
    }
}
}

int main()
{
    try {
        settle(std::cin, std::cout);
        return 0;
    } catch (const std::exception& error) {
        return dp::failure(error);
    }
}
