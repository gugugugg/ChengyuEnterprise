#include "textio.hpp"
#include "DPColumns.h"

#include <map>

namespace {
void compile(std::istream& source, std::ostream& out)
{
    const dp::Rows rows = dp::read(source, 3);
    typedef std::map<std::string, dp::Fields> Index;
    Index captions;
    for (size_t n = 0; n < rows.size(); ++n) {
        if (rows[n][1].empty() || rows[n][2].empty())
            throw dp::Error("both display and paper titles are required");
        captions[rows[n][0]] = rows[n];
    }
    dp::introduce(out, "DP_HEADER_DP_HEADINGS", "dp_heading", "dp_headings");
    for (size_t n = 0; n < DP_COUNT(dp_columns); ++n) {
        const dp_column& col = dp_columns[n];
        Index::const_iterator i = captions.find(col.key);
        if (i == captions.end())
            throw dp::Error("no paper title for " + std::string(col.key));
        const dp::Fields& fields = i->second;
        out << "    {" << dp::literal(fields[0]) << ", " << dp::literal(fields[1])
            << ", " << dp::literal(fields[2]) << "},\n";
    }
    dp::finish(out);
}
}

int main()
{
    try {
        compile(std::cin, std::cout);
        return 0;
    } catch (const std::exception& ex) {
        return dp::failure(ex);
    }
}
