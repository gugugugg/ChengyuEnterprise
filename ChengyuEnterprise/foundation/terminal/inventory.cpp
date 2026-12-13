#include "cy/offline.h"

#include <algorithm>
#include <limits>
#include <map>
#include <set>
#include <stdexcept>
#include <tuple>

namespace {

using Amount = cy_amount;
using Units = cy_quantity;
using Wide = __int128;
using StockKey = std::pair<int32_t, int32_t>;
using Document = std::tuple<int32_t, int32_t, int32_t, int32_t>;

int64_t shrink(Wide amount)
{
    if (amount < std::numeric_limits<int64_t>::min() ||
        amount > std::numeric_limits<int64_t>::max())
        throw std::overflow_error("inventory");
    return static_cast<int64_t>(amount);
}

int64_t rounded(Wide amount, int64_t units)
{
    if (amount < 0)
        return shrink(-((-amount + units / 2) / units));
    return shrink((amount + units / 2) / units);
}

class UnitBalance {
public:
    Units held = 0;
    Units isolated = 0;
    Units units = 0;
    Units transit = 0;
    Amount cost = 0;

    Units available() const
    {
        return shrink(std::max<Wide>(0, Wide(units) - held - isolated));
    }

    void open(const cy_branch_opening& row)
    {
        held = row.booked;
        isolated = row.isolated;
        units = row.units;
        transit = row.transit;
        cost = row.unit_cost;
    }

    void replenish(Units arriving, Amount unit_cost)
    {
        const Units value = shrink(Wide(units) + arriving);
        if (unit_cost > 0 && arriving > 0) {
            if (units <= 0) {
                cost = unit_cost;
            } else {
                Wide carrying = Wide(cost) * units;
                carrying += Wide(arriving) * unit_cost;
                cost = rounded(carrying, value);
            }
        }
        units = value;
    }

    void issue(Units qty)
    {
        units = shrink(Wide(units) - qty);
    }

    void effect(const UnitBalance& prior, cy_event_effect& line, int32_t state) const
    {
        line.inventory = shrink(Wide(units) - prior.units);
        line.booking = shrink(Wide(held) - prior.held);
        line.isolated = shrink(Wide(isolated) - prior.isolated);
        line.in_transit = shrink(Wide(transit) - prior.transit);
        line.allocated = held;
        line.balance = units;
        line.available = available();
        line.unit_cost = cost;
        const Amount price = line.inventory < 0 ? prior.cost : cost;
        line.value = rounded(Wide(price) * line.inventory, CY_WHOLE);
        line.state = state;
        line.review = state != CY_BOOK_OK || units < 0 ||
                      Wide(units) - held - isolated < 0;
    }
};

struct Commitment {
    Units balance = 0;
    bool closed = false;
};

class Inventory {
public:
    void begin(const cy_branch_opening& source)
    {
        StockKey key(source.branch, source.stock_key);
        balance_[key].open(source);
    }

    void post(const cy_branch_event& row, cy_event_effect& result)
    {
        const StockKey key(row.branch, row.stock_key);
        UnitBalance& prior = balance_[key];
        UnitBalance next = prior;
        const int reason = handle(row, next);
        if (reason != CY_BOOK_OK)
            next = prior;
        next.effect(prior, result, reason);
        prior = next;
    }

private:
    static Document identify(const cy_branch_event& row)
    {
        return std::make_tuple(row.branch, row.stock_key, row.document, row.slot);
    }

    int book(const cy_branch_event& row, UnitBalance& next)
    {
        const Document key = identify(row);
        auto& order = reservations_[key];
        if (order.closed)
            return CY_BOOK_CLOSED;
        if (next.available() < row.units && !row.locked)
            return CY_BOOK_EXHAUSTED;
        next.held = shrink(Wide(next.held) + row.units);
        order.balance = shrink(Wide(order.balance) + row.units);
        return CY_BOOK_OK;
    }

