#include "cy/parcel.h"
#include "DPStore.h"

#include <stdint.h>
#include <string.h>

/* DPB1 exchange roll. A cover is followed by the item table and the DPS streams.
 * Numeric fields are little endian. Blank padding belongs to the table only.
 */
enum office_heading {
    OFFICE_FORMAT = 0,
    OFFICE_OPENED = 4,
    OFFICE_REGISTER = 12,
    OFFICE_TRANSFER = 28,
    OFFICE_FILES = 52,
    OFFICE_BYTES = 56,
    OFFICE_ROWS = 60
};

enum file_heading {
    FILE_FORMAT = 0,
    FILE_CLASS = 4,
    FILE_RESPONSE = 5,
    FILE_PURPOSE = 6,
    FILE_SEQUENCE = 8,
    FILE_EDITION = 12,
    FILE_ADDRESS = 16,
    FILE_LENGTH = 20,
    FILE_DETAILS = 24,
    FILE_LABEL = 28,
    FILE_REPLACES = 52
};

static void set_uint(unsigned char *p, uint32_t value)
{
    for (int i = 0; i < 4; ++i) {
        p[i] = (unsigned char)(value & 255U);
        value >>= 8;
    }
}

static uint32_t get_uint(const unsigned char *p)
{
    uint32_t value = 0;
    for (int i = 3; i >= 0; --i)
        value = (value << 8) | p[i];
    return value;
}

static void set_label(unsigned char *dest, const char *label, size_t width)
{
    size_t i = 0;
    while (i < width && label[i] != '\0') {
        dest[i] = (unsigned char)label[i];
        ++i;
    }
    memset(dest + i, ' ', width - i);
}

static void get_label(char *dest, const unsigned char *src, size_t width)
{
    while (width && src[width - 1] == ' ')
        --width;
    memcpy(dest, src, width);
    dest[width] = '\0';
}

static int32_t disposition(const struct cy_folder_item *file)
{
    if (file->status == DP_DONE)
        return CY_COVER_READY;
    if (file->station == CY_LEGACY_COUNTER) {
        if (file->status == DP_EMPTY)
            return CY_COVER_WAIT;
        if (file->status == DP_STALE)
            return CY_COVER_ARCHIVED;
    } else if (file->station == CY_REGIONAL_HUB) {
        if (file->status == CY_OK)
            return CY_COVER_READY;
        if (file->status == CY_DEFERRED)
            return CY_COVER_WAIT;
        if (file->status == CY_CLOSED)
            return CY_COVER_ARCHIVED;
    }
    return CY_COVER_BAD;
}

static cy_status write_cover(unsigned char *out, const struct cy_folder *office)
{
    if (!office->machine[0] || !office->reference[0])
        return CY_BAD_ENTRY;
    memcpy(out + OFFICE_FORMAT, "DPB1", 4);
    set_label(out + OFFICE_OPENED, office->date, 8);
    set_label(out + OFFICE_REGISTER, office->machine, CY_FOLDER_LOCATION);
    set_label(out + OFFICE_TRANSFER, office->reference, CY_FOLDER_CODE);
    set_uint(out + OFFICE_FILES, office->items);
    set_uint(out + OFFICE_BYTES, office->bytes);
    set_uint(out + OFFICE_ROWS, office->records);
    return CY_OK;
}

static cy_status read_cover(const unsigned char *data, struct cy_folder *office)
{
    if (memcmp(data + OFFICE_FORMAT, "DPB1", 4))
        return CY_UNSUPPORTED;
    get_label(office->date, data + OFFICE_OPENED, 8);
    get_label(office->machine, data + OFFICE_REGISTER, CY_FOLDER_LOCATION);
    get_label(office->reference, data + OFFICE_TRANSFER, CY_FOLDER_CODE);
    office->items = get_uint(data + OFFICE_FILES);
    office->bytes = get_uint(data + OFFICE_BYTES);
    office->records = get_uint(data + OFFICE_ROWS);
    if (!office->machine[0] || !office->reference[0])
        return CY_BAD_ENTRY;
    return CY_OK;
}

