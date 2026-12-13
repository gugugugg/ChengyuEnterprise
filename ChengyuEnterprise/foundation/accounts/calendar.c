#include "cy/salesbook.h"

int32_t cy_trading_day(int32_t civil, int32_t minute, int32_t opening)
{
    int32_t at = civil;
    if (opening && minute <= opening)
        --at;
    return at;
}

cy_status cy_period_lookup(const cy_period *calendar, int32_t date, cy_day_info *info)
{
    if (calendar->first < 1 || calendar->next <= calendar->first)
        return CY_BAD_ENTRY;
    if (date < calendar->first || date >= calendar->next)
        return CY_NOT_FOUND;
    int32_t length = calendar->next - calendar->first;
    if (length != 364 && length != 371)
        return CY_UNSUPPORTED;
    if (calendar->extra_period < 1 || calendar->extra_period > 12)
        return CY_BAD_ENTRY;

    int32_t total = 0;
    for (int month = 0; month < 12; month++) {
        if (calendar->weeks[month] < 1 || calendar->weeks[month] > 6)
            return CY_BAD_ENTRY;
        total += calendar->weeks[month];
    }
    if (total != 52)
        return CY_INCONSISTENT;

    int week = (date - calendar->first) / 7;
    int cursor = 0;
    for (int index = 0; index < 12; ++index) {
        int increment = calendar->weeks[index];
        int base_length = increment;
        if (length == 371 && index + 1 == calendar->extra_period)
            ++increment;
        if (week >= cursor + increment) {
            cursor += increment;
            continue;
        }

        info->day = date;
        info->weekday = (date - 1) % 7;
        info->week = week + 1;
        info->period = index + 1;
        info->quarter = index / 3 + 1;
        info->part = week - cursor + 1;
        info->first_day = calendar->first + 7 * cursor;
        info->day_of_period = 1 + date - info->first_day;
        info->next = info->first_day + increment * 7;
        info->last_day = info->next - 1;
        info->extra = info->part > base_length;
        return CY_OK;
    }
    return CY_INCONSISTENT;
}
