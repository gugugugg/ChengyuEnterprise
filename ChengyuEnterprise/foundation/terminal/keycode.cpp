#include "cy/priceboard.h"

#include <algorithm>
#include <cstdint>
#include <cstring>
#include <limits>
#include <map>
#include <set>
#include <string>
#include <tuple>
#include <vector>

namespace {

class Panel {
public:
    explicit Panel(const cy_panel& spec) : spec_(spec) {}

    bool layout()
    {
        if (spec_.pages <= 0 || spec_.rows <= 0 || spec_.columns <= 0 || spec_.first_key < 0)
            return false;
        const int64_t stride = int64_t(spec_.columns) * spec_.rows;
        if (stride > std::numeric_limits<int32_t>::max())
            return false;
        const int64_t end = spec_.first_key + stride * spec_.pages - 1;
        if (end >= std::numeric_limits<int32_t>::max())
            return false;
        stride_ = static_cast<int32_t>(stride);
        first_ = spec_.first_key;
        last_ = static_cast<int32_t>(end);
        return true;
    }

    void department(const cy_panel_area& area)
    {
        sections_[area.department] = area;
    }

    void lock(int32_t cell)
    {
        used_.insert(cell);
    }

    bool marked(int32_t cell) const
    {
        return used_.count(cell) != 0;
    }

    bool free(int32_t cell, int32_t span, int32_t lower, int32_t upper) const
    {
        if (cell < lower || cell > upper || span <= 0 || span > upper - cell + 1)
            return false;
        int32_t column = (cell - first_) % spec_.columns;
        if (spec_.columns - column < span)
            return false;
        for (int32_t i = 0; i < span; ++i) {
            if (marked(cell + i))
                return false;
        }
        return true;
    }

    void commit(int32_t cell, int32_t span, int32_t result, cy_key_plan& plan)
    {
        const int32_t position = cell - first_;
        plan.first = cell;
        plan.last = cell + span - 1;
        plan.page = position / stride_ + 1;
        plan.row = (position % stride_) / spec_.columns + 1;
        plan.column = position % spec_.columns + 1;
        plan.result = result;
        for (int32_t i = cell; i <= plan.last; ++i)
            lock(i);
    }

    bool place(const cy_product_key& key, cy_key_plan& order, bool fixed)
    {
        int32_t first = first_;
        int32_t last = last_;
        const auto scope = sections_.find(key.department);
        if (scope != sections_.end()) {
            first = std::max(first, scope->second.first);
            last = std::min(last, scope->second.last);
        }

        const int32_t requested = key.desired;
        if (requested >= 0 && free(requested, key.width, first, last)) {
            commit(requested, key.width, CY_KEY_REQUESTED, order);
            return true;
        }
        if (fixed && requested >= 0) {
            order.result = CY_KEY_LOCKED;
            return true;
        }
        if (key.current >= 0 && (spec_.preserve || fixed) &&
            free(key.current, key.width, first, last)) {
            commit(key.current, key.width, CY_KEY_RETAINED, order);
            return true;
        }
        if (fixed) {
            order.result = CY_KEY_LOCKED;
            return true;
        }
        for (int32_t cell = first; cell <= last; ++cell) {
            if (free(cell, key.width, first, last)) {
                commit(cell, key.width, key.current < 0 ? CY_KEY_NEW : CY_KEY_MOVED, order);
                return true;
            }
        }
        order.result = CY_KEY_NO_SPACE;
        return false;
    }

private:
    const cy_panel& spec_;
    int32_t first_ = 0;
    int32_t last_ = 0;
    int32_t stride_ = 0;
    std::set<int32_t> used_;
    std::map<int32_t, cy_panel_area> sections_;
};

static int group_rank(const cy_product_key& row)
{
    if (row.locked)
        return 0;
    if (row.desired >= 0)
        return 1;
    return 2;
}

static std::string upper_alnum(const char *source)
{
    std::string result;
    for (const unsigned char *p = reinterpret_cast<const unsigned char *>(source); *p; ++p) {
        if (*p >= 'a' && *p <= 'z')
            result += char(*p - 'a' + 'A');
        else if ((*p >= 'A' && *p <= 'Z') || (*p >= '0' && *p <= '9'))
            result += char(*p);
    }
    return result;
}

} // namespace

cy_status cy_panel_keys(
    const cy_panel *panel, const cy_panel_area *areas, size_t groups,
    const int32_t *reserved, size_t locks,
    const cy_product_key *products, size_t count, cy_key_plan *result
)
{
    try {
        Panel keyboard(*panel);
        if (!keyboard.layout())
            return CY_BAD_ENTRY;
        for (size_t i = 0; i < groups; ++i)
            keyboard.department(areas[i]);
        for (size_t i = 0; i < locks; ++i)
            keyboard.lock(reserved[i]);

        std::vector<size_t> work;
        for (size_t i = 0; i < count; ++i) {
            result[i] = cy_key_plan();
            if (products[i].enabled)
                work.push_back(i);
            else
                result[i].result = CY_KEY_OFFLINE;
        }
        std::stable_sort(work.begin(), work.end(), [products](size_t left, size_t right) {
            const auto& a = products[left];
            const auto& b = products[right];
            if (group_rank(a) != group_rank(b))
                return group_rank(a) < group_rank(b);
            if (a.route != b.route)
                return a.route < b.route;
            if (a.tickets != b.tickets)
                return a.tickets > b.tickets;
            return a.product < b.product;
        });

        std::set<int32_t> placed;
        for (const auto index : work) {
            const auto& product = products[index];
            if (placed.count(product.product)) {
                result[index].result = CY_KEY_DUPLICATE;
                continue;
            }
            if (keyboard.place(product, result[index], product.locked != 0))
                placed.insert(product.product);
        }
        return CY_OK;
    } catch (const std::bad_alloc&) {
        return CY_CAPACITY;
    }
}

cy_status cy_short_code(
    const char *sku, const char *letters, int32_t digits,
    char *output, size_t capacity
)
{
    try {
        if (digits <= 0)
            return CY_BAD_ENTRY;
        const size_t width = static_cast<size_t>(digits);
        const std::string key = upper_alnum(sku);
        std::string head = upper_alnum(letters);
        if (head.empty())
            head = key.substr(0, key.find_first_of("0123456789"));
        const size_t end = key.find_last_not_of("0123456789");
        std::string serial = end == std::string::npos ? key : key.substr(end + 1);
        if (serial.size() > width)
            serial = serial.substr(serial.size() - width);
        if (head.size() + width >= capacity)
            return CY_CAPACITY;
        head.append(width - serial.size(), '0');
        head += serial;
        std::memcpy(output, head.c_str(), head.size() + 1);
        return CY_OK;
    } catch (const std::bad_alloc&) {
        return CY_CAPACITY;
    }
}
