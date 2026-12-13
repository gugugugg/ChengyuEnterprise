#include "cy/placard.h"

#include <algorithm>
#include <cstddef>
#include <future>
#include <utility>
#include <vector>

namespace {

struct Envelope {
    const sg_label *stock;
    std::uint32_t ordinal;
};

struct Ticket {
    sg_record route;
    const sg_screen *page;
};

using Run = std::vector<Envelope>;
using Set = std::vector<Run>;

class Strip {
    sg_range range_;
    sg_tray tray_{};
    sg_listener output_;
    void *target_;
    sg_metering meter_{};
    std::vector<Ticket> items_;

public:
    Strip(const sg_range& range, sg_listener output, void *target) :
        range_(range), output_(output), target_(target)
    {
        sg_reset(&tray_, &range_);
    }

    sg_metering run(const Run& run)
    {
        for (const auto& line : run) {
            const auto& input = *line.stock;
            if (zone_ != input.address / 100u) {
                turn();
                zone_ = input.address / 100u;
            }
            if (range_.bundle == items_.size())
                turn();
            type(line);
            if (range_.trace)
                proof();
        }
        turn();
        meter_.ribbon = tray_.count;
        meter_.retired = tray_.generation - tray_.count;
        return meter_;
    }

private:
    std::uint32_t zone_ = 0;

    void type(const Envelope& input)
    {
        const auto& item = *input.stock;
        Ticket ticket{};
        ticket.route.input = input.ordinal;
        ticket.route.outlet = zone_;
        ticket.route.position = item.address % 100u;
        ticket.route.address = item.address;
        ticket.route.print_id = item.printing;
        ticket.route.page = meter_.pages + 1;
        ticket.route.row = static_cast<std::uint16_t>(items_.size() + 1);
        ticket.route.air = range_.channel;
        ticket.page = sg_borrow(&tray_, &item);
        ticket.route.status = ticket.page ? CY_OK : CY_BAD_ENTRY;
        if (item.marks & SG_MEMORY)
            ticket.route.status = CY_DEFERRED;
        items_.push_back(ticket);
        meter_.greatest = std::max(meter_.greatest, tray_.count);
    }

    void proof()
    {
        // 行印机打完才允许联接器改写本栏。
        turn();
    }

    void turn()
    {
        if (items_.empty())
            return;
        ++meter_.pages;
        for (auto& entry : items_) {
            if (entry.page)
                entry.route.image = *entry.page;
            int32_t outcome = output_(&entry.route, target_);
            ++meter_.emitted;
            if (outcome == CY_DEFERRED) {
                ++meter_.waits;
                continue;
            }
            if (entry.page)
                sg_abandon(&tray_, entry.page);
            if (outcome == CY_OK)
                ++meter_.changed;
        }
        items_.clear();
    }
};

Set dispatch(const sg_label *input, size_t count, unsigned groups)
{
    Set folded(groups);
    for (size_t i = 0; i < count; ++i) {
        unsigned aisle = input[i].address / 100u;
        auto& group = folded[aisle % groups];
        group.push_back({input + i, static_cast<std::uint32_t>(i + 1)});
    }
    return folded;
}

void post(sg_metering *book, const sg_metering& unit)
{
    book->pages += unit.pages;
    book->changed += unit.changed;
    book->waits += unit.waits;
    book->greatest = std::max(book->greatest, unit.greatest);
    book->ribbon += unit.ribbon;
    book->retired += unit.retired;
    book->emitted += unit.emitted;
    ++book->strip;
}

} // namespace

cy_status cy_sg_frame(const sg_label *labels, size_t count, const sg_range *profile,
                      sg_listener notify, void *context, sg_metering *stats)
{
    *stats = sg_metering{};
    if (count == 0)
        return CY_OK;
    unsigned groups = std::max(1u, std::min(profile->workers, 4u));
    try {
        auto inventory = dispatch(labels, count, groups);
        std::vector<std::future<sg_metering>> handsets;
        for (const auto& batch : inventory) {
            if (batch.empty())
                continue;
            auto deliver = [profile, notify, context](const Run *bundle) {
                Strip strip(*profile, notify, context);
                return strip.run(*bundle);
            };
            if (groups == 1)
                post(stats, deliver(&batch));
            else
                handsets.push_back(std::async(std::launch::async, deliver, &batch));
        }
        for (auto& phone : handsets)
            post(stats, phone.get());
    } catch (const std::exception&) {
        return CY_INCOMPLETE;
    }
    return CY_OK;
}
