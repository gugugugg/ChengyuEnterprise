#include "cy/performance.h"

#include <algorithm>
#include <cstdint>
#include <map>
#include <new>
#include <limits>
#include <stdexcept>
#include <utility>
#include <vector>

namespace {
using Id = int64_t;
using Money = __int128;
using Count = int64_t;
using Pair = std::pair<Id, Id>;

int64_t amount(Money value)
{
    if (value > std::numeric_limits<int64_t>::max() ||
        value < std::numeric_limits<int64_t>::min())
        throw std::overflow_error("trade amount");
    return static_cast<int64_t>(value);
}

int64_t divided(Money numerator, Money denominator)
{
    if (denominator < 0)
        return divided(-numerator, -denominator);
    if (!denominator)
        return 0;
    const auto carry = denominator / 2;
    return amount(numerator >= 0
        ? (numerator + carry) / denominator
        : -((-numerator + carry) / denominator));
}

struct Totals {
    Money quantity = 0;
    Money net = 0;
    Money margin = 0;
    Count lines = 0;

    void collect(const cy_visit_line& line)
    {
        quantity += line.quantity;
        net += line.net;
        margin += line.margin;
        ++lines;
    }

    void append(const Totals& other)
    {
        quantity += other.quantity;
        net += other.net;
        margin += other.margin;
        lines += other.lines;
    }
};

struct Basket {
    Totals overall;
    std::map<Id, Totals> items;
    std::vector<Id> entries;

    void add(const cy_visit_line& line)
    {
        overall.collect(line);
        items[line.article].collect(line);
        entries.push_back(line.article);
    }
};

struct Product {
    Totals own;
    Count visits = 0;
    Count alone = 0;
    Money voucher = 0;

    void record(const Basket& basket, const Totals& line)
    {
        ++visits;
        alone += basket.items.size() == 1;
        own.append(line);
        voucher += basket.overall.net;
    }

    void close(Id code, cy_visit_article& total) const
    {
        total.article = code;
        total.visits = visits;
        total.alone = alone;
        total.lines = own.lines;
        total.quantity = amount(own.quantity);
        total.net = amount(own.net);
        total.margin = amount(own.margin);
        total.basket_amount = amount(voucher);
    }
};

struct Association {
    Count visits = 0;
    Money whole = 0;
    Money sale = 0;
    Money margin = 0;

    void connect(const Basket& basket, const Totals& related)
    {
        ++visits;
        whole += basket.overall.net;
        sale += related.net;
        margin += related.margin;
    }

    void close(Pair names, Count total, Count exposure, Count coverage, cy_visit_link& link) const
    {
        link.base = names.first;
        link.related = names.second;
        link.together = visits;
        link.exposure = exposure;
        link.coverage = coverage;
        link.support_bp = divided(Money(visits) * CY_BASIS, total);
        link.confidence_bp = divided(Money(visits) * CY_BASIS, exposure);
        link.lift_bp = divided(Money(visits) * total * CY_BASIS, Money(exposure) * coverage);
        link.basket_total = amount(whole);
        link.related_total = amount(sale);
        link.related_margin = amount(margin);
        link.attached = divided(sale, exposure);
    }
};

class Visits {
public:
    void load(const cy_visit_line *lines, size_t count)
    {
        for (size_t i = 0; i < count; ++i) {
            const auto& line = lines[i];
            baskets_[line.basket].add(line);
        }
    }

    void calculate(cy_visit_sample& sample)
    {
        Totals totals;
        size_t unique = 0;
        size_t solitary = 0;
        for (const auto& entry : baskets_) {
            const Basket& basket = entry.second;
            totals.append(basket.overall);
            unique += basket.items.size();
            solitary += basket.items.size() == 1;
            for (const auto& [sku, goods] : basket.items)
                products_[sku].record(basket, goods);
            if (basket.items.size() < 2)
                continue;
            for (const auto code : basket.entries) {
                for (const auto& [peer, other] : basket.items) {
                    if (code != peer)
                        associations_[{code, peer}].connect(basket, other);
                }
            }
        }
        sample.baskets = baskets_.size();
        sample.distinct_items = products_.size();
        sample.single = solitary;
        sample.shared = sample.baskets - solitary;
        sample.kinds = amount(unique);
        sample.volume = amount(totals.quantity);
        sample.amount = amount(totals.net);
        sample.margin = amount(totals.margin);
    }

