#ifndef CY_REGISTER_H
#define CY_REGISTER_H

#include "cy/base.h"

typedef struct cy_rate_line {
    cy_amount unit_price;
    cy_quantity qty_milli;
    int32_t discount_bp;
    int32_t tax_bp;
} cy_rate_line;

typedef struct cy_totals {
    cy_amount gross;
    cy_amount discount;
    cy_amount net;
    cy_amount tax;
    cy_amount ex_tax;
} cy_totals;

CY_BEGIN
CY_API cy_status cy_rate(const cy_rate_line *line, cy_totals *out);
CY_API cy_status cy_extend(
    const cy_rate_line *lines, size_t count, cy_totals *detail, cy_totals *sum
);
CY_API int cy_barcode_digit(const char *stem);
CY_API int cy_validate_barcode(const char *digits);
CY_END

#endif
