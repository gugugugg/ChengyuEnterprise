#include "cy/reports.h"

#include <algorithm>
#include <cstdint>
#include <limits>
#include <map>
#include <numeric>
#include <optional>
#include <stdexcept>
#include <tuple>
#include <unordered_map>
#include <vector>

namespace {

using Number = int64_t;
using Wide = __int128;
using Index = size_t;

Number narrow(Wide value)
{
    if (value < std::numeric_limits<Number>::min() ||
        value > std::numeric_limits<Number>::max())
        throw std::overflow_error("report total");
    return static_cast<Number>(value);
}

Number rounded(Wide numerator, Wide denominator)
{
    if (!denominator)
        return 0;
    if (denominator < 0) {
        numerator = -numerator;
        denominator = -denominator;
    }
    if (numerator < 0)
        return narrow(-((-numerator + denominator / 2) / denominator));
    return narrow((numerator + denominator / 2) / denominator);
}

struct Aggregate {
    Index first;
    Index size = 0;
    Wide sales = 0;
    Wide returns = 0;
    Wide units = 0;
    Wide orders = 0;
    Wide cost = 0;

    void add(const cy_business_line& row)
    {
        ++size;
        sales += row.sales;
        returns += row.refunds;
        units += row.quantity;
        orders += row.tickets;
        cost += row.cost;
    }

    void close(cy_business_total& total) const
    {
        total.first = first;
        total.rows = size;
        total.sales = narrow(sales);
        total.refunds = narrow(returns);
        total.quantity = narrow(units);
        total.tickets = narrow(orders);
        total.cost = narrow(cost);
        total.net = narrow(sales - returns);
        total.margin = narrow(sales - returns - cost);
    }
};

Number value_of(const cy_business_total& line, int32_t metric)
{
    switch (metric) {
    case CY_METRIC_SALES:
        return line.sales;
    case CY_METRIC_RETURNS:
        return line.refunds;
    case CY_METRIC_VOLUME:
        return line.quantity;
    case CY_METRIC_TICKETS:
        return line.tickets;
    case CY_METRIC_COST:
        return line.cost;
    case CY_METRIC_NET:
        return line.net;
    case CY_METRIC_PROFIT:
        return line.margin;
    case CY_METRIC_MARGIN_BP:
        return rounded(Wide(line.margin) * CY_BASIS, line.net);
    case CY_METRIC_MEAN_TICKET:
        return rounded(line.net, line.tickets);
    default:
        return 0;
    }
}

class Ranking {
public:
    Ranking(int32_t metric, bool ascending, int32_t upper, int32_t middle)
        : metric_(metric), ascending_(ascending), upper_(upper), middle_(middle)
    {
    }

    void gather(const cy_business_total *totals, Index size)
    {
        list_.reserve(size);
        for (Index i = 0; i < size; ++i) {
            const auto value = value_of(totals[i], metric_);
            list_.emplace_back(i, value);
            denominator_ += value;
        }
    }

    void finish(cy_report_rank *output)
    {
        std::stable_sort(list_.begin(), list_.end(), [this](const auto& left, const auto& right) {
            return ascending_ ? left.second < right.second : left.second > right.second;
        });
        Wide sum = 0;
        int32_t previous = 0;
        for (Index i = 0; i < list_.size(); ++i) {
            auto& row = output[i];
            const auto [index, value] = list_[i];
            const bool same = i > 0 && value == list_[i - 1].second;
            if (!same)
                previous = static_cast<int32_t>(i + 1);
            const bool following = i + 1 < list_.size() && value == list_[i + 1].second;
            row.tied = same || following;
            row.index = index;
            row.value = value;
            row.rank = previous;
            row.proportion = rounded(Wide(value) * CY_BASIS, denominator_);
            const auto start = rounded(sum * CY_BASIS, denominator_);
            row.tier = start < upper_ ? 1 : start < middle_ ? 2 : 3;
            sum += value;
            row.running = narrow(sum);
            row.accumulated = rounded(sum * CY_BASIS, denominator_);
        }
    }

private:
    int32_t metric_;
    bool ascending_;
    int32_t upper_;
    int32_t middle_;
    Wide denominator_ = 0;
    std::vector<std::pair<Index, Number>> list_;
};

} // namespace

cy_status cy_rollup(
    const cy_business_line *lines, size_t count,
    cy_business_total *totals, size_t capacity, size_t *written
)
{
    try {
        std::unordered_map<int64_t, Index> groups;
        std::vector<Aggregate> table;
        for (Index i = 0; i < count; ++i) {
            const auto& line = lines[i];
            const auto [it, inserted] = groups.try_emplace(line.key, table.size());
            if (inserted) {
                if (table.size() >= capacity)
                    return CY_CAPACITY;
                table.push_back(Aggregate{i});
            }
            table[it->second].add(line);
        }
        for (Index i = 0; i < table.size(); ++i)
            table[i].close(totals[i]);
        *written = table.size();
        return CY_OK;
    } catch (const std::overflow_error&) {
        return CY_CAPACITY;
    } catch (const std::bad_alloc&) {
        return CY_CAPACITY;
    }
}

cy_status cy_rank_business(
    const cy_business_total *totals, size_t count, int32_t metric, int32_t ascending,
    int32_t upper, int32_t middle, cy_report_rank *ranking
)
{
    if (metric < CY_METRIC_SALES || metric > CY_METRIC_MEAN_TICKET)
        return CY_BAD_ENTRY;
    if (count > static_cast<size_t>(INT32_MAX))
        return CY_CAPACITY;
    try {
        Ranking result(metric, ascending != 0, upper, middle);
        result.gather(totals, count);
        result.finish(ranking);
        return CY_OK;
    } catch (const std::bad_alloc&) {
        return CY_CAPACITY;
    } catch (const std::overflow_error&) {
        return CY_CAPACITY;
    }
}

cy_status cy_compare_indicator(
    cy_amount current, cy_amount previous, cy_amount planned,
    cy_comparison *result
)
{
    try {
        result->current = current;
        result->prior = previous;
        result->plan = planned;
        result->variance = narrow(Wide(current) - previous);
        result->shortfall = narrow(Wide(planned) - current);
        result->achievement = rounded(Wide(current) * CY_BASIS, planned);
        result->growth = rounded(Wide(result->variance) * CY_BASIS, previous);
        result->has_prior = previous != 0;
        result->has_plan = planned != 0;
        return CY_OK;
    } catch (const std::overflow_error&) {
        return CY_CAPACITY;
    }
}
