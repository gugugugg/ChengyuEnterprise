#ifndef CY_SYMBOL_H
#define CY_SYMBOL_H

#include "cy/base.h"

enum cy_symbology {
    CY_EAN13 = 1,
    CY_EAN8 = 2,
    CY_UPCA = 3,
    CY_CODE39 = 4
};

struct cy_symbol {
    int32_t format;
    int32_t check;
    int32_t left;
    int32_t right;
    int32_t ratio;
};

struct cy_reading {
    int32_t format;
    int32_t reverse;
    int32_t check;
    int32_t unit;
    int32_t margin;
    int32_t drift;
    size_t symbols;
};

CY_BEGIN
CY_API cy_status cy_symbol_draw(
    const struct cy_symbol *settings, const char *text,
    char *modules, size_t capacity, size_t *written
);
CY_API cy_status cy_symbol_read(
    const struct cy_symbol *settings, const char *modules, size_t count,
    char *text, size_t capacity, struct cy_reading *scan
);
CY_END
#endif
