#include "textio.hpp"
#include "DPBands.h"

#include <algorithm>

namespace {
bool match(const dp_contract& band, const std::string& selected)
{
    return selected.empty() || selected == band.code;
}

bool export_terms(std::ostream& report, const std::string& choice)
{
    bool emitted = false;
    report << "code\ttitle\tcommission_bp\thold_bp\tdelay\thold_days\tminimum\n";
    for (size_t index = 0; index < DP_COUNT(dp_contracts); ++index) {
        const dp_contract& row = dp_contracts[index];
        if (!match(row, choice))
            continue;
        emitted = true;
        report << row.code << '\t' << row.title << '\t'
               << row.commission << '\t' << row.hold << '\t' << row.delay
               << '\t' << row.released << '\t' << row.minimum << '\n';
    }
    return emitted;
}
}

int main(int argc, char **argv)
{
    if (!export_terms(std::cout, argc > 1 ? argv[1] : "")) {
        std::cerr << "unknown counter contract\n";
        return 2;
    }
    return 0;
}
