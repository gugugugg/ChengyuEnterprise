#include "cy/settle.h"

#include <algorithm>
#include <cstdint>
#include <limits>
#include <new>
#include <numeric>
#include <stdexcept>
#include <tuple>
#include <unordered_map>
#include <vector>

namespace accounts {

using Index = size_t;
using Amount = cy_amount;
using Merchant = int64_t;
using List = std::vector<Index>;

Amount add(Amount value, Amount other)
{
    const __int128 sum = static_cast<__int128>(value) + other;
    if (sum < INT64_MIN || sum > INT64_MAX)
        throw std::overflow_error("settlement balance");
    return static_cast<Amount>(sum);
}

struct Account {
    const cy_obligation& card;
    Amount paid;
    Amount returned = 0;
    int32_t last = 0;
    int32_t closed = 0;
    bool touched = false;

    explicit Account(const cy_obligation& entry)
        : card(entry), paid(entry.carried)
    {
        if (entry.carried == entry.amount)
            closed = entry.issued;
    }

    Amount available() const
    {
        return std::max<Amount>(0, card.amount - paid - card.frozen);
    }

    Amount balance() const
    {
        return card.amount - paid;
    }

    int32_t matures() const
    {
        return std::max(card.due, card.release);
    }

    bool allowed(const cy_payment& cash) const
    {
        if (card.stopped || cash.value_day < card.issued || !available())
            return false;
        if (card.kind == CY_PAY_RESERVE && !(cash.flags & CY_COVER_RESERVE))
            return false;
        if (cash.value_day < card.release)
            return false;
        if (!(cash.flags & CY_COVER_EARLY) && cash.value_day < card.due)
            return false;
        return true;
    }

    bool ready(int32_t when) const
    {
        return !card.stopped && when >= card.issued && when >= matures() && available();
    }

    void post(int32_t day, Amount amount)
    {
        paid = add(paid, amount);
        last = day;
        touched = true;
        if (amount < 0)
            returned = add(returned, -amount);
        closed = paid == card.amount ? day : 0;
    }

    void collect(int32_t day, cy_settled& summary) const
    {
        summary.paid = paid;
        summary.remaining = balance();
        summary.available = ready(day) ? available() : 0;
        summary.restricted = summary.remaining - summary.available;
        summary.returned = returned;
        summary.closed = closed;
        summary.ready = ready(day);
        summary.touched = touched;
        const int32_t end = closed ? closed : day;
        summary.delay = std::max<int32_t>(0, end - matures());
    }
};

struct Transfer {
    const cy_payment& note;
    Amount processed = 0;
    Amount returned = 0;
    int32_t state = CY_PAYMENT_UNKNOWN;
    bool accepted = false;
    bool matched = false;
    List offsets;

    explicit Transfer(const cy_payment& source): note(source) {}

    Amount pending() const
    {
        return note.gross - processed;
    }

    void accept(Index row, Amount assigned)
    {
        processed = add(processed, assigned);
        offsets.push_back(row);
        accepted = true;
    }

    void finish()
    {
        if (processed == note.gross)
            state = note.reverse ? CY_PAYMENT_REVERSED : CY_PAYMENT_POSTED;
        else if (accepted)
            state = CY_PAYMENT_PARTIAL;
        else if (matched)
            state = CY_PAYMENT_BLOCKED;
        else
            state = CY_PAYMENT_UNKNOWN;
    }

    void collect(cy_remitted& summary) const
    {
        summary.processed = processed;
        summary.returned = returned;
        summary.unused = pending();
        summary.assignments = static_cast<int32_t>(offsets.size());
        summary.state = state;
    }
};

struct Key {
    Merchant merchant;
    int32_t currency;

    bool operator==(const Key& other) const
    {
        return merchant == other.merchant && currency == other.currency;
    }
};

struct KeyHash {
    size_t operator()(const Key& key) const noexcept
    {
        const auto first = std::hash<Merchant>{}(key.merchant);
        const auto second = std::hash<int32_t>{}(key.currency);
        return first ^ (second << 1);
    }
};

class ClearingBook {
public:
    explicit ClearingBook(int32_t closing): day_(closing) {}

    cy_status register_accounts(const cy_obligation *orders, Index count)
    {
        accounts_.reserve(count);
        for (Index i = 0; i < count; ++i) {
            const auto& order = orders[i];
            if (!order.id || order.amount < 0 || order.carried < 0 ||
                order.carried > order.amount || order.frozen < 0 ||
                order.frozen > order.amount || order.issued < 1 || order.due < 1)
                return CY_BAD_ENTRY;
            if (!lookup_.emplace(order.id, i).second)
                return CY_DUPLICATED;
            accounts_.emplace_back(order);
            vendors_[{order.party, order.currency}].push_back(i);
        }
        for (auto& item : vendors_) {
            List& queue = item.second;
            std::stable_sort(queue.begin(), queue.end(), [this](Index left, Index right) {
                const auto& a = accounts_[left].card;
                const auto& b = accounts_[right].card;
                return std::tie(a.issued, a.due, a.kind) < std::tie(b.issued, b.due, b.kind);
            });
        }
        return CY_OK;
    }

