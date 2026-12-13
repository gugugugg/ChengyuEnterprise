#include "cy/pool.h"

#include <algorithm>
#include <chrono>
#include <condition_variable>
#include <cstdint>
#include <exception>
#include <limits>
#include <map>
#include <mutex>
#include <optional>
#include <set>
#include <system_error>
#include <thread>
#include <utility>
#include <vector>

namespace {

using Clock = std::chrono::steady_clock;
using Lock = std::unique_lock<std::mutex>;
using Index = size_t;

int64_t micros(Clock::time_point start)
{
    return std::chrono::duration_cast<std::chrono::microseconds>(Clock::now() - start).count();
}

struct Station {
    int32_t capacity;
    int32_t active;
    bool online;

    bool idle() const
    {
        return online && active < capacity;
    }
};

struct Claim {
    Index index;
    int rank;
};

class ThreadList {
public:
    template<class Fn>
    void create(int32_t count, Fn launch)
    {
        threads_.reserve(static_cast<Index>(count));
        for (int32_t i = 0; i < count; ++i)
            threads_.emplace_back(launch, i + 1);
    }

    void wait()
    {
        for (auto& thread : threads_) {
            if (thread.joinable())
                thread.join();
        }
    }

    ~ThreadList() { wait(); }

    ThreadList() = default;
    ThreadList(const ThreadList&) = delete;
    ThreadList& operator=(const ThreadList&) = delete;

private:
    std::vector<std::thread> threads_;
};

class Pool {
public:
    Pool(
        const cy_work_item *jobs, Index count, const cy_pool_options& settings,
        cy_work_handler handler, void *target, cy_work_result *result, cy_pool_metrics& stats
    ) : jobs_(jobs), count_(count), options_(settings), handler_(handler), target_(target),
        result_(result), stats_(stats)
    {
        stats_ = cy_pool_metrics{};
        stats_.workers = std::min<int32_t>(options_.workers, static_cast<int32_t>(count));
    }

    cy_status configure(const cy_machine *machines, Index size)
    {
        if (options_.workers < 1 || options_.default_capacity < 1)
            return CY_BAD_ENTRY;
        for (Index i = 0; i < size; ++i) {
            const auto& machine = machines[i];
            if (machine.capacity < 0 || machine.assigned < 0)
                return CY_BAD_ENTRY;
            endpoints_[machine.id] = Station{machine.capacity, machine.assigned, bool(machine.online)};
        }
        std::vector<cy_task_row> schedule;
        schedule.reserve(count_);
        for (Index i = 0; i < count_; ++i) {
            const auto& task = jobs_[i];
            auto& live = result_[i];
            live = cy_work_result{};
            live.previous = task.predecessor;
            live.callback = task.callback;
            live.owner = task.owner;
            if (task.predecessor < 0 || static_cast<Index>(task.predecessor) > count_)
                return CY_BAD_ENTRY;
            if (task.device && !endpoints_.count(task.device)) {
                endpoints_[task.device] = Station{options_.default_capacity, 0, true};
            }
            schedule.push_back(task.rank);
        }
        stats_.devices = static_cast<int32_t>(endpoints_.size());
        ranks_.resize(count_);
        auto status = cy_task_order(
            schedule.data(), count_, &options_.order, nullptr, 0, ranks_.data()
        );
        if (status != CY_OK)
            return status;

        for (const auto& rank : ranks_) {
            const Index index = rank.index;
            const auto& task = jobs_[index];
            auto& live = result_[index];
            live.priority = rank.priority;
            live.flags = rank.flags;
            if (task.withdrawn) {
                finish(index, CY_TASK_WITHDRAWN, CY_CLOSED);
            } else if (!rank.selected) {
                finish(index, CY_TASK_HELD, CY_DEFERRED);
            } else if (task.device && !endpoints_.at(task.device).idle()) {
                finish(index, CY_TASK_NO_DEVICE, CY_DEFERRED);
            } else {
                ++stats_.ready;
            }
        }
        return CY_OK;
    }

    cy_status run()
    {
        const auto start = Clock::now();
        ThreadList threads;
        try {
            threads.create(stats_.workers, [this](int32_t worker) {
                cy_pool_begin(worker);
                try {
                    serve(worker);
                } catch (...) {
                    Lock hold(mutex_);
                    fault_ = std::current_exception();
                    closing_ = true;
                    event_.notify_all();
                }
                cy_pool_end();
            });
        } catch (...) {
            Lock hold(mutex_);
            closing_ = true;
            event_.notify_all();
            throw;
        }
        {
            Lock hold(mutex_);
            running_ = true;
            event_.notify_all();
        }
        threads.wait();
        if (fault_)
            std::rethrow_exception(fault_);
        stats_.elapsed_us = micros(start);
        return CY_OK;
    }

private:
    void serve(int32_t worker)
    {
        Lock hold(mutex_);
        event_.wait(hold, [this] { return running_ || closing_; });
        while (!closing_) {
            const auto ticket = next(worker);
            if (!ticket) {
                if (!active_ && !waiting_for_station(worker)) {
                    settle();
                    event_.notify_all();
                    return;
                }
                const auto before = event_id_;
                event_.wait(hold, [this, before] { return closing_ || event_id_ != before; });
                continue;
            }
            auto request = acquire(*ticket, worker);
            hold.unlock();

            const auto started = Clock::now();
            const cy_status result = handler_(target_, &request);
            const auto elapsed = micros(started);

            hold.lock();
            accept(ticket->index, request, result, elapsed);
            event_.notify_all();
        }
    }

