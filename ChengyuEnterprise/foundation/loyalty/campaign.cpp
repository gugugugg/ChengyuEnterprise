#include <algorithm>
#include <map>
#include <set>
#include <sstream>
#include <string>
#include <vector>
#include "cy/campaign.h"
#include "tinyxml.h"

namespace catalogue {

using Table = std::map<std::string, std::string>;

struct Record {
    std::string key;
    std::string caption;
    Table fields;
    std::vector<std::pair<std::string, std::string>> sections;
    std::vector<std::string> notes;
    int row = 0;
};

static std::string attribute(const TiXmlElement& node, const char *key)
{
    const char *name = node.Attribute(key);
    return name ? std::string(name) : std::string();
}

static void read_attributes(const TiXmlElement& node, Table& fields)
{
    for (const auto *column = node.FirstAttribute(); column; column = column->Next()) {
        const std::string name = column->Name();
        if (name != "code" && name != "name" && name != "template")
            fields[name] = column->Value();
    }
}

static std::vector<std::string> parts(const std::string& source)
{
    std::vector<std::string> out;
    std::istringstream in(source);
    std::string field;
    while (std::getline(in, field, ',')) {
        const auto first = field.find_first_not_of(" \r\n\t");
        if (first == std::string::npos)
            continue;
        const auto last = field.find_last_not_of(" \r\n\t");
        out.emplace_back(field.substr(first, last - first + 1));
    }
    return out;
}

class Reader {
public:
    Reader(cy_book_receiver sink, void *context)
        : sink_(sink), target_(context)
    {
    }

    cy_status read(const TiXmlElement& book, int32_t *failed)
    {
        const auto name = std::string(book.Value());
        if (name != "campaigns" && name != "Offers")
            return CY_UNSUPPORTED;
        if (!send(0, CY_BOOK_NAME, attribute(book, "name"), attribute(book, "revision")))
            return CY_INCOMPLETE;
        for (const auto *row = book.FirstChildElement(); row; row = row->NextSiblingElement()) {
            if (std::string(row->Value()) == "template") {
                Table defaults;
                read_attributes(*row, defaults);
                templates_[attribute(*row, "code")] = defaults;
            }
        }

        for (const auto *row = book.FirstChildElement(); row; row = row->NextSiblingElement()) {
            const std::string kind = row->Value();
            if (kind == "template")
                continue;
            *failed = row->Row();
            if (kind != "offer" && kind != "Rule")
                return CY_UNSUPPORTED;
            Record record;
            auto status = decode(*row, record);
            if (status != CY_OK)
                return status;
            if (!keys_.insert(record.key).second)
                return CY_DUPLICATED;
            if (!publish(record))
                return CY_INCOMPLETE;
        }

        *failed = 0;
        return CY_OK;
    }

private:
    static void column_alias(Table& fields, const std::string& old, const std::string& canonical)
    {
        const auto found = fields.find(old);
        if (found == fields.end())
            return;
        if (!fields.count(canonical))
            fields[canonical] = found->second;
        fields.erase(found);
    }

    cy_status decode(const TiXmlElement& node, Record& row)
    {
        row.key = attribute(node, "code");
        row.caption = attribute(node, "name");
        row.row = node.Row();
        if (row.key.empty())
            return CY_BAD_ENTRY;
        const auto base = attribute(node, "template");
        if (!base.empty()) {
            const auto found = templates_.find(base);
            if (found == templates_.end())
                return CY_NOT_FOUND;
            row.fields = found->second;
        }
        read_attributes(node, row.fields);

        for (const auto *child = node.FirstChildElement(); child; child = child->NextSiblingElement()) {
            const std::string kind = child->Value();
            if (kind == "note") {
                if (child->GetText())
                    row.notes.push_back(child->GetText());
            } else if (kind == "benefit" || kind == "period" || kind == "limits") {
                read_attributes(*child, row.fields);
            } else if (kind == "scope" || kind == "exclude") {
                const std::string prefix = kind == "exclude" ? "except_" : "";
                for (const auto *a = child->FirstAttribute(); a; a = a->Next()) {
                    for (const auto& token : parts(a->Value()))
                        row.sections.emplace_back(prefix + a->Name(), token);
                }
            } else if (kind == "Codes") {
                const auto group = attribute(*child, "kind");
                const auto *text = child->GetText();
                if (text) {
                    for (const auto& token : parts(text))
                        row.sections.emplace_back(group, token);
                }
            } else {
                return CY_UNSUPPORTED;
            }
        }

        column_alias(row.fields, "from", "starts");
        column_alias(row.fields, "through", "ends");
        column_alias(row.fields, "value", "amount");
        column_alias(row.fields, "groupNo", "group");
        column_alias(row.fields, "required", "threshold");
        return CY_OK;
    }

    bool send(int32_t index, int32_t event, const std::string& key, const std::string& value) const
    {
        return sink_(target_, index, event, key.c_str(), value.c_str()) == 0;
    }

    bool publish(const Record& record)
    {
        ++next_;
        if (!send(next_, CY_DETAIL, record.key, record.caption))
            return false;
        for (const auto& field : record.fields) {
            if (!send(next_, CY_OPTION, field.first, field.second))
                return false;
        }
        for (const auto& section : record.sections) {
            if (!send(next_, CY_SECTION, section.first, section.second))
                return false;
        }
        for (const auto& note : record.notes) {
            if (!send(next_, CY_NOTE, "", note))
                return false;
        }
        return send(next_, CY_END_DETAIL, record.key, std::to_string(record.row));
    }

    cy_book_receiver sink_;
    void *target_;
    int32_t next_ = 0;
    std::set<std::string> keys_;
    std::map<std::string, Table> templates_;
};

} // namespace catalogue

cy_status cy_campaign_book(
    const char *document, cy_book_receiver receiver, void *user, int32_t *line
)
{
    TiXmlDocument source;
    source.Parse(document, nullptr, TIXML_ENCODING_UTF8);
    if (source.Error()) {
        *line = source.ErrorRow();
        return CY_BAD_ENTRY;
    }
    const auto *root = source.RootElement();
    if (!root)
        return CY_NOT_FOUND;

    catalogue::Reader reader(receiver, user);
    return reader.read(*root, line);
}
