#ifndef CY_HANDHELD_H
#define CY_HANDHELD_H

#include "cy/base.h"
#include "station.h"

enum cy_hdt_policy {
    CY_HDT_STRICT = 0,
    CY_HDT_SKIP_RECORD = 1,
    CY_HDT_SYNC = 2
};

typedef int32_t (*cy_hdt_receive)(
    void *owner, size_t offset, const hdt_record *row, int32_t status
);

typedef struct cy_hdt_progress {
    size_t accepted;
    size_t rejected;
    size_t dropped;
    size_t consumed;
    size_t trailing;
    size_t last_record;
    int32_t reason;
} cy_hdt_progress;

CY_BEGIN
CY_API const char *cy_hdt_message(int32_t code);
CY_API const char *cy_hdt_type(int32_t code);
CY_API size_t cy_hdt_row_size(void);
CY_API int32_t cy_hdt_pack(
    const hdt_record *source, unsigned char *output, size_t bytes
);
CY_API cy_status cy_hdt_read(
    const unsigned char *input, size_t size, int mode,
    cy_hdt_receive receive, void *owner, cy_hdt_progress *progress
);
CY_END

#endif
