#include "cy/offline.h"

#include <algorithm>
#include <cstdint>
#include <limits>
#include <map>
#include <tuple>
#include <vector>

namespace {

typedef std::pair<int32_t, int32_t> Mailbox;
typedef std::pair<Mailbox, int64_t> PageKey;

class PageReader {
public:
    PageReader(const cy_page *rows, cy_page_decision *report, bool allow)
        : rows_(rows), report_(report), opportunistic_(allow)
    {
    }

    void resume(const cy_checkpoint& state)
    {
        const Mailbox box(state.source, state.session);
        heads_[box] = state.confirmed;
        initial_[box] = state.confirmed;
    }

    void select(size_t index, int64_t time)
    {
        const cy_page& page = rows_[index];
        cy_page_decision& result = report_[index];
        result = cy_page_decision();
        const Mailbox stream(page.source, page.session);
        result.confirmed = heads_[stream];

        if (page.clock > time) {
            result.state = CY_PAGE_OUTSIDE;
            return;
        }
        if (page.sequence <= initial_[stream]) {
            result.state = CY_PAGE_KNOWN;
            return;
        }

        const PageKey key(stream, page.sequence);
        const auto it = unique_.find(key);
        if (it == unique_.end()) {
            unique_.emplace(key, index);
            return;
        }
        size_t original = it->second;
        const auto& prior = rows_[original];
        if (page.content == prior.content) {
            result.state = CY_PAGE_REPEAT;
        } else if (page.revision > prior.revision) {
            report_[original].state = CY_PAGE_REPEAT;
            it->second = index;
        } else if (page.revision < prior.revision) {
            result.state = CY_PAGE_REPEAT;
        } else {
            result.state = CY_PAGE_CONFLICT;
            report_[original].state = CY_PAGE_CONFLICT;
        }
    }

    void dispatch()
    {
        for (const auto& item : unique_) {
            const auto index = item.second;
            auto& report = report_[index];
            const auto& row = rows_[index];
            auto& head = heads_[item.first.first];
            if (report.state == CY_PAGE_CONFLICT)
                continue;

            if (head < row.sequence - 1) {
                report.first_missing = head + 1;
                report.last_missing = row.sequence - 1;
                if (!opportunistic_) {
                    report.state = CY_PAGE_HELD;
                    report.confirmed = head;
                    continue;
                }
            }
            head = row.sequence;
            report.confirmed = head;
            report.state = CY_PAGE_READY;
            ready_.push_back(index);
        }
        std::stable_sort(ready_.begin(), ready_.end(), [this](size_t left, size_t right) {
            const auto& a = rows_[left];
            const auto& b = rows_[right];
            return std::tie(a.clock, a.source, a.session, a.sequence) <
                   std::tie(b.clock, b.source, b.session, b.sequence);
        });
        int32_t position = 0;
        for (size_t index : ready_)
            report_[index].position = ++position;
    }

private:
    const cy_page *rows_;
    cy_page_decision *report_;
    bool opportunistic_;
    std::map<Mailbox, int64_t> heads_;
    std::map<Mailbox, int64_t> initial_;
    std::map<PageKey, size_t> unique_;
    std::vector<size_t> ready_;
};

} // namespace

cy_status cy_organize_pages(
    const cy_page *pages, size_t count, const cy_checkpoint *start, size_t streams,
    int64_t through, int32_t accept_partial, cy_page_decision *decisions
)
{
    try {
        if (count > static_cast<size_t>(std::numeric_limits<int32_t>::max()))
            return CY_CAPACITY;
        PageReader process(pages, decisions, accept_partial != 0);
        for (size_t i = 0; i < streams; ++i)
            process.resume(start[i]);
        for (size_t i = 0; i < count; ++i) {
            if (pages[i].sequence < 1)
                return CY_BAD_ENTRY;
            process.select(i, through);
        }
        process.dispatch();
        return CY_OK;
    } catch (const std::bad_alloc&) {
        return CY_CAPACITY;
    }
}
