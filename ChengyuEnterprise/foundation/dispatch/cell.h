#ifndef CY_CELL_H
#define CY_CELL_H

#include "cy/port.h"

CY_BEGIN
int32_t cy_cell_finished(int32_t stage);
int32_t cy_cell_shift(
    struct cy_dock_record *row, const struct cy_dock_action *request
);
CY_END
#endif
