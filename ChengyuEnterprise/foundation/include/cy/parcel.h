#ifndef CY_PARCEL_H
#define CY_PARCEL_H

#include "cy/base.h"

enum cy_folder_unit {
    CY_FOLDER_HEADER = 64,
    CY_FOLDER_ITEM = 80,
    CY_FOLDER_CODE = 24,
    CY_FOLDER_LOCATION = 16
};

enum cy_register_type {
    CY_LEGACY_COUNTER = 1,
    CY_REGIONAL_HUB = 2
};

enum cy_document_step {
    CY_DOCUMENT_SALE = 1,
    CY_DOCUMENT_REPLACE = 2,
    CY_DOCUMENT_VOID = 3
};

enum cy_cover_status {
    CY_COVER_READY = 0,
    CY_COVER_WAIT = 1,
    CY_COVER_BAD = 2,
    CY_COVER_ARCHIVED = 3
};

struct cy_folder {
    char machine[CY_FOLDER_LOCATION + 1];
    char reference[CY_FOLDER_CODE + 1];
    char date[9];
    uint32_t items;
    uint32_t bytes;
    uint32_t records;
};

struct cy_folder_item {
    char ref[CY_FOLDER_CODE + 1];
    char original[CY_FOLDER_CODE + 1];
    uint32_t sequence;
    uint32_t revision;
    uint32_t offset;
    uint32_t bytes;
    uint32_t records;
    int32_t station;
    int32_t status;
    int32_t step;
    int32_t response;
};

struct cy_movement {
    cy_amount sales;
    cy_amount refunds;
    cy_amount cost;
    int64_t tickets;
    cy_amount fee;
    cy_amount retention;
};

struct cy_distribution {
    int64_t id;
    uint32_t share;
    uint32_t refund_share;
    uint32_t cost_share;
    uint32_t customer_share;
    int64_t guaranteed;
    int64_t cap;
    int32_t priority;
};

struct cy_apportioned {
    int64_t id;
    struct cy_movement parts;
    cy_amount balance;
    cy_amount margin;
    cy_amount profit;
    int32_t guaranteed;
    int32_t capped;
};

CY_BEGIN

CY_API cy_status cy_folder_save(
    struct cy_folder *folder, struct cy_folder_item *items, size_t count,
    unsigned char *headers, size_t capacity
);
CY_API cy_status cy_folder_open(
    const unsigned char *data, size_t length, struct cy_folder *folder,
    struct cy_folder_item *items, size_t capacity
);
CY_API cy_status cy_movements_split(
    const struct cy_movement *source,
    const struct cy_distribution *terms, size_t count,
    struct cy_apportioned *parts, struct cy_movement *unplaced
);

CY_END
#endif
