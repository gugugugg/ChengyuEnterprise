#include <algorithm>
#include <cctype>
#include <cstdlib>
#include <cstring>
#include <sstream>
#include <string>
#include <vector>

#include "cy/clubcard.h"

namespace cards {

using Line = std::vector<std::string>;

static std::string remove_padding(const std::string& raw)
{
    auto first = raw.find_first_not_of(" \t\r\n");
    if (first == std::string::npos)
        return "";
    auto last = raw.find_last_not_of(" \t\r\n");
    return raw.substr(first, last - first + 1);
}

static bool decode(const std::string& line, char field, Line& data)
{
    bool quoted = false;
    std::string value;
    for (size_t i = 0; i < line.size(); ++i) {
        const char ch = line[i];
        if (ch == '"') {
            if (quoted && i + 1 < line.size() && line[i + 1] == '"') {
                ++i;
                value.push_back('"');
            } else {
                quoted = !quoted;
            }
        } else if (!quoted && ch == field) {
            data.emplace_back(remove_padding(value));
            value.clear();
        } else {
            value.push_back(ch);
        }
    }
    data.emplace_back(remove_padding(value));
    return !quoted;
}

static int action_code(const std::string& text, int revision)
{
    if (revision == 1) {
        if (text == "V")
            return CY_CARD_VISIT;
        if (text == "L")
            return CY_CARD_LEVEL;
        if (text == "C")
            return CY_CARD_CREDIT;
        if (text == "D")
            return CY_CARD_DEBIT;
        if (text == "S")
            return CY_CARD_STATUS;
    }
    if (text == "visit")
        return CY_CARD_VISIT;
    if (text == "grade")
        return CY_CARD_LEVEL;
    if (text == "points")
        return CY_CARD_CREDIT;
    if (text == "redeem")
        return CY_CARD_DEBIT;
    if (text == "state")
        return CY_CARD_STATUS;
    return 0;
}

static bool digits(const std::string& text)
{
    return !text.empty() && std::all_of(text.begin(), text.end(), [](char value) {
        return value >= '0' && value <= '9';
    });
}

static std::string business_date(std::string stamp)
{
    if (stamp.size() == 8 && digits(stamp))
        stamp = stamp.substr(0, 4) + "-" + stamp.substr(4, 2) + "-" + stamp.substr(6, 2);
    if (stamp.size() == 10 && stamp[4] == '/' && stamp[7] == '/') {
        stamp[4] = '-';
        stamp[7] = '-';
    }
    return stamp;
}

struct Movement {
    int kind;
    std::string number;
    std::string location;
    std::string stamp;
    int64_t value;
    std::string text;

    bool from_columns(const Line& parts, int revision)
    {
        if (parts.size() < 5)
            return false;

        if (revision == 1) {
            stamp = business_date(parts[0]);
            kind = action_code(parts[1], revision);
            location = parts[2];
            number = parts[3];
        } else {
            location = parts[0];
            number = parts[1];
            stamp = business_date(parts[2]);
            kind = action_code(parts[3], revision);
        }

        if (!kind || number.empty() || location.empty() || stamp.size() != 10)
            return false;

        auto amount = parts[4];
        if (kind == CY_CARD_STATUS) {
            if (amount == "open" || amount == "A")
                value = 1;
            else if (amount == "freeze" || amount == "F")
                value = 0;
            else
                return false;
        } else {
            if (kind == CY_CARD_DEBIT && amount.size() && amount.front() == '-')
                amount = amount.substr(1);
            if (!digits(amount) || amount.size() > 12)
                return false;
            value = std::strtoll(amount.c_str(), nullptr, 10);
        }
        text = parts.size() >= 6 ? parts[5] : std::string();
        return true;
    }
};

class Batch {
public:
    Batch(int layout, cy_card_push flow, void *context, cy_card_batch& totals)
        : revision_(layout), flow_(flow), opaque_(context), totals_(totals)
    {
    }

    cy_status dispatch(const char *text, int32_t& failed)
    {
        std::istringstream stream(text);
        std::string raw;
        const char separator = revision_ == 1 ? '|' : ',';
        while (std::getline(stream, raw)) {
            ++totals_.lines;
            raw = remove_padding(raw);
            if (raw.empty() || raw[0] == '#' || raw.find("store,card,") == 0) {
                ++totals_.skipped;
                continue;
            }

            Line columns;
            Movement item;
            if (!decode(raw, separator, columns) || !item.from_columns(columns, revision_)) {
                failed = static_cast<int32_t>(totals_.lines);
                return CY_BAD_ENTRY;
            }

            int32_t code = flow_(opaque_, static_cast<size_t>(totals_.lines),
                item.kind, item.number.c_str(), item.location.c_str(),
                item.stamp.c_str(), item.value, item.text.c_str());
            if (code) {
                failed = static_cast<int32_t>(totals_.lines);
                return CY_INCOMPLETE;
            }
            tally(item);
        }
        return CY_OK;
    }

private:
    void tally(const Movement& item)
    {
        ++totals_.transactions;
        if (item.kind == CY_CARD_CREDIT)
            totals_.earned += item.value;
        else if (item.kind == CY_CARD_DEBIT)
            totals_.used += item.value;
        else if (item.kind != CY_CARD_VISIT)
            ++totals_.corrections;
    }

    const int revision_;
    cy_card_push flow_;
    void *opaque_;
    cy_card_batch& totals_;
};

} // namespace cards

cy_status cy_read_card_batch(
    const char *text, int32_t revision, cy_card_push flow, void *context,
    cy_card_batch *summary, int32_t *bad_line
)
{
    if (revision != 1 && revision != 2)
        return CY_UNSUPPORTED;
    *bad_line = 0;
    std::memset(summary, 0, sizeof *summary);
    cards::Batch batch(revision, flow, context, *summary);
    return batch.dispatch(text, *bad_line);
}
