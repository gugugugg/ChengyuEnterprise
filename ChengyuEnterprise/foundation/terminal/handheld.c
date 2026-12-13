#include "cy/handheld.h"

#include <string.h>

const char *cy_hdt_message(int32_t code)
{
    return hdt_message(code);
}

const char *cy_hdt_type(int32_t code)
{
    return hdt_name(code);
}

size_t cy_hdt_row_size(void)
{
    return HDT_SIZE;
}

int32_t cy_hdt_pack(const hdt_record *source, unsigned char *output, size_t bytes)
{
    return hdt_write_record(output, bytes, source);
}

/* 串口接收机在断开后仍会先移交上一页的残段，按行首重新同步。 */
static size_t first_record(const unsigned char *stream, size_t length)
{
    size_t index;
    for (index = 0; index < length; ++index) {
        if (stream[index] == 2) {
            if (length - index < HDT_SIZE)
                break;
            if (stream[index + HDT_SIZE - 1] == 3)
                break;
        }
    }
    return index;
}

cy_status cy_hdt_read(
    const unsigned char *input, size_t size, int mode,
    cy_hdt_receive receive, void *owner, cy_hdt_progress *progress
)
{
    size_t cursor = 0;
    cy_status result = CY_OK;
    memset(progress, 0, sizeof *progress);
    while (cursor < size) {
        if (mode == CY_HDT_SYNC) {
            const size_t offset = first_record(input + cursor, size - cursor);
            cursor += offset;
            progress->dropped += offset;
        }
        if (size - cursor < HDT_SIZE)
            break;

        hdt_record line = {0};
        const int status = hdt_read_record(input + cursor, size - cursor, &line);
        if (!status) {
            progress->last_record = cursor;
            ++progress->accepted;
        } else {
            progress->reason = status;
            ++progress->rejected;
        }
        if (receive(owner, cursor, status ? NULL : &line, status)) {
            result = CY_DEFERRED;
            break;
        }
        if (status && mode == CY_HDT_STRICT) {
            result = CY_INCONSISTENT;
            break;
        }
        cursor += HDT_SIZE;
    }
    progress->consumed = cursor;
    progress->trailing = size - cursor;
    return result;
}