    cy_status enter(const cy_payment *input, Index count)
    {
        transfers_.reserve(count);
        List order(count);
        std::iota(order.begin(), order.end(), 0);
        for (Index i = 0; i < count; ++i) {
            if (input[i].gross <= 0 || input[i].value_day < 1 || input[i].reverse > count)
                return CY_BAD_ENTRY;
            transfers_.emplace_back(input[i]);
        }
        std::stable_sort(order.begin(), order.end(), [&](Index a, Index b) {
            return input[a].value_day < input[b].value_day;
        });
        for (Index i : order) {
            auto& transfer = transfers_[i];
            const auto& note = transfer.note;
            if (note.value_day > day_) {
                transfer.state = CY_PAYMENT_LATER;
                continue;
            }
            if (!(note.flags & CY_COVER_CONFIRMED)) {
                transfer.state = CY_PAYMENT_DENIED;
                continue;
            }
            if (note.reverse)
                cancel(i, note.reverse - 1);
            else
                apply(i);
            transfer.finish();
        }
        return CY_OK;
    }

    cy_status output(
        cy_settled *totals, cy_remitted *receipts,
        cy_discharge *detail, Index capacity, Index *written
    ) const
    {
        *written = detail_.size();
        for (Index i = 0; i < accounts_.size(); ++i)
            accounts_[i].collect(day_, totals[i]);
        for (Index i = 0; i < transfers_.size(); ++i)
            transfers_[i].collect(receipts[i]);
        if (!detail)
            return CY_OK;
        if (capacity < detail_.size())
            return CY_CAPACITY;
        std::copy(detail_.begin(), detail_.end(), detail);
        return CY_OK;
    }

private:
    bool suitable(const cy_payment& note, const cy_obligation& entry) const
    {
        if (entry.party != note.party || entry.currency != note.currency)
            return false;
        if (note.store && entry.store != note.store)
            return false;
        if (note.kind != CY_PAY_ALL && entry.kind != note.kind)
            return false;
        return true;
    }

    void settle(Index cash, Index target)
    {
        auto& transfer = transfers_[cash];
        auto& account = accounts_[target];
        const auto& note = transfer.note;
        if (!suitable(note, account.card))
            return;
        transfer.matched = true;
        if (!account.allowed(note))
            return;
        const Amount due = account.available();
        if ((note.flags & CY_COVER_WHOLE) && transfer.pending() < due)
            return;
        const Amount used = std::min(due, transfer.pending());
        account.post(note.value_day, used);
        transfer.accept(detail_.size(), used);
        detail_.push_back({
            cash, target, 0, used, account.balance(), 0, note.value_day,
            note.value_day < account.card.due
        });
    }

    void apply(Index current)
    {
        auto& transfer = transfers_[current];
        const auto& cash = transfer.note;
        if (cash.intended) {
            const auto found = lookup_.find(cash.intended);
            if (found != lookup_.end())
                settle(current, found->second);
            return;
        }
        const auto available = vendors_.find({cash.party, cash.currency});
        if (available == vendors_.end())
            return;
        for (const auto row : available->second) {
            settle(current, row);
            if (!transfer.pending())
                break;
        }
    }

    void cancel(Index current, Index original)
    {
        auto& transfer = transfers_[current];
        const auto& cash = transfer.note;
        auto& source = transfers_[original];
        if (source.note.reverse || cash.party != source.note.party ||
            cash.currency != source.note.currency || source.note.value_day > cash.value_day)
            return;
        transfer.matched = true;
        for (auto it = source.offsets.rbegin(); it != source.offsets.rend(); ++it) {
            auto& entry = detail_[*it];
            auto& account = accounts_[entry.line];
            if (!suitable(cash, account.card))
                continue;
            const Amount credit = entry.assigned - entry.reversed;
            const Amount quantity = std::min(transfer.pending(), credit);
            if (!quantity)
                continue;
            entry.reversed += quantity;
            source.returned = add(source.returned, quantity);
            account.post(cash.value_day, -quantity);
            transfer.accept(detail_.size(), quantity);
            const Index id = entry.line;
            detail_.push_back({
                current, id, original + 1, -quantity, account.balance(), 0, cash.value_day, 0
            });
            if (!transfer.pending())
                break;
        }
        if (source.returned == source.note.gross)
            source.state = CY_PAYMENT_CANCELLED;
    }

    int32_t day_;
    std::vector<Account> accounts_;
    std::vector<Transfer> transfers_;
    std::vector<cy_discharge> detail_;
    std::unordered_map<int64_t, Index> lookup_;
    std::unordered_map<Key, List, KeyHash> vendors_;
};
} // namespace accounts

cy_status cy_apply_payments(
    int32_t as_of, const cy_obligation *orders, size_t count,
    const cy_payment *payments, size_t changes,
    cy_settled *dues, cy_remitted *receipts,
    cy_discharge *detail, size_t capacity, size_t *written
)
{
    if (as_of < 1)
        return CY_BAD_ENTRY;
    try {
        accounts::ClearingBook ledger(as_of);
        const auto entered = ledger.register_accounts(orders, count);
        if (entered != CY_OK)
            return entered;
        const auto received = ledger.enter(payments, changes);
        if (received != CY_OK)
            return received;
        return ledger.output(dues, receipts, detail, capacity, written);
    } catch (const std::overflow_error&) {
        return CY_CAPACITY;
    } catch (const std::bad_alloc&) {
        return CY_CAPACITY;
    }
}
