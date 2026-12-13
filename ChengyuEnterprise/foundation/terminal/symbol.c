#include "cy/register.h"
#include "cy/symbol.h"

#include <string.h>

static const char *left_digit[] = {
    "0001101", "0011001", "0010011", "0111101", "0100011",
    "0110001", "0101111", "0111011", "0110111", "0001011"
};

static const char *prefix[] = {
    "LLLLLL", "LLGLGG", "LLGGLG", "LLGGGL", "LGLLGG",
    "LGGLLG", "LGGGLL", "LGLGLG", "LGLGGL", "LGGLGL"
};

static const char code39[] = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ-. $/+%*";
static const unsigned short widths39[] = {
    0x034, 0x121, 0x061, 0x160, 0x031, 0x130, 0x070, 0x025, 0x124, 0x064,
    0x109, 0x049, 0x148, 0x019, 0x118, 0x058, 0x00d, 0x10c, 0x04c, 0x01c,
    0x103, 0x043, 0x142, 0x013, 0x112, 0x052, 0x007, 0x106, 0x046, 0x016,
    0x181, 0x0c1, 0x1c0, 0x091, 0x190, 0x0d0, 0x085, 0x184, 0x0c4,
    0x0a8, 0x0a2, 0x08a, 0x02a, 0x094
};

enum {
    MOD43 = 43,
    TERMINATOR = 43
};

struct strip {
    char *data;
    size_t capacity;
    size_t used;
};

static void repeat(struct strip *target, char mark, size_t count)
{
    if (target->data && target->used <= target->capacity && count <= target->capacity - target->used)
        memset(target->data + target->used, mark, count);
    target->used += count;
}

static void pattern(struct strip *target, const char *data)
{
    while (*data)
        repeat(target, *data++, 1);
}

static char digit_bit(int digit, char parity, int position)
{
    int index = parity == 'G' ? 6 - position : position;
    char value = left_digit[digit][index];
    if (parity == 'L')
        return value;
    return value == '0' ? '1' : '0';
}

static void write_digit(struct strip *target, int digit, char parity)
{
    for (int i = 0; i < 7; ++i)
        repeat(target, digit_bit(digit, parity, i), 1);
}

static cy_status draw_ean(struct strip *out, const char *text, int format)
{
    const size_t count = strlen(text);
    const int small = format == CY_EAN8;
    const int upc = format == CY_UPCA;
    if (count != (size_t)(small ? 8 : (upc ? 12 : 13)))
        return CY_BAD_ENTRY;
    if (!cy_validate_barcode(text))
        return CY_INCONSISTENT;
    const int side = small ? 4 : 6;
    const int first = small || upc ? 0 : *text++ - '0';
    pattern(out, "101");
    for (int i = 0; i < side; ++i)
        write_digit(out, *text++ - '0', prefix[first][i]);
    pattern(out, "01010");
    for (int i = 0; i < side; ++i)
        write_digit(out, *text++ - '0', 'R');
    pattern(out, "101");
    return CY_OK;
}

static void write39(struct strip *target, size_t symbol, int ratio)
{
    unsigned short flags = widths39[symbol];
    for (int i = 0; i < 9; ++i) {
        size_t quantity = flags & (0x100U >> i) ? (size_t)ratio : 1;
        repeat(target, i % 2 ? '0' : '1', quantity);
    }
}

static cy_status draw39(struct strip *out, const char *text, const struct cy_symbol *settings)
{
    int sum = 0;
    if (!text[0] || (settings->ratio != 2 && settings->ratio != 3))
        return CY_BAD_ENTRY;
    write39(out, TERMINATOR, settings->ratio);
    while (*text) {
        const char *position = strchr(code39, *text);
        if (!position || *text == '*')
            return CY_BAD_ENTRY;
        size_t index = (size_t)(position - code39);
        sum = (sum + (int)index) % MOD43;
        repeat(out, '0', 1);
        write39(out, index, settings->ratio);
        ++text;
    }
    if (settings->check) {
        repeat(out, '0', 1);
        write39(out, (size_t)sum, settings->ratio);
    }
    repeat(out, '0', 1);
    write39(out, TERMINATOR, settings->ratio);
    return CY_OK;
}

cy_status cy_symbol_draw(
    const struct cy_symbol *settings, const char *text,
    char *modules, size_t capacity, size_t *written
)
{
    if (settings->left < 0 || settings->right < 0)
        return CY_BAD_ENTRY;
    struct strip target = {modules, capacity, 0};
    repeat(&target, '0', (size_t)settings->left);
    cy_status result;
    switch (settings->format) {
    case CY_EAN13:
    case CY_EAN8:
    case CY_UPCA:
        result = draw_ean(&target, text, settings->format);
        break;
    case CY_CODE39:
        result = draw39(&target, text, settings);
        break;
    default:
        return CY_UNSUPPORTED;
    }
    if (result != CY_OK)
        return result;
    repeat(&target, '0', (size_t)settings->right);
    *written = target.used;
    return modules && target.used > capacity ? CY_CAPACITY : CY_OK;
}

struct scanner {
    const char *input;
    size_t first;
    size_t last;
    size_t offset;
    int reverse;
};

static size_t remaining(const struct scanner *reader)
{
    return (reader->last - reader->first) - reader->offset;
}

static char at(const struct scanner *reader, size_t relative)
{
    size_t index = reader->offset + relative;
    if (reader->reverse)
        return reader->input[reader->last - 1 - index];
    return reader->input[reader->first + index];
}

