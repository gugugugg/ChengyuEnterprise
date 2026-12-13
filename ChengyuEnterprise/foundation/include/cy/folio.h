#ifndef CY_FOLIO_H
#define CY_FOLIO_H

#include "base.h"

CY_BEGIN

/* 卷内地址均从第一条正文开始计算，目录和带头不占正文地址。 */
enum cy_jacket_format {
    CY_JACKET_SIZE = 128,
    CY_JACKET_REFERENCE = 28,
    CY_JACKET_LEGACY = 2,
    CY_JACKET_STORE = 3
};

enum cy_film_marks {
    CY_FILM_REVERSED = 1,
    CY_FILM_CLIENT = 2,
    CY_FILM_CROSS = 4,
    CY_FILM_ONLINE = 8,
    CY_FILM_ADJUSTMENT = 16,
    CY_FILM_CANCELLED = 32,
    CY_FILM_CONTAINS_TAX = 64,
    CY_FILM_PRIOR_DAY = 128,
    CY_FILM_SHIFT_END = 256
};

enum cy_film_record {
    CY_FILM_TICKET = 'S',
    CY_FILM_REFUND = 'R',
    CY_FILM_JOURNAL = 'J',
    CY_FILM_INVOICE = 'I',
    CY_FILM_TRANSFER = 'W',
    CY_FILM_SHIFT = 'C'
};

typedef struct cy_film_card {
    cy_amount amount;
    cy_amount tax;
    cy_quantity units;
    uint32_t trading_day;
    uint32_t calendar_day;
    uint32_t second;
    uint32_t number;
    uint32_t offset;
    uint32_t length;
    uint32_t lines;
    uint32_t first;
    uint32_t span;
    uint16_t marks;
    uint8_t series;
    uint8_t decimals;
    char money[4];
    char store[8];
    char reference[CY_JACKET_REFERENCE + 1];
    char parent[CY_JACKET_REFERENCE + 1];
} cy_film_card;

CY_API uint16_t cy_film_clock(uint32_t second);
CY_API uint32_t cy_film_second(uint16_t clock);
CY_API cy_status cy_film_pack(const cy_film_card *card, uint32_t edition, uint8_t *image);
CY_API cy_status cy_film_read(const uint8_t *image, cy_film_card *card);
CY_API cy_status cy_film_totals(
    const cy_film_card *entries, size_t count, uint8_t category,
    uint32_t from_day, uint32_t to_day, cy_film_card *summary
);

/* 调页器分栏。首段保留票头，末段与小计留在同一面。 */
typedef struct cy_film_format {
    uint32_t height;
    uint32_t columns;
    uint32_t gutter;
    uint32_t top;
    uint32_t bottom;
    uint32_t first_lines;
    uint32_t last_lines;
    uint32_t resume;
    uint32_t captions;
    uint32_t separate_day;
    uint32_t separate_series;
} cy_film_format;

typedef struct cy_frame_position {
    uint32_t leaf;
    uint32_t column;
    uint32_t row;
    uint32_t number;
    uint32_t line;
    uint32_t count;
    uint32_t incoming;
    uint32_t outgoing;
} cy_frame_position;

typedef struct cy_film_counter {
    uint32_t leaf;
    uint32_t columns;
    uint32_t documents;
    uint32_t starts;
    uint32_t ends;
    uint32_t continuations;
    uint32_t used;
    uint32_t free_lines;
    uint32_t first_day;
    uint32_t last_day;
    cy_amount turnover;
    cy_amount taxable;
    cy_amount cash_returned;
    cy_quantity units;
} cy_film_counter;

typedef struct cy_film_reader cy_film_reader;

CY_API cy_status cy_film_open(
    const cy_film_format *form, const cy_film_card *rows, size_t count, cy_film_reader **result
);
CY_API void cy_film_close(cy_film_reader *reader);
CY_API uint32_t cy_film_leaves(const cy_film_reader *reader);
CY_API uint32_t cy_film_frames(const cy_film_reader *reader);
CY_API cy_status cy_film_assign(const cy_film_reader *reader, uint32_t number, cy_film_card *card);
CY_API cy_status cy_film_frame(const cy_film_reader *reader, uint32_t frame, cy_frame_position *position);
CY_API cy_status cy_film_page(const cy_film_reader *reader, uint32_t leaf, cy_film_counter *counter);
CY_API cy_status cy_film_resolve(
    const cy_film_reader *reader, uint32_t leaf, uint32_t column, uint32_t row, cy_frame_position *position
);
CY_API cy_status cy_film_range(const cy_film_reader *reader, uint32_t leaf, uint32_t *first, uint32_t *count);

/* 阅读台两块观察窗和一块投影牌共用一套目录。 */
typedef struct cy_film_slide {
    uint32_t slot;
    uint32_t visit;
    uint32_t number;
    uint32_t leaf;
    uint32_t column;
    uint32_t row;
    uint32_t segment;
    uint32_t address;
    uint32_t length;
    uint32_t marks;
    cy_amount amount;
    cy_amount tax;
    cy_quantity units;
    char reference[CY_JACKET_REFERENCE + 1];
} cy_film_slide;

CY_API cy_status cy_film_find(cy_film_reader *reader, const char *key, uint32_t start, uint32_t *number);
CY_API cy_status cy_film_project(cy_film_reader *reader, uint32_t number, const cy_film_slide **view);
CY_API cy_status cy_film_return(cy_film_reader *reader, uint32_t slot, uint32_t visit);
CY_API cy_status cy_film_usage(const cy_film_reader *reader, uint32_t *busy, uint32_t *visits);

CY_END
#endif
