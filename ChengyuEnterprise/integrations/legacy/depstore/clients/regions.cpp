#include "textio.hpp"
#include "DPRegions.h"
#include "DPBands.h"

namespace {
const dp_contract& agreement(const std::string& key)
{
    for (size_t n = 0; n < DP_COUNT(dp_contracts); ++n)
        if (key == dp_contracts[n].code)
            return dp_contracts[n];
    throw dp::Error("unknown contract: " + key);
}

void report(const std::string& filter)
{
    std::cout << "area\tstore\ttitle\tcutover\tcontract\tcommission_bp\thold_bp\n";
    for (size_t i = 0; i < DP_COUNT(dp_regions); ++i) {
        const dp_region& office = dp_regions[i];
        if (filter.size() && filter != office.area && filter != office.store)
            continue;
        const std::string code(office.contract);
        const dp_contract& terms = agreement(code);
        std::cout << office.area << '\t' << office.store << '\t' << office.title
                  << '\t' << office.starts << '\t' << office.contract
                  << '\t' << terms.commission << '\t' << terms.hold << '\n';
    }
}
}

int main(int argc, char **argv)
{
    try {
        report(argc > 1 ? argv[1] : "");
        return 0;
    } catch (const std::exception& error) {
        return dp::failure(error);
    }
}