static cy_status write_item(unsigned char *out, const struct cy_folder_item *file)
{
    if (!file->ref[0] || file->status < 0 || file->status > 255)
        return CY_BAD_ENTRY;
    if (file->station != CY_LEGACY_COUNTER && file->station != CY_REGIONAL_HUB)
        return CY_UNSUPPORTED;
    if (file->step < CY_DOCUMENT_SALE || file->step > CY_DOCUMENT_VOID)
        return CY_UNSUPPORTED;
    memset(out, 0, CY_FOLDER_ITEM);
    memcpy(out + FILE_FORMAT, "DPS1", 4);
    out[FILE_CLASS] = (unsigned char)file->station;
    out[FILE_RESPONSE] = (unsigned char)file->status;
    out[FILE_PURPOSE] = (unsigned char)file->step;
    set_uint(out + FILE_SEQUENCE, file->sequence);
    set_uint(out + FILE_EDITION, file->revision);
    set_uint(out + FILE_ADDRESS, file->offset);
    set_uint(out + FILE_LENGTH, file->bytes);
    set_uint(out + FILE_DETAILS, file->records);
    set_label(out + FILE_LABEL, file->ref, CY_FOLDER_CODE);
    set_label(out + FILE_REPLACES, file->original, CY_FOLDER_CODE);
    return CY_OK;
}

static cy_status read_item(const unsigned char *data, struct cy_folder_item *file)
{
    if (memcmp(data + FILE_FORMAT, "DPS1", 4))
        return CY_UNSUPPORTED;
    file->station = data[FILE_CLASS];
    file->status = data[FILE_RESPONSE];
    file->step = data[FILE_PURPOSE];
    file->sequence = get_uint(data + FILE_SEQUENCE);
    file->revision = get_uint(data + FILE_EDITION);
    file->offset = get_uint(data + FILE_ADDRESS);
    file->bytes = get_uint(data + FILE_LENGTH);
    file->records = get_uint(data + FILE_DETAILS);
    get_label(file->ref, data + FILE_LABEL, CY_FOLDER_CODE);
    get_label(file->original, data + FILE_REPLACES, CY_FOLDER_CODE);
    if (!file->ref[0])
        return CY_BAD_ENTRY;
    if (file->station != CY_LEGACY_COUNTER && file->station != CY_REGIONAL_HUB)
        return CY_UNSUPPORTED;
    if (file->step < CY_DOCUMENT_SALE || file->step > CY_DOCUMENT_VOID)
        return CY_UNSUPPORTED;
    file->response = disposition(file);
    return CY_OK;
}

cy_status cy_folder_save(
    struct cy_folder *folder, struct cy_folder_item *items, size_t count,
    unsigned char *headers, size_t capacity
)
{
    uint64_t rows = 0;
    if (count > (UINT32_MAX - CY_FOLDER_HEADER) / CY_FOLDER_ITEM)
        return CY_CAPACITY;
    uint64_t cursor = CY_FOLDER_HEADER + count * CY_FOLDER_ITEM;
    if (capacity < cursor)
        return CY_CAPACITY;
    for (size_t i = 0; i < count; ++i) {
        struct cy_folder_item *file = items + i;
        file->sequence = (uint32_t)(i + 1);
        file->offset = (uint32_t)cursor;
        file->response = disposition(file);
        cursor += file->bytes;
        rows += file->records;
        if (cursor > UINT32_MAX || rows > UINT32_MAX)
            return CY_CAPACITY;
        cy_status result = write_item(headers + CY_FOLDER_HEADER + i * CY_FOLDER_ITEM, file);
        if (result != CY_OK)
            return result;
    }
    folder->items = (uint32_t)count;
    folder->bytes = (uint32_t)cursor;
    folder->records = (uint32_t)rows;
    return write_cover(headers, folder);
}

cy_status cy_folder_open(
    const unsigned char *data, size_t length, struct cy_folder *folder,
    struct cy_folder_item *items, size_t capacity
)
{
    if (length < CY_FOLDER_HEADER)
        return CY_INCOMPLETE;
    cy_status result = read_cover(data, folder);
    if (result != CY_OK)
        return result;
    if (folder->bytes != length || folder->items > (length - CY_FOLDER_HEADER) / CY_FOLDER_ITEM)
        return CY_INCOMPLETE;
    if (!items)
        return CY_OK;
    if (capacity < folder->items)
        return CY_CAPACITY;
    size_t cursor = CY_FOLDER_HEADER + (size_t)folder->items * CY_FOLDER_ITEM;
    uint64_t count = 0;
    for (size_t i = 0; i < folder->items; ++i) {
        struct cy_folder_item *file = items + i;
        result = read_item(data + CY_FOLDER_HEADER + i * CY_FOLDER_ITEM, file);
        if (result != CY_OK)
            return result;
        if (file->offset != cursor || file->sequence != i + 1)
            return CY_INCONSISTENT;
        if (file->bytes > length - cursor)
            return CY_INCOMPLETE;
        cursor += file->bytes;
        count += file->records;
    }
    if (count != folder->records || cursor != length)
        return CY_INCONSISTENT;
    return CY_OK;
}
