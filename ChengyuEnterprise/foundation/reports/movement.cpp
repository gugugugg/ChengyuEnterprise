#include "cy/parcel.h"

#include <algorithm>
#include <cstdint>
#include <limits>
#include <new>
#include <stdexcept>
#include <vector>

namespace transfer {

typedef int64_t Money;
typedef __int128 Wide;
typedef Money cy_movement::*Column;
typedef uint32_t cy_distribution::*Weight;

Money narrow(Wide value)
{
    if (value < INT64_MIN || value > INT64_MAX)
        throw std::overflow_error("range of a movement");
    return static_cast<Money>(value);
}

Money absolute(Money value)
{
    return value >= 0 ? value : narrow(-static_cast<Wide>(value));
}

struct Share {
    int64_t id;
    uint32_t weight;
    int32_t priority;
    Money minimum;
    Money maximum;
    Money assigned;
    Money proposed;
    Wide remainder;

    Share(const cy_distribution& term, Weight field, bool bounded)
        : id(term.id), weight(term.*field), priority(term.priority),
          minimum(bounded ? term.guaranteed : 0),
          maximum(bounded && term.cap > 0 ? term.cap : INT64_MAX),
          assigned(0), proposed(0), remainder(0)
    {
        if (!weight)
            weight = term.share;
    }

    Money space() const
    {
        return maximum - assigned;
    }

    bool participates() const
    {
        return weight && space();
    }

    void floor(Money& source)
    {
        const Money value = std::min(source, minimum);
        source -= value;
        assigned = value;
    }

    void estimate(Money amount, Wide total)
    {
        Wide part = static_cast<Wide>(amount) * weight;
        proposed = narrow(part / total);
        remainder = part % total;
    }

    Money settle()
    {
        const Money value = std::min(space(), proposed);
        assigned += value;
        return value;
    }
};

class Schedule {
    std::vector<Share> rows_;
    std::vector<size_t> priority_;
    std::vector<size_t> active_;
    Money available_;
    const Money direction_;

    void reserve()
    {
        std::stable_sort(priority_.begin(), priority_.end(), [this](size_t left, size_t right) {
            return rows_[left].priority > rows_[right].priority;
        });
        for (size_t index : priority_) {
            rows_[index].floor(available_);
            if (!available_)
                return;
        }
    }

    bool distribute()
    {
        Wide weight = 0;
        active_.clear();
        for (size_t index : priority_) {
            const Share& row = rows_[index];
            if (row.participates()) {
                weight += row.weight;
                active_.push_back(index);
            }
        }
        if (!weight)
            return false;

        bool full = false;
        for (size_t index : active_) {
            Share& row = rows_[index];
            row.estimate(available_, weight);
            if (row.proposed > row.space())
                full = true;
        }
        if (full) {
            for (size_t index : active_) {
                Share& row = rows_[index];
                if (row.proposed > row.space())
                    available_ -= row.settle();
            }
            return true;
        }

        for (size_t index : active_)
            available_ -= rows_[index].settle();

        std::stable_sort(active_.begin(), active_.end(), [this](size_t left, size_t right) {
            return rows_[left].remainder > rows_[right].remainder;
        });
        for (size_t index : active_) {
            if (!available_)
                break;
            Share& row = rows_[index];
            if (!row.space())
                continue;
            ++row.assigned;
            --available_;
        }
        return true;
    }

public:
    Schedule(Money value, const cy_distribution *terms, size_t count, Weight field, bool bounded)
        : available_(absolute(value)), direction_(value < 0 ? -1 : 1)
    {
        rows_.reserve(count);
        priority_.reserve(count);
        active_.reserve(count);
        for (size_t i = 0; i < count; ++i) {
            rows_.emplace_back(terms[i], field, bounded);
            priority_.push_back(i);
        }
    }

    Money allocate(Column field, cy_apportioned *result)
    {
        reserve();
        while (available_ && distribute()) {
        }
        for (size_t i = 0; i < rows_.size(); ++i) {
            const Share& entry = rows_[i];
            result[i].id = entry.id;
            result[i].parts.*field = direction_ * entry.assigned;
            if (field == &cy_movement::sales) {
                result[i].guaranteed = entry.minimum && entry.assigned >= entry.minimum;
                result[i].capped = entry.maximum < INT64_MAX && entry.assigned == entry.maximum;
            }
        }
        return available_ * direction_;
    }
};

struct Assignment {
    Column field;
    Weight weight;
    bool bounded;
};

const Assignment columns[] = {
    {&cy_movement::sales, &cy_distribution::share, true},
    {&cy_movement::refunds, &cy_distribution::refund_share, false},
    {&cy_movement::cost, &cy_distribution::cost_share, false},
    {&cy_movement::tickets, &cy_distribution::customer_share, false},
    {&cy_movement::fee, &cy_distribution::share, false},
    {&cy_movement::retention, &cy_distribution::share, false}
};

cy_status split(
    const cy_movement& source, const cy_distribution *rules, size_t count,
    cy_apportioned *result, cy_movement& rest
)
{
    for (size_t i = 0; i < count; ++i) {
        const cy_distribution& rule = rules[i];
        if (rule.guaranteed < 0 || rule.cap < 0 || (rule.cap && rule.cap < rule.guaranteed))
            return CY_BAD_ENTRY;
    }
    for (const auto& column : columns) {
        Schedule schedule(
            source.*(column.field), rules, count, column.weight,
            column.bounded && source.sales > 0
        );
        rest.*(column.field) = schedule.allocate(column.field, result);
    }
    for (size_t i = 0; i < count; ++i) {
        const auto& data = result[i].parts;
        const Wide net = static_cast<Wide>(data.sales) - data.refunds;
        result[i].balance = narrow(net - data.fee - data.retention);
        result[i].margin = narrow(net - data.cost);
        result[i].profit = narrow(net - data.cost - data.fee);
    }
    return CY_OK;
}
} // namespace transfer

cy_status cy_movements_split(
    const cy_movement *source, const cy_distribution *terms, size_t count,
    cy_apportioned *parts, cy_movement *unplaced
)
{
    try {
        return transfer::split(*source, terms, count, parts, *unplaced);
    } catch (const std::bad_alloc&) {
        return CY_CAPACITY;
    } catch (const std::overflow_error&) {
        return CY_CAPACITY;
    }
}
