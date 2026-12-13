#include "layout.hpp"
#include <algorithm>
#include <cstring>

namespace microform {

Page::Page(uint32_t first_frame, uint32_t leaf, uint32_t room)
    : first(first_frame), count(0)
{
    std::memset(&totals, 0, sizeof(totals));
    totals.leaf = leaf;
    totals.free_lines = room;
}

void Page::place(const cy_frame_position &pos, const cy_film_card &card)
{
    ++count;
    uint32_t occupied = pos.count + pos.incoming + pos.outgoing;
    totals.columns = std::max(totals.columns, pos.column);
    totals.used += occupied;
    totals.free_lines -= occupied;
    if (!totals.first_day || totals.first_day > card.trading_day)
        totals.first_day = card.trading_day;
    totals.last_day = std::max(totals.last_day, card.trading_day);
    if (pos.line == 1) {
        ++totals.starts;
        ++totals.documents;
    } else {
        ++totals.continuations;
        if (pos.column == 1)
            ++totals.documents;
    }
    if (pos.line + pos.count <= card.lines)
        return;

    ++totals.ends;
    /* 票面下方才有合计，随最后一段入页脚。 */
    if (card.marks & CY_FILM_CANCELLED)
        return;
    if (card.series == CY_FILM_TICKET || card.series == CY_FILM_REFUND) {
        totals.turnover += card.amount;
        totals.taxable += card.tax;
        totals.units += card.units;
        if (card.series == CY_FILM_REFUND)
            totals.cash_returned -= card.amount;
    }
}

Layout::Layout(const cy_film_format &format, const cy_film_card *source, size_t count)
    : form(format), cards(source, source + count), column(0), cursor(0)
{
    first_frame.reserve(count);
}

const cy_film_card *Layout::at(uint32_t number) const
{
    if (!number || number > cards.size())
        return 0;
    return &cards[number-1];
}

const Page *Layout::page(uint32_t leaf) const
{
    if (!leaf || leaf > pages.size())
        return 0;
    return &pages[leaf-1];
}

uint32_t Layout::room() const
{
    return form.height - form.top - form.bottom;
}

uint32_t Layout::left() const
{
    return cursor < room() ? room() - cursor : 0;
}

void Layout::turn()
{
    column = 1;
    cursor = 0;
    pages.push_back(Page(static_cast<uint32_t>(frames.size()) + 1,
                         static_cast<uint32_t>(pages.size()) + 1, form.columns * room()));
}

void Layout::advance()
{
    if (column == form.columns)
        turn();
    else {
        ++column;
        cursor = 0;
    }
}

void Layout::mark(const cy_film_card &card, uint32_t first, uint32_t count, bool more)
{
    cy_frame_position piece;
    piece.leaf = static_cast<uint32_t>(pages.size());
    piece.column = column;
    piece.row = cursor + form.top + 1;
    piece.number = card.number;
    piece.line = first;
    piece.count = count;
    piece.incoming = first == 1 ? 0 : form.resume;
    piece.outgoing = more ? form.captions : 0;
    frames.push_back(piece);
    pages.back().place(piece, card);
    cursor += piece.count + piece.incoming + piece.outgoing;
}

/* 首段不得只露出店头，末段不得只剩付款方式。 */
uint32_t Layout::part(uint32_t first, uint32_t rest, uint32_t capacity) const
{
    uint32_t pre = first == 1 ? 0 : form.resume;
    if (capacity <= pre)
        return 0;
    capacity -= pre;
    if (rest <= capacity)
        return rest;
    uint32_t minimum = first == 1 ? form.first_lines : 1;
    if (capacity < minimum + form.captions)
        return 0;
    if (rest <= form.last_lines)
        return 0;
    uint32_t take = std::min(capacity - form.captions, rest - form.last_lines);
    return take < minimum ? 0 : take;
}

void Layout::place(cy_film_card &card)
{
    uint32_t rest = card.lines;
    uint32_t first = 1;
    first_frame.push_back(static_cast<uint32_t>(frames.size()));
    if (cursor)
        cursor += form.gutter;
    if (rest <= room() && rest > left())
        advance();
    while (rest > 0) {
        uint32_t take = part(first, rest, left());
        if (!take) {
            advance();
            continue;
        }
        if (first == 1)
            card.first = static_cast<uint32_t>(pages.size());
        mark(card, first, take, take < rest);
        first += take;
        rest -= take;
        if (rest)
            advance();
    }
    card.span = pages.back().totals.leaf - card.first + 1;
}

void Layout::add_key(const char *key, uint32_t id)
{
    if (key && *key) {
        std::vector<uint32_t> &list = directory[key];
        if (list.empty() || list.back() != id)
            list.push_back(id);
    }
}

uint32_t Layout::position(const std::string &key, uint32_t start) const
{
    typedef std::map<std::string, std::vector<uint32_t> > Index;
    Index::const_iterator it = directory.find(key);
    if (it == directory.end())
        return 0;
    const std::vector<uint32_t> &hits = it->second;
    std::vector<uint32_t>::const_iterator found = std::lower_bound(hits.begin(), hits.end(), start);
    return found == hits.end() ? 0 : *found;
}

cy_status Layout::compose()
{
    if (form.columns == 0 || form.height <= form.top + form.bottom ||
        !form.first_lines || !form.last_lines)
        return CY_BAD_ENTRY;
    if (room() < form.resume + form.captions + form.first_lines + form.last_lines)
        return CY_CAPACITY;
    uint32_t day = 0;
    uint8_t series = 0;
    for (size_t i = 0; i < cards.size(); ++i) {
        cy_film_card &card = cards[i];
        if (!card.lines || card.number != i + 1)
            return CY_INCONSISTENT;
        if (!i || (form.separate_day && day != card.calendar_day) ||
            (form.separate_series && series != card.series))
            turn();
        day = card.calendar_day;
        series = card.series;
        add_key(card.reference, card.number);
        add_key(card.parent, card.number);
        place(card);
    }
    return CY_OK;
}

}
