#ifndef DP_TEXT_IO_HPP
#define DP_TEXT_IO_HPP

#include <cerrno>
#include <climits>
#include <cstdlib>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

namespace dp {
typedef std::vector<std::string> Fields;
typedef std::vector<Fields> Rows;

class Error: public std::runtime_error {
public:
    explicit Error(const std::string& why)
        : std::runtime_error(why) {}
};

inline std::string form(long long amount)
{
    std::ostringstream result;
    result << amount;
    return result.str();
}

inline long long number(const std::string& text)
{
    const char *start = text.c_str();
    char *end = 0;
    errno = 0;
    const long long value = std::strtoll(start, &end, 10);
    if (errno == ERANGE || end == start || *end)
        throw Error("expected a whole number, received '" + text + "'");
    return value;
}

inline int small(const std::string& text)
{
    const long long value = number(text);
    if (value > INT_MAX || value < INT_MIN)
        throw Error("value exceeds the counter register");
    return static_cast<int>(value);
}

inline std::string cleaned(const std::string& line)
{
    std::string value(line);
    const char blank[] = " \f\r\n\v";
    const std::string::size_type first = value.find_first_not_of(blank);
    if (first == std::string::npos)
        return "";
    const std::string::size_type last = value.find_last_not_of(blank);
    return value.substr(first, last - first + 1);
}

inline Fields separate(std::string line, char separator = '\t')
{
    Fields fields;
    std::string::size_type start = 0;
    std::string::size_type end = line.find(separator);
    while (end != std::string::npos) {
        fields.push_back(cleaned(line.substr(start, end - start)));
        start = end + 1;
        end = line.find(separator, start);
    }
    fields.push_back(cleaned(line.substr(start)));
    return fields;
}

inline Rows read(std::istream& source, size_t minimum)
{
    std::string line;
    Rows rows;
    while (std::getline(source, line)) {
        if (rows.empty() && line.compare(0, 3, "\xEF\xBB\xBF") == 0)
            line = line.substr(3);
        if (cleaned(line).empty())
            continue;
        const Fields row = separate(line);
        if (row.size() < minimum)
            throw Error("not enough fields on record " + form(rows.size() + 1));
        rows.push_back(row);
    }
    return rows;
}

inline std::string literal(const std::string& value)
{
    std::string result = "\"";
    for (size_t n = 0; n < value.size(); ++n) {
        const char symbol = value[n];
        if (symbol == '"' || symbol == '\\')
            result.push_back('\\');
        result.push_back(symbol);
    }
    result.push_back('"');
    return result;
}

inline void introduce(std::ostream& out, const char *symbol, const char *type, const char *name)
{
    out << "#ifndef " << symbol << '\n'
        << "#define " << symbol << '\n'
        << "#include \"DPCatalog.h\"\n\n"
        << "static const struct " << type << ' ' << name << "[] = {\n";
}

inline void finish(std::ostream& out)
{
    out << "};\n#endif\n";
}

inline void field(std::ostream& out, const std::string& value, bool last = false)
{
    out << value << (last ? '\n' : '\t');
}

inline int failure(const std::exception& error)
{
    std::cerr << "DPStore: " << error.what() << '\n';
    return 2;
}

} // namespace dp

#endif
