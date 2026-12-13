#include "cy/dispatch.h"

#include <algorithm>
#include <cstdint>
#include <limits>
#include <map>
#include <optional>
#include <set>
#include <tuple>
#include <utility>
#include <vector>

namespace {

using Index = std::size_t;
using LaneName = std::pair<int32_t, int32_t>;

struct Lane {
    int32_t index;
    int64_t running;
    int64_t ceiling;

    bool full() const
    {
        return ceiling >= 0 && running >= ceiling;
    }
};

class LaneTable {
public:
    void attach(const cy_active_lane *source, Index count)
    {
        for (Index i = 0; i < count; ++i) {
            const auto& record = source[i];
            lanes_[{record.store, record.kind}] =
                Lane{int32_t(i + 1), record.running, record.capacity};
        }
    }

    bool select(const cy_task_row& source, cy_task_rank& rank)
    {
        if (lanes_.empty())
            return true;
        const LaneName names[] = {
            {source.store, source.kind}, {source.store, 0},
            {0, source.kind}, {0, 0}
        };
        std::set<LaneName> included;
        for (const auto& name : names) {
            if (auto entry = lanes_.find(name); entry != lanes_.end()) {
                included.insert(name);
                if (!rank.lane)
                    rank.lane = entry->second.index;
                if (entry->second.full()) {
                    rank.flags |= name.second ? CY_JOB_LANE_LIMIT : CY_JOB_STORE_LIMIT;
                    return false;
                }
            }
        }
        for (const auto& name : included)
            ++lanes_.at(name).running;
        return true;
    }

private:
    std::map<LaneName, Lane> lanes_;
};

class Burst {
public:
    explicit Burst(int32_t allowed) : allowed_(allowed) {}

    bool reached(int32_t key) const
    {
        return allowed_ > 0 && key == latest_ && steps_ >= allowed_;
    }

    void take(int32_t key)
    {
        if (key != latest_)
            steps_ = 0;
        latest_ = key;
        ++steps_;
    }

private:
    int32_t allowed_;
    int32_t latest_ = 0;
    int64_t steps_ = 0;
};

class Dispatch {
public:
    Dispatch(const cy_task_row *input, const cy_rank_policy& mode)
        : rows_(input), policy_(mode), stores_(mode.store_run), kinds_(mode.kind_run)
    {
    }

    cy_status collect(Index count)
    {
        requests_.reserve(count);
        for (Index i = 0; i != count; ++i) {
            cy_task_rank detail{};
            detail.index = i;
            const auto code = cy_dispatch_score(rows_ + i, &policy_, &detail);
            if (code != CY_OK)
                return code;
            requests_.push_back(detail);
        }
        std::stable_sort(requests_.begin(), requests_.end(), [this](const auto& a, const auto& b) {
            const auto& first = rows_[a.index];
            const auto& second = rows_[b.index];
            if (bool(first.pausing) != bool(second.pausing))
                return !first.pausing;
            if (a.priority != b.priority)
                return a.priority > b.priority;
            return first.sequence < second.sequence;
        });
        return CY_OK;
    }

    void lanes(const cy_active_lane *source, Index count)
    {
        limits_.attach(source, count);
    }

    void send(cy_task_rank *output)
    {
        for (Index i = 0; i < requests_.size(); ++i) {
            Index next = pick(i);
            if (next != i) {
                requests_[i].flags |= CY_JOB_YIELDED;
                std::rotate(requests_.begin() + i, requests_.begin() + next,
                            requests_.begin() + next + 1);
            }
            auto& current = requests_[i];
            const auto& source = rows_[current.index];
            const bool full = policy_.maximum > 0 && accepted_ >= policy_.maximum;
            if (!full && !source.pausing && limits_.select(source, current)) {
                current.selected = 1;
                current.position = ++accepted_;
                stores_.take(source.store);
                kinds_.take(source.kind);
            }
            output[i] = current;
        }
    }

private:
    Index pick(Index start) const
    {
        if (!policy_.store_run && !policy_.kind_run)
            return start;
        const auto& first = requests_[start];
        for (Index i = start; i < requests_.size(); ++i) {
            const auto& task = requests_[i];
            const auto& row = rows_[task.index];
            if (row.pausing || task.priority != first.priority)
                break;
            if (stores_.reached(row.store) || kinds_.reached(row.kind))
                continue;
            return i;
        }
        return start;
    }

    const cy_task_row *rows_;
    cy_rank_policy policy_;
    std::vector<cy_task_rank> requests_;
    Burst stores_;
    Burst kinds_;
    LaneTable limits_;
    int32_t accepted_ = 0;
};

} // namespace

cy_status cy_task_order(
    const cy_task_row *rows, size_t count, const cy_rank_policy *policy,
    const cy_active_lane *lanes, size_t lane_count, cy_task_rank *result
)
{
    if (std::max(count, lane_count) > Index(std::numeric_limits<int32_t>::max()))
        return CY_CAPACITY;
    try {
        Dispatch batch(rows, *policy);
        batch.lanes(lanes, lane_count);
        if (const auto status = batch.collect(count); status != CY_OK)
            return status;
        batch.send(result);
        return CY_OK;
    } catch (const std::bad_alloc&) {
        return CY_CAPACITY;
    }
}
