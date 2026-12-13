#include "textio.hpp"
#include "DPHeadings.h"
#include "DPStore.h"

#include <map>

namespace {
struct Layout {
    int offset;
    int width;
    std::string type;
    std::string key;

    Layout(const dp::Fields& line)
        : offset(dp::small(line[1])), width(dp::small(line[2])),
          type(line[3]), key(line[0]) {}

    void write(std::ostream& out) const
    {
        out << "    {" << dp::literal(key) << ", " << offset
            << ", " << width << ", '" << type[0] << "'},\n";
    }
};

bool declared(const std::string& key)
{
    for (size_t i = 0; i < DP_COUNT(dp_headings); ++i)
        if (key == dp_headings[i].key)
            return true;
    return false;
}

void compile(std::istream& source, std::ostream& out)
{
    const dp::Rows table = dp::read(source, 4);
    std::map<int, Layout> columns;
    for (size_t i = 0; i < table.size(); ++i) {
        const Layout item(table[i]);
        if (!declared(item.key))
            throw dp::Error("missing heading for " + item.key);
        if (item.type.size() != 1 || std::string("UMTIP").find(item.type) == std::string::npos)
            throw dp::Error("unknown column type for " + item.key);
        if (item.offset < 0 || item.width < 1 || item.width > DP_RECORD ||
            item.offset > DP_RECORD - item.width)
            throw dp::Error("column extends beyond the transfer record");
        if (!columns.insert(std::make_pair(item.offset, item)).second)
            throw dp::Error("reused column start for " + item.key);
    }
    dp::introduce(out, "DP_HEADER_DP_COLUMNS", "dp_column", "dp_columns");
    int cursor = 2;
    for (std::map<int, Layout>::const_iterator it = columns.begin(); it != columns.end(); ++it) {
        if (it->second.offset < cursor)
            throw dp::Error("overlap at " + it->second.key);
        it->second.write(out);
        cursor = it->second.offset + it->second.width;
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
