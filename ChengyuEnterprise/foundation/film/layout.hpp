#ifndef FILM_LAYOUT_HPP
#define FILM_LAYOUT_HPP

#include "cy/folio.h"
#include <vector>
#include <map>
#include <string>

namespace microform {

struct Page {
    uint32_t first;
    uint32_t count;
    cy_film_counter totals;

    Page(uint32_t first_frame, uint32_t leaf, uint32_t room);
    void place(const cy_frame_position &position, const cy_film_card &card);
};

struct Focus {
    cy_film_slide slide;
    bool busy;

    Focus();
    void load(uint32_t slot, uint32_t visit, const cy_film_card &card, const cy_frame_position &part);
};

struct Layout {
    cy_film_format form;
    std::vector<cy_film_card> cards;
    std::vector<cy_frame_position> frames;
    std::vector<uint32_t> first_frame;
    std::vector<Page> pages;
    std::map<std::string, std::vector<uint32_t> > directory;

    Layout(const cy_film_format &format, const cy_film_card *source, size_t count);
    cy_status compose();
    const cy_film_card *at(uint32_t number) const;
    const Page *page(uint32_t leaf) const;
    uint32_t position(const std::string &key, uint32_t from) const;

private:
    uint32_t column;
    uint32_t cursor;

    uint32_t room() const;
    uint32_t left() const;
    void turn();
    void advance();
    void place(cy_film_card &card);
    void mark(const cy_film_card &card, uint32_t first, uint32_t count, bool more);
    uint32_t part(uint32_t first, uint32_t rest, uint32_t capacity) const;
    void add_key(const char *key, uint32_t number);
};

}

struct cy_film_reader {
    microform::Layout book;
    microform::Focus focus[3];
    uint32_t visits;

    cy_film_reader(const cy_film_format &f, const cy_film_card *p, size_t count)
        : book(f,p,count), visits(0) {}
};

#endif
