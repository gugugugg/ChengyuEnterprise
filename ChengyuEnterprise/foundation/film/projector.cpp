#include "layout.hpp"
#include <cstring>
#include <memory>
#include <new>

namespace microform {

Focus::Focus() : busy(false)
{
    std::memset(&slide, 0, sizeof(slide));
}

void Focus::load(uint32_t index, uint32_t visit, const cy_film_card &card,
                 const cy_frame_position &part)
{
    busy = true;
    slide.slot = index;
    slide.visit = visit;
    slide.number = card.number;
    slide.leaf = card.first;
    slide.column = part.column;
    slide.row = part.row;
    slide.segment = card.span;
    slide.address = card.offset;
    slide.length = card.length;
    slide.marks = card.marks;
    slide.amount = card.amount;
    slide.tax = card.tax;
    slide.units = card.units;
    std::memcpy(slide.reference, card.reference, sizeof(slide.reference));
}

}

cy_status cy_film_open(const cy_film_format *form, const cy_film_card *rows,
                       size_t count, cy_film_reader **result)
{
    *result = nullptr;
    if (!count)
        return CY_INCOMPLETE;
    try {
        std::unique_ptr<cy_film_reader> unit(new cy_film_reader(*form, rows, count));
        cy_status rc = unit->book.compose();
        if (rc == CY_OK)
            *result = unit.release();
        return rc;
    } catch (const std::bad_alloc &) {
        return CY_CAPACITY;
    }
}

void cy_film_close(cy_film_reader *reader)
{
    delete reader;
}

uint32_t cy_film_leaves(const cy_film_reader *reader)
{
    return static_cast<uint32_t>(reader->book.pages.size());
}

uint32_t cy_film_frames(const cy_film_reader *reader)
{
    return static_cast<uint32_t>(reader->book.frames.size());
}

cy_status cy_film_assign(const cy_film_reader *reader, uint32_t number, cy_film_card *out)
{
    const cy_film_card *entry = reader->book.at(number);
    if (!entry)
        return CY_NOT_FOUND;
    *out = *entry;
    return CY_OK;
}

cy_status cy_film_frame(const cy_film_reader *reader, uint32_t frame, cy_frame_position *out)
{
    const auto &pieces = reader->book.frames;
    if (frame < 1 || frame > pieces.size())
        return CY_NOT_FOUND;
    *out = pieces[frame-1];
    return CY_OK;
}

cy_status cy_film_page(const cy_film_reader *reader, uint32_t leaf, cy_film_counter *out)
{
    auto page = reader->book.page(leaf);
    if (!page)
        return CY_NOT_FOUND;
    *out = page->totals;
    return CY_OK;
}

cy_status cy_film_resolve(const cy_film_reader *reader, uint32_t leaf, uint32_t column,
                          uint32_t row, cy_frame_position *out)
{
    auto page = reader->book.page(leaf);
    if (!page)
        return CY_NOT_FOUND;
    auto it = reader->book.frames.begin() + page->first - 1;
    for (uint32_t n = 0; n < page->count; ++n, ++it) {
        if (it->column != column || row < it->row)
            continue;
        if (row < it->row + it->incoming + it->count + it->outgoing) {
            *out = *it;
            return CY_OK;
        }
    }
    return CY_NOT_FOUND;
}

cy_status cy_film_range(const cy_film_reader *reader, uint32_t leaf, uint32_t *first, uint32_t *count)
{
    auto page = reader->book.page(leaf);
    if (!page)
        return CY_NOT_FOUND;
    *first = page->first;
    *count = page->count;
    return CY_OK;
}

cy_status cy_film_find(cy_film_reader *reader, const char *key, uint32_t start, uint32_t *number)
{
    *number = reader->book.position(key, start);
    return *number ? CY_OK : CY_NOT_FOUND;
}

/* 读完请合上观察窗。归还后照相台可立即换片。 */
cy_status cy_film_project(cy_film_reader *reader, uint32_t number, const cy_film_slide **view)
{
    const auto *card = reader->book.at(number);
    if (!card)
        return CY_NOT_FOUND;
    size_t first = reader->book.first_frame[number-1];
    for (uint32_t n = 0; n < 3; ++n) {
        auto &port = reader->focus[n];
        if (!port.busy) {
            port.load(n + 1, ++reader->visits, *card, reader->book.frames[first]);
            *view = &port.slide;
            return CY_OK;
        }
    }
    return CY_CAPACITY;
}

cy_status cy_film_return(cy_film_reader *reader, uint32_t slot, uint32_t visit)
{
    if (!slot || slot > 3)
        return CY_NOT_FOUND;
    auto &port = reader->focus[slot - 1];
    if (!port.busy || port.slide.visit != visit)
        return CY_CLOSED;
    port.busy = false;
    return CY_OK;
}

cy_status cy_film_usage(const cy_film_reader *reader, uint32_t *busy, uint32_t *visits)
{
    *busy = 0;
    *visits = reader->visits;
    for (const auto &port : reader->focus)
        if (port.busy)
            ++*busy;
    return CY_OK;
}
