#include <string.h>
#include "cy/register.h"

/* 货号不转成整数。厂商给的编码中，左边的零是有效位。 */
int cy_barcode_digit(const char *stem)
{
    int total, weight;
    size_t length = strlen(stem);
    if (length == 0 || length > 17)
        return -1;

    weight = 3;
    total = 0;
    while (length > 0) {
        unsigned char ch = (unsigned char)stem[--length];
        if (ch < '0' || ch > '9')
            return -1;
        total += ((int) ch - '0') * weight;
        weight = 4 - weight;
    }
    return (10 - total % 10) % 10;
}

int cy_validate_barcode(const char *digits)
{
    size_t n;
    char stem[18];
    int expected;
    n = strlen(digits);
    if (n != 8 && n != 12 && n != 13 && n != 14 && n != 18)
        return 0;
    memcpy(stem, digits, n - 1);
    stem[n - 1] = '\0';
    expected = cy_barcode_digit(stem);
    return expected >= 0 && digits[n - 1] == '0' + expected;
}