    void finish(Index i, int32_t state, cy_status status)
    {
        auto& detail = result_[i];
        detail.state = state;
        detail.status = status;
        detail.completed = ++done_;
        switch (state) {
        case CY_TASK_SUCCESS:
            ++stats_.success;
            break;
        case CY_TASK_FAILED:
            ++stats_.failure;
            break;
        case CY_TASK_SKIPPED:
        case CY_TASK_WITHDRAWN:
            ++stats_.skipped;
            break;
        default:
            ++stats_.postponed;
        }
    }

    bool can_start(Index index, int32_t worker)
    {
        const auto& task = jobs_[index];
        if (task.flags & CY_PINNED) {
            if (task.station > 0 && task.station != worker)
                return false;
        }
        if (task.predecessor) {
            auto& before = result_[task.predecessor - 1];
            if (before.state == CY_TASK_WAITING || before.state == CY_TASK_CLAIMED ||
                before.state == CY_TASK_RECOVERABLE)
                return false;
            if (before.state != CY_TASK_SUCCESS && (task.flags & CY_REQUIRES_PREVIOUS)) {
                finish(index, CY_TASK_SKIPPED, before.status);
                return false;
            }
        }
        if (task.device && !endpoints_.at(task.device).idle())
            return false;
        return true;
    }

    bool waiting_for_station(int32_t current)
    {
        for (const auto& rank : ranks_) {
            const auto index = rank.index;
            const auto station = jobs_[index].station;
            if (station <= 0 || station > stats_.workers || station == current)
                continue;
            if (result_[index].state != CY_TASK_WAITING &&
                result_[index].state != CY_TASK_RECOVERABLE)
                continue;
            if (can_start(index, station))
                return true;
        }
        return false;
    }

    std::optional<Claim> next(int32_t worker)
    {
        for (const auto& current : ranks_) {
            auto& live = result_[current.index];
            if (live.state != CY_TASK_WAITING && live.state != CY_TASK_RECOVERABLE)
                continue;
            if (can_start(current.index, worker))
                return Claim{current.index, current.priority};
        }
        return std::nullopt;
    }

    cy_assignment acquire(const Claim& choice, int32_t worker)
    {
        const auto index = choice.index;
        const auto& job = jobs_[index];
        auto& task = result_[index];
        task.state = CY_TASK_CLAIMED;
        task.worker = worker;
        task.dispatch = ++dispatches_;
        task.handle = (int64_t(worker) << 32) | static_cast<uint32_t>(dispatches_);
        ++task.attempts;
        ++active_;
        if (job.device)
            ++endpoints_.at(job.device).active;
        stats_.peak = std::max(stats_.peak, active_);

        cy_assignment request{};
        cy_pool_switch(&job.owner, &request.owner);
        request.index = static_cast<int32_t>(index);
        request.worker = worker;
        request.attempt = task.attempts;
        request.dispatch = task.dispatch;
        request.priority = choice.rank;
        request.device = job.device;
        request.channel = job.channel;
        request.callback = job.callback;
        request.handle = task.handle;
        return request;
    }

    void accept(Index index, const cy_assignment& request, int32_t code, int64_t elapsed)
    {
        const auto& job = jobs_[index];
        auto& task = result_[index];
        if (job.device)
            --endpoints_.at(job.device).active;
        --active_;
        ++event_id_;
        task.elapsed_us += elapsed;
        task.owner = request.owner;

        if (code == CY_OK || (job.flags & CY_QUIET)) {
            finish(index, CY_TASK_SUCCESS, CY_OK);
        } else if (code == CY_DEFERRED && task.attempts < job.attempts) {
            task.state = CY_TASK_RECOVERABLE;
            task.status = code;
        } else if (code == CY_DEFERRED) {
            finish(index, CY_TASK_HELD, code);
        } else {
            finish(index, CY_TASK_FAILED, code);
        }
    }

    void settle()
    {
        for (Index i = 0; i < count_; ++i) {
            auto& task = result_[i];
            if (task.state != CY_TASK_WAITING && task.state != CY_TASK_RECOVERABLE)
                continue;
            if (jobs_[i].predecessor)
                finish(i, CY_TASK_DEPENDENCY, CY_DEFERRED);
            else
                finish(i, CY_TASK_NO_DEVICE, CY_DEFERRED);
        }
        closing_ = true;
    }

    const cy_work_item *jobs_;
    const Index count_;
    const cy_pool_options options_;
    cy_work_handler handler_;
    void *target_;
    cy_work_result *result_;
    cy_pool_metrics& stats_;
    std::vector<cy_task_rank> ranks_;
    std::map<int32_t, Station> endpoints_;

    std::mutex mutex_;
    std::condition_variable event_;
    std::exception_ptr fault_;
    bool running_ = false;
    bool closing_ = false;
    int32_t dispatches_ = 0;
    int32_t active_ = 0;
    int32_t done_ = 0;
    uint64_t event_id_ = 0;
};

} // namespace

cy_status cy_run_group(
    const cy_work_item *jobs, size_t count, const cy_machine *machines, size_t size,
    const cy_pool_options *settings, cy_work_handler process, void *target,
    cy_work_result *results, cy_pool_metrics *metrics
)
{
    if (count > size_t(std::numeric_limits<int32_t>::max()))
        return CY_CAPACITY;
    try {
        Pool batch(jobs, count, *settings, process, target, results, *metrics);
        if (const auto status = batch.configure(machines, size); status != CY_OK)
            return status;
        return batch.run();
    } catch (const std::bad_alloc&) {
        return CY_CAPACITY;
    } catch (const std::system_error&) {
        return CY_DEFERRED;
    } catch (...) {
        return CY_INCOMPLETE;
    }
}
