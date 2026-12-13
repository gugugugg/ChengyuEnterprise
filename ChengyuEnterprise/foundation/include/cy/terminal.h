#ifndef CY_TERMINAL_H
#define CY_TERMINAL_H

#include "cy/base.h"

enum cy_print_atom {
    CY_CHAR = 0,
    CY_TABS = 1,
    CY_SPACE = 2,
    CY_WORD = 4,
    CY_LEADING = 8,
    CY_TRAILING = 16,
    CY_NOBREAK = 32
};

struct cy_glyph {
    uint16_t columns;
    uint16_t bytes;
    uint32_t flags;
};

struct cy_paper {
    uint32_t columns;
    uint32_t tab;
    uint32_t indent;
    uint32_t words;
};

struct cy_run {
    size_t start;
    size_t stop;
    uint32_t columns;
    uint32_t bytes;
    uint32_t prefix;
    uint32_t stop_reason;
};

enum cy_cut_reason {
    CY_END_LINE = 1,
    CY_FULL_ROW,
    CY_TEXT_WRAP,
    CY_NO_ROOM
};

struct cy_stock_join {
    cy_quantity merged;
    cy_quantity available;
    cy_quantity local_delta;
    cy_quantity remote_delta;
    int32_t conflict;
};

struct cy_branch_count {
    cy_quantity book;
    cy_quantity counted;
    cy_quantity entering;
    cy_quantity leaving;
    cy_quantity pending;
    cy_quantity damaged;
};

struct cy_count_delta {
    cy_quantity projected;
    cy_quantity adjustment;
    cy_quantity salable;
    cy_quantity isolated;
    cy_quantity shortage;
    int32_t review;
};

CY_BEGIN

CY_API cy_status cy_wrap_run(
    const struct cy_glyph *text, size_t count, size_t start,
    const struct cy_paper *mode, struct cy_run *result
);
CY_API cy_status cy_wrap_block(
    const struct cy_glyph *text, size_t count, const struct cy_paper *mode,
    struct cy_run *runs, size_t capacity, size_t *written
);
CY_API cy_status cy_join_stock(
    cy_quantity local, cy_quantity remote, cy_quantity baseline,
    cy_quantity reserved, struct cy_stock_join *out
);
CY_API cy_status cy_branch_review(
    const struct cy_branch_count *source, int32_t tolerance_bp,
    cy_quantity tolerance_milli, struct cy_count_delta *result
);

CY_END
#endif