static int token(struct scanner *reader, const char *value)
{
    const size_t length = strlen(value);
    if (remaining(reader) < length)
        return 0;
    for (size_t i = 0; i < length; ++i)
        if (at(reader, i) != value[i])
            return 0;
    reader->offset += length;
    return 1;
}

static int read_digit(struct scanner *reader, char parity)
{
    if (remaining(reader) < 7)
        return -1;
    for (int number = 0; number <= 9; ++number) {
        int bit;
        for (bit = 0; bit < 7; ++bit)
            if (at(reader, (size_t)bit) != digit_bit(number, parity, bit))
                break;
        if (bit == 7) {
            reader->offset += 7;
            return number;
        }
    }
    return -1;
}

static cy_status scan_ean(
    struct scanner *reader, int format, char *result, size_t capacity, struct cy_reading *scan
)
{
    const int short_code = format == CY_EAN8;
    const int side = short_code ? 4 : 6;
    const int leading = format == CY_EAN13;
    const size_t width = short_code ? 67 : 95;
    const size_t length = (size_t)(side * 2 + leading);
    if (remaining(reader) != width)
        return CY_INCOMPLETE;
    if (capacity <= length)
        return CY_CAPACITY;
    if (!token(reader, "101"))
        return CY_INCONSISTENT;
    char number[14] = {0};
    char scheme[7] = "LLLLLL";
    int column = leading;
    for (int i = 0; i < side; ++i) {
        int digit = read_digit(reader, 'L');
        if (digit < 0 && leading) {
            digit = read_digit(reader, 'G');
            scheme[i] = 'G';
        }
        if (digit < 0)
            return CY_INCONSISTENT;
        number[column++] = (char)('0' + digit);
    }
    if (leading) {
        for (int digit = 0; digit < 10; ++digit)
            if (!strcmp(prefix[digit], scheme))
                number[0] = (char)('0' + digit);
        if (!number[0])
            return CY_INCONSISTENT;
    }
    if (!token(reader, "01010"))
        return CY_INCONSISTENT;
    for (int i = 0; i < side; ++i) {
        const int digit = read_digit(reader, 'R');
        if (digit < 0)
            return CY_INCONSISTENT;
        number[column++] = (char)('0' + digit);
    }
    if (!token(reader, "101") || !cy_validate_barcode(number))
        return CY_INCONSISTENT;
    scan->symbols = length;
    scan->check = number[length - 1] - '0';
    memcpy(result, number, length + 1);
    return CY_OK;
}

static int read39(struct scanner *reader, size_t ratio)
{
    unsigned short flags = 0;
    for (int i = 0; i < 9; ++i) {
        char expected = i % 2 ? '0' : '1';
        size_t count = 0;
        while (remaining(reader) && at(reader, 0) == expected) {
            ++reader->offset;
            ++count;
        }
        if (count == ratio)
            flags |= 0x100U >> i;
        else if (count != 1)
            return -1;
    }
    for (int i = 0; i <= TERMINATOR; ++i)
        if (widths39[i] == flags)
            return i;
    return -1;
}

static cy_status scan39(
    struct scanner *reader, const struct cy_symbol *settings, char *result,
    size_t capacity, struct cy_reading *scan
)
{
    const size_t ratio = (size_t)settings->ratio;
    if ((ratio != 2 && ratio != 3) || read39(reader, ratio) != TERMINATOR)
        return CY_INCONSISTENT;
    size_t length = 0;
    int sum = 0;
    int last = 0;
    while (token(reader, "0")) {
        const int current = read39(reader, ratio);
        if (current < 0)
            return CY_INCONSISTENT;
        if (current == TERMINATOR) {
            if (!length || remaining(reader))
                return CY_INCONSISTENT;
            if (settings->check) {
                if (length < 2 || sum != last)
                    return CY_INCONSISTENT;
                scan->check = last;
                --length;
            } else {
                scan->check = -1;
            }
            result[length] = '\0';
            scan->symbols = length;
            return CY_OK;
        }
        if (length + 1 >= capacity)
            return CY_CAPACITY;
        result[length++] = code39[current];
        sum = (sum + last) % MOD43;
        last = current;
    }
    return CY_INCOMPLETE;
}

cy_status cy_symbol_read(
    const struct cy_symbol *settings, const char *modules, size_t count,
    char *text, size_t capacity, struct cy_reading *scan
)
{
    struct scanner reader = {modules, 0, count, 0, 0};
    while (reader.first < count && modules[reader.first] == '0')
        ++reader.first;
    while (reader.first < reader.last && modules[reader.last - 1] == '0')
        --reader.last;
    const size_t right = count - reader.last;
    const size_t margin = reader.first < right ? reader.first : right;
    if (!remaining(&reader))
        return CY_INCOMPLETE;
    scan->format = settings->format;
    scan->margin = margin < INT32_MAX ? (int32_t)margin : INT32_MAX;
    scan->unit = 1;
    scan->drift = 0;
    cy_status result = CY_UNSUPPORTED;
    for (int mirror = 0; mirror < 2; ++mirror) {
        reader.offset = 0;
        reader.reverse = mirror;
        if (settings->format == CY_CODE39)
            result = scan39(&reader, settings, text, capacity, scan);
        else if (settings->format >= CY_EAN13 && settings->format <= CY_UPCA)
            result = scan_ean(&reader, settings->format, text, capacity, scan);
        if (result == CY_OK) {
            scan->reverse = mirror;
            break;
        }
    }
    return result;
}
