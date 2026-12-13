#include "cell.h"

#include <algorithm>
#include <atomic>
#include <cstdint>
#include <map>
#include <memory>
#include <mutex>
#include <utility>
#include <vector>

namespace {

using Index = size_t;
using Key = uint64_t;
using Lock = std::lock_guard<std::mutex>;

Key compose(uint32_t turn, Index cell)
{
    return (Key(turn) << 32) | Key(cell + 1);
}

uint32_t position(Key key)
{
    return static_cast<uint32_t>(key & 0xffffffffU);
}

uint32_t generation(Key key)
{
    return static_cast<uint32_t>(key >> 32);
}

class Port {
public:
    explicit Port(int32_t count) : rows_(count)
    {
        totals_.free_slots = count;
    }

    bool close(bool drain)
    {
        Lock hold(mutex_);
        totals_.closing = 1;
        return !drain || !totals_.active;
    }

    cy_status inspect(
        cy_dock_record *rows, Index capacity, Index *used, cy_dock_totals *totals
    )
    {
        Lock hold(mutex_);
        Index taken = 0;
        for (const auto& record : rows_) {
            if (!record.stage)
                continue;
            if (taken >= capacity)
                return CY_CAPACITY;
            rows[taken++] = record;
        }
        *used = taken;
        *totals = totals_;
        return CY_OK;
    }

    void apply(const cy_dock_action& command, cy_dock_record& answer)
    {
        Lock hold(mutex_);
        answer = cy_dock_record{};
        int32_t decision;
        if (command.operation == CY_RESERVE) {
            decision = allocate(command, answer);
        } else if (command.operation == CY_SWEEP) {
            decision = expire(command.now, answer);
        } else {
            decision = follow(command, answer);
        }
        if (decision != CY_DOCK_ACCEPTED)
            ++totals_.rejected;
        answer.decision = decision;
    }

private:
    int32_t allocate(const cy_dock_action& request, cy_dock_record& answer)
    {
        if (totals_.closing)
            return CY_DOCK_DRAINING;
        const auto existing = active_.find(request.ticket);
        if (existing != active_.end()) {
            answer = rows_[existing->second];
            return CY_DOCK_REPEATED;
        }
        if (!totals_.free_slots)
            return CY_DOCK_FULL;

        for (Index i = 0; i < rows_.size(); ++i) {
            const auto index = (position_ + i) % rows_.size();
            auto& current = rows_[index];
            if (current.stage != CY_FREE)
                continue;
            const auto turn = generation(current.handle) + 1U;
            active_[request.ticket] = index;
            current = cy_dock_record{};
            current.handle = compose(turn, index);
            current.opened = request.now;
            current.changed = request.now;
            current.expiry = request.expiry;
            current.ticket = request.ticket;
            current.worker = request.worker;
            current.channel = request.channel;
            current.stage = CY_PREPARED;
            current.references = 1;
            answer = current;
            position_ = (index + 1) % rows_.size();
            ++totals_.created;
            ++totals_.active;
            --totals_.free_slots;
            totals_.peak = std::max(totals_.peak, totals_.active);
            return CY_DOCK_ACCEPTED;
        }
        return CY_DOCK_FULL;
    }

    int32_t expire(int64_t now, cy_dock_record& answer)
    {
        for (auto& record : rows_) {
            if (!record.stage || cy_cell_finished(record.stage))
                continue;
            if (!record.expiry || record.expiry > now)
                continue;
            record.previous = record.stage;
            record.stage = CY_EXPIRED;
            record.changed = now;
            record.outcome = CY_DEFERRED;
            ++totals_.reclaimed;
            ++answer.result;
        }
        return CY_DOCK_ACCEPTED;
    }

    int32_t follow(const cy_dock_action& request, cy_dock_record& answer)
    {
        const uint32_t cell = position(request.handle);
        if (!cell || cell > rows_.size())
            return CY_DOCK_UNKNOWN;
        auto& current = rows_[cell - 1];
        if (!current.stage)
            return CY_DOCK_STALE;

        const bool compact = request.format == 1 &&
            (request.operation == CY_COMPLETE || request.operation == CY_NOTIFY);
        if (!compact && current.handle != request.handle)
            return CY_DOCK_STALE;
        const auto before = current.stage;
        const auto decision = cy_cell_shift(&current, &request);
        if (decision == CY_DOCK_ACCEPTED && request.operation != CY_INSPECT) {
            current.previous = before;
            current.changed = request.now;
            switch (request.operation) {
            case CY_NOTIFY:
                ++totals_.notified;
                break;
            case CY_COMPLETE:
                ++totals_.completed;
                break;
            case CY_STOP:
                ++totals_.abandoned;
                break;
            case CY_RELEASE:
                if (!current.references) {
                    active_.erase(current.ticket);
                    ++totals_.released;
                    --totals_.active;
                    ++totals_.free_slots;
                }
                break;
            default:
                break;
            }
        }
        answer = current;
        return decision;
    }

    std::mutex mutex_;
    std::vector<cy_dock_record> rows_;
    std::map<int32_t, Index> active_;
    Index position_ = 0;
    cy_dock_totals totals_{};
};

class Registry {
public:
    uint64_t attach(int32_t size)
    {
        auto instance = std::make_shared<Port>(size);
        const uint64_t number = next_.fetch_add(1);
        Lock hold(mutex_);
        ports_.emplace(number, std::move(instance));
        return number;
    }

    std::shared_ptr<Port> find(uint64_t key)
    {
        Lock hold(mutex_);
        const auto entry = ports_.find(key);
        if (entry == ports_.end())
            return {};
        return entry->second;
    }

    cy_status detach(uint64_t key, bool drain)
    {
        Lock hold(mutex_);
        const auto entry = ports_.find(key);
        if (entry == ports_.end())
            return CY_NOT_FOUND;
        if (!entry->second->close(drain))
            return CY_DEFERRED;
        ports_.erase(entry);
        return CY_OK;
    }

private:
    std::mutex mutex_;
    std::atomic<uint64_t> next_{1};
    std::map<uint64_t, std::shared_ptr<Port>> ports_;
};

Registry& registry()
{
    static Registry table;
    return table;
}

} // namespace

cy_status cy_dock_open(int32_t slots, uint64_t *number)
{
    if (slots < 1)
        return CY_BAD_ENTRY;
    try {
        *number = registry().attach(slots);
        return CY_OK;
    } catch (const std::bad_alloc&) {
        return CY_CAPACITY;
    }
}

cy_status cy_dock_execute(
    uint64_t key, const cy_dock_action *action, cy_dock_record *result
)
{
    try {
        auto scope = registry().find(key);
        if (!scope)
            return CY_NOT_FOUND;
        scope->apply(*action, *result);
        return CY_OK;
    } catch (const std::bad_alloc&) {
        return CY_CAPACITY;
    }
}

cy_status cy_dock_read(
    uint64_t key, cy_dock_record *rows, size_t capacity, size_t *count, cy_dock_totals *totals
)
{
    auto scope = registry().find(key);
    if (!scope)
        return CY_NOT_FOUND;
    return scope->inspect(rows, capacity, count, totals);
}

cy_status cy_dock_close(uint64_t key, int32_t drain)
{
    return registry().detach(key, drain != 0);
}
