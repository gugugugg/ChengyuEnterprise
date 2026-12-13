#ifndef CY_PLACARD_H
#define CY_PLACARD_H
#include "base.h"

CY_BEGIN

enum sg_meter {
    SG_PIECE = 0,
    SG_KILO = 1,
    SG_JIN = 2,
    SG_HUNDRED = 3,
    SG_PACK = 4
};

enum sg_face {
    SG_PAPER = 1,
    SG_SHELF = 2,
    SG_DOUBLE = 3
};

enum sg_mark {
    SG_SPECIAL = 1,
    SG_MEMBER = 2,
    SG_PRIOR = 4,
    SG_CLEAR = 8,
    SG_OUTSIDE = 16,
    SG_PAUSED = 32,
    SG_RIGHT = 64,
    SG_CONFIRM = 128,
    SG_MEMORY = 256
};

enum {
    SG_RIBBON = 4,
    SG_DIGITS = 12,
    SG_TITLE = 48,
    SG_PACKET = 128,
    SG_BULLETIN = 36,
    SG_MAX_CELLS = 2
};

typedef struct sg_label {
    cy_amount price;
    cy_amount reference;
    cy_amount additional;
    int32_t package_milli;
    uint32_t item_number;
    uint32_t first_day;
    uint32_t last_day;
    uint32_t printing;
    uint16_t address;
    uint16_t marks;
    uint8_t face;
    uint8_t unit;
    uint8_t decimals;
    uint8_t tint;
    char stock[20];
    char title[SG_TITLE];
    char tail[SG_BULLETIN];
    char money[4];
} sg_label;

typedef struct sg_screen {
    cy_amount amount;
    cy_amount crossed;
    cy_amount alternate;
    uint32_t serial;
    uint32_t item_number;
    uint32_t printing;
    uint32_t day;
    uint16_t address;
    uint16_t marks;
    uint8_t visible;
    uint8_t unit;
    uint8_t ink;
    uint8_t columns;
    char figure[SG_DIGITS + 4];
    char other[SG_DIGITS + 4];
    char legend[SG_TITLE];
    char tail[SG_BULLETIN];
    char stock[20];
    char money[4];
} sg_screen;

/* 存根可钉在货架上，幕上地址是接线顺序，流水从一开始。 */
typedef struct sg_record {
    uint32_t input;
    uint32_t outlet;
    uint32_t position;
    uint32_t page;
    uint32_t print_id;
    uint32_t air;
    uint16_t address;
    uint16_t row;
    int32_t status;
    sg_screen image;
} sg_record;

typedef struct sg_metering {
    uint32_t pages;
    uint32_t changed;
    uint32_t waits;
    uint32_t greatest;
    uint32_t retired;
    uint32_t ribbon;
    uint32_t strip;
    uint32_t emitted;
} sg_metering;

/* 货架控制器把每张已编好的签面放进四档字盘。计量值在同一价格档传递。 */
typedef struct sg_tray {
    sg_screen cells[SG_RIBBON];
    uint8_t marked[SG_RIBBON];
    uint32_t releases[SG_RIBBON];
    uint32_t version;
    uint32_t business;
    uint32_t cursor;
    uint32_t count;
    uint32_t generation;
} sg_tray;

typedef struct sg_range {
    uint32_t day;
    uint32_t channel;
    uint32_t bundle;
    uint32_t workers;
    uint32_t trace;
    uint32_t palette;
    uint32_t copies;
} sg_range;

typedef int32_t (*sg_listener)(const sg_record *record, void *context);

void sg_reset(sg_tray *tray, const sg_range *profile);
void sg_abandon(sg_tray *tray, const sg_screen *image);
const sg_screen *sg_borrow(sg_tray *tray, const sg_label *label);
int32_t sg_lettering(const sg_label *label, uint32_t day, uint32_t palette, sg_screen *out);
void sg_write_number(char *output, int64_t amount, uint8_t decimals);
void sg_field(char *target, size_t capacity, const char *source, size_t length);
CY_API cy_status cy_sg_frame(const sg_label *labels, size_t count, const sg_range *profile,
                             sg_listener notify, void *context, sg_metering *stats);
CY_API cy_status cy_sg_record(const sg_label *source, uint8_t *record);
CY_API cy_status cy_sg_read(const uint8_t *record, sg_label *out);
CY_API cy_status cy_sg_proof(const sg_label *label, uint32_t day, sg_screen *result);
CY_API size_t cy_sg_positions(const sg_label *list, size_t count, uint32_t day, sg_record *result);
CY_END
#endif