    cy_status emit(
        Count minimum, cy_visit_article *products, size_t product_capacity,
        cy_visit_link *cells, size_t capacity, size_t *written
    ) const
    {
        if (product_capacity < products_.size())
            return CY_CAPACITY;
        size_t n = 0;
        for (const auto& [sku, summary] : products_)
            summary.close(sku, products[n++]);
        size_t required = 0;
        for (const auto& [key, record] : associations_) {
            if (record.visits < minimum)
                continue;
            if (required < capacity) {
                const auto& from = products_.at(key.first);
                const auto& to = products_.at(key.second);
                record.close(key, amount(baskets_.size()), from.visits, to.visits, cells[required]);
            }
            ++required;
        }
        *written = required;
        return required > capacity && cells ? CY_CAPACITY : CY_OK;
    }

private:
    std::map<Id, Basket> baskets_;
    std::map<Id, Product> products_;
    std::map<Pair, Association> associations_;
};

struct Contribution {
    const cy_trade_history& prior;
    const cy_trade_history& current;

    static Money gross(const cy_trade_history& item)
    {
        return Money(item.net) - item.cost;
    }

    static bool unused(const cy_trade_history& item)
    {
        return !item.quantity && !item.net && !item.cost;
    }

    static int64_t per_unit(int64_t value, cy_quantity quantity)
    {
        return divided(Money(value) * CY_WHOLE, quantity);
    }

    void breakdown(cy_trade_change& out) const
    {
        out = {};
        out.old_price = per_unit(prior.net, prior.quantity);
        out.new_price = per_unit(current.net, current.quantity);
        out.old_cost = per_unit(prior.cost, prior.quantity);
        out.new_cost = per_unit(current.cost, current.quantity);
        out.opening = amount(gross(prior));
        out.closing = amount(gross(current));
        out.movement = amount(gross(current) - gross(prior));
        if (unused(prior) && current.quantity > 0) {
            out.stage = CY_ASSORTMENT_NEW;
            out.added = out.movement;
            return;
        }
        if (unused(current) && prior.quantity > 0) {
            out.stage = CY_ASSORTMENT_WITHDRAWN;
            out.removed = out.movement;
            return;
        }
        if (current.quantity <= 0 || prior.quantity <= 0) {
            out.stage = CY_ASSORTMENT_SETTLEMENT;
            out.adjustment = out.movement;
            return;
        }
        out.stage = CY_ASSORTMENT_KEPT;
        const auto old_sales_at_current_volume = Money(prior.net) * current.quantity;
        const auto old_cost_at_current_volume = Money(prior.cost) * current.quantity;
        const auto activity = Money(out.opening) * (current.quantity - prior.quantity);
        const auto price = Money(current.net) * prior.quantity - old_sales_at_current_volume;
        const auto buying = old_cost_at_current_volume - Money(current.cost) * prior.quantity;
        out.volume = divided(activity, prior.quantity);
        out.price = divided(price, prior.quantity);
        out.procurement = divided(buying, prior.quantity);
        out.rounding = amount(Money(out.movement) - out.volume - out.price - out.procurement);
    }
};
} // namespace

cy_status cy_visit_matrix(
    const cy_visit_line *lines, size_t count, int64_t minimum,
    cy_visit_sample *sample,
    cy_visit_article *items, size_t item_count,
    cy_visit_link *links, size_t link_capacity, size_t *link_count
)
{
    try {
        Visits journal;
        journal.load(lines, count);
        journal.calculate(*sample);
        return journal.emit(minimum, items, item_count, links, link_capacity, link_count);
    } catch (const std::overflow_error&) {
        return CY_CAPACITY;
    } catch (const std::bad_alloc&) {
        return CY_CAPACITY;
    }
}

cy_status cy_trade_change_batch(
    const cy_trade_history *prior,
    const cy_trade_history *current,
    size_t count,
    cy_trade_change *changes
)
{
    try {
        for (size_t i = 0; i < count; ++i)
            Contribution{prior[i], current[i]}.breakdown(changes[i]);
        return CY_OK;
    } catch (const std::overflow_error&) {
        return CY_CAPACITY;
    }
}
