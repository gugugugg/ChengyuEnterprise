#include "cy/forex.h"

#include <cstdint>
#include <limits>
#include <optional>
#include <tuple>

namespace {

using Position = std::tuple<bool, int64_t, int32_t>;

class Selector {
public:
    explicit Selector(const cy_quote_filter& request) : filter_(request) {}

    void consider(const cy_quote_rate& record, size_t index)
    {
        if (!record.enabled || record.currency != filter_.currency)
            return;
        if (record.effective > filter_.at)
            return;
        if (record.revoked && record.revoked < filter_.at)
            return;
        if (record.region && record.region != filter_.region)
            return;
        const auto age = static_cast<__int128>(filter_.at) - record.effective;
        if (filter_.max_age > 0 && age > filter_.max_age)
            return;

        const Position order(record.region == filter_.region, record.effective, record.revision);
        if (score_ && *score_ >= order)
            return;
        score_ = order;
        winner_.row = static_cast<int32_t>(index + 1);
        winner_.revision = record.revision;
        winner_.price = rate(record);
        winner_.age = age > INT64_MAX ? INT64_MAX : static_cast<int64_t>(age);
        winner_.generic = record.region == 0;
    }

    cy_status choose(cy_quote_pick& answer) const
    {
        if (!score_)
            return CY_NOT_FOUND;
        if (winner_.price <= 0)
            return CY_BAD_ENTRY;
        answer = winner_;
        return CY_OK;
    }

private:
    int64_t rate(const cy_quote_rate& record) const
    {
        switch (filter_.side) {
        case CY_ACQUIRE:
            return record.buy;
        case CY_DISPOSE:
            return record.sell;
        default:
            return record.mid;
        }
    }

    const cy_quote_filter filter_;
    std::optional<Position> score_;
    cy_quote_pick winner_{};
};

} // namespace

cy_status cy_find_rate(
    const cy_quote_rate *series, size_t count, const cy_quote_filter *conditions,
    cy_quote_pick *result
)
{
    if (count > static_cast<size_t>(std::numeric_limits<int32_t>::max()))
        return CY_CAPACITY;
    Selector lookup(*conditions);
    for (size_t i = 0; i < count; ++i)
        lookup.consider(series[i], i);
    return lookup.choose(*result);
}
