#include "cy/terminal.h"

#include <stdbool.h>

static uint32_t width_at(
    const struct cy_glyph *cell, uint32_t tab, size_t position, uint32_t prefix
)
{
    if ((cell->flags & CY_TABS) == 0)
        return cell->columns;
    return tab - (uint32_t)((position + prefix) % tab);
}

/* 连续的货号、电话号码和数量单位优先留在同一行。 */
static bool separable(const struct cy_glyph *previous, const struct cy_glyph *next)
{
    if ((previous->flags & CY_LEADING) || (next->flags & CY_TRAILING))
        return false;
    if (next->flags & CY_NOBREAK)
        return false;
    if (previous->flags & (CY_TABS | CY_SPACE))
        return true;
    if ((previous->flags & CY_WORD) && (next->flags & CY_WORD))
        return false;
    return true;
}

static void set_run(
    struct cy_run *result, size_t start, size_t stop, uint32_t width,
    uint32_t bytes, unsigned int prefix, unsigned int reason
)
{
    result->start = start;
    result->stop = stop;
    result->columns = width;
    result->bytes = bytes;
    result->prefix = prefix;
    result->stop_reason = reason;
}

cy_status cy_wrap_run(
    const struct cy_glyph *text, size_t count, size_t start,
    const struct cy_paper *mode, struct cy_run *result
)
{
    size_t cursor;
    const uint32_t prefix = start ? mode->indent : 0;
    uint32_t width = prefix;
    uint32_t bytes = prefix;
    struct cy_run possible = {0};

    if (start > count || mode->columns <= mode->indent || !mode->tab)
        return CY_BAD_ENTRY;
    for (cursor = start; cursor < count; ++cursor) {
        const struct cy_glyph *current = &text[cursor];
        const uint32_t advance = width_at(current, mode->tab, cursor - start, prefix);
        if (mode->words && cursor > start && separable(current - 1, current)) {
            set_run(&possible, start, cursor, width, bytes, prefix, CY_TEXT_WRAP);
        }
        if (advance > mode->columns - width) {
            if (cursor == start) {
                set_run(result, start, cursor + 1, width + advance,
                        bytes + current->bytes, prefix, CY_NO_ROOM);
            } else if (possible.stop > start) {
                *result = possible;
            } else {
                set_run(result, start, cursor, width, bytes, prefix, CY_FULL_ROW);
            }
            return CY_OK;
        }
        width += advance;
        bytes += (current->flags & CY_TABS) ? advance : current->bytes;
    }
    set_run(result, start, count, width, bytes, prefix, CY_END_LINE);
    return CY_OK;
}

cy_status cy_wrap_block(
    const struct cy_glyph *text, size_t count, const struct cy_paper *mode,
    struct cy_run *runs, size_t capacity, size_t *written
)
{
    size_t start = 0;
    size_t rows = 0;
    do {
        if (rows >= capacity)
            return CY_CAPACITY;
        const cy_status result = cy_wrap_run(text, count, start, mode, &runs[rows]);
        if (result != CY_OK)
            return result;
        start = runs[rows].stop;
        ++rows;
    } while (start < count);
    *written = rows;
    return CY_OK;
}