    int release(const cy_branch_event& row, UnitBalance& next, bool deliver)
    {
        const Document key = identify(row);
        auto found = reservations_.find(key);
        if (found == reservations_.end()) {
            if (next.held < row.units || !row.locked)
                return CY_BOOK_WRONG_ORDER;
        } else {
            auto& order = found->second;
            if (order.closed)
                return CY_BOOK_CLOSED;
            if (order.balance < row.units)
                return CY_BOOK_SHORT;
            order.balance -= row.units;
            if (!order.balance || !deliver)
                order.closed = true;
        }
        next.held = shrink(Wide(next.held) - row.units);
        if (deliver)
            next.issue(row.units);
        return CY_BOOK_OK;
    }

    int send(const cy_branch_event& row, UnitBalance& next)
    {
        const Document key = identify(row);
        auto& tr = transfers_[key];
        next.issue(row.units);
        next.transit = shrink(Wide(next.transit) + row.units);
        tr = shrink(Wide(tr) + row.units);
        return CY_BOOK_OK;
    }

    int confirm(const cy_branch_event& row, UnitBalance& next)
    {
        const Document key = identify(row);
        auto found = transfers_.find(key);
        if (found == transfers_.end()) {
            if (next.transit < row.units || !row.locked)
                return CY_BOOK_NOT_ARRIVED;
        } else {
            if (found->second < row.units)
                return CY_BOOK_SHORT;
            found->second -= row.units;
        }
        next.transit = shrink(Wide(next.transit) - row.units);
        return CY_BOOK_OK;
    }

    int handle(const cy_branch_event& row, UnitBalance& next)
    {
        if (row.units < 0 && row.kind != CY_MOVE_ADJUST)
            return CY_BOOK_UNKNOWN;
        switch (row.kind) {
        case CY_MOVE_STOCK_IN:
        case CY_MOVE_RETURN:
            next.replenish(row.units, row.unit_cost);
            break;
        case CY_MOVE_STOCK_OUT:
        case CY_MOVE_SALE:
            next.issue(row.units);
            break;
        case CY_MOVE_BOOK:
            return book(row, next);
        case CY_MOVE_UNBOOK:
        case CY_MOVE_PICKUP:
            return release(row, next, row.kind == CY_MOVE_PICKUP);
        case CY_MOVE_ADJUST:
            if (row.units > 0)
                next.replenish(row.units, row.unit_cost);
            else
                next.units = shrink(Wide(next.units) + row.units);
            break;
        case CY_MOVE_DAMAGE:
            next.isolated = shrink(Wide(next.isolated) + row.units);
            break;
        case CY_MOVE_RESTORE:
        case CY_MOVE_DISCARD:
            if (next.isolated < row.units)
                return CY_BOOK_SHORT;
            next.isolated -= row.units;
            if (row.kind == CY_MOVE_DISCARD)
                next.issue(row.units);
            break;
        case CY_MOVE_TRANSFER:
            return send(row, next);
        case CY_MOVE_ARRIVAL:
            return confirm(row, next);
        case CY_MOVE_COUNT:
            next.units = row.units;
            break;
        default:
            return CY_BOOK_UNKNOWN;
        }
        return CY_BOOK_OK;
    }

    std::map<StockKey, UnitBalance> balance_;
    std::map<Document, Commitment> reservations_;
    std::map<Document, Units> transfers_;
};

} // namespace

cy_status cy_branch_post(
    const cy_branch_opening *opening, size_t count,
    const cy_branch_event *events, size_t movements, cy_event_effect *effects
)
{
    try {
        Inventory records;
        for (size_t i = 0; i < count; ++i)
            records.begin(opening[i]);
        for (size_t j = 0; j < movements; ++j)
            records.post(events[j], effects[j]);
        return CY_OK;
    } catch (const std::overflow_error&) {
        return CY_CAPACITY;
    } catch (const std::bad_alloc&) {
        return CY_CAPACITY;
    }
}
