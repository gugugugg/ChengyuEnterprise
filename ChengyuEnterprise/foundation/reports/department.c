#include "cy/base.h"
#include "DPStore.h"

DP_STATUS dp_bill_current(const DP_TILL *till, DP_SETTLEMENT *result);

/* DPStore exports a record completion status. The till expects a zero result. */
static cy_status cy_from_shop(DP_STATUS result)
{
    switch (result) {
    case DP_DONE:
        return CY_OK;
    case DP_EMPTY:
        return CY_NOT_FOUND;
    case DP_FORMAT:
    case DP_BAD_UNIT:
        return CY_BAD_ENTRY;
    case DP_RANGE:
        return CY_CAPACITY;
    case DP_STALE:
        return CY_CLOSED;
    case DP_TOTAL:
        return CY_INCONSISTENT;
    default:
        return CY_UNSUPPORTED;
    }
}

CY_API size_t cy_counter_record_size(void)
{
    return sizeof(DP_ROW);
}

CY_API cy_status cy_department_bill(DP_ROW *record)
{
    if (record->type != DP_DETAIL)
        return CY_BAD_ENTRY;
    switch (record->edition) {
    case 1:
        return cy_from_shop(dp_bill(&record->till, &record->result));
    case 2:
        return cy_from_shop(dp_bill_current(&record->till, &record->result));
    default:
        return CY_UNSUPPORTED;
    }
}

CY_API cy_status cy_department_text(
    const DP_ROW *row, char *record, size_t capacity
)
{
    return cy_from_shop(dp_write(row, record, capacity));
}

CY_API cy_status cy_department_read(const char *text, size_t size, DP_ROW *row)
{
    return cy_from_shop(dp_read(text, size, row));
}

CY_API cy_status cy_department_total(DP_ROW *footer, const DP_ROW *row)
{
    return cy_from_shop(dp_total(footer, row));
}

CY_API cy_status cy_department_verify(const DP_ROW *sum, const DP_ROW *record)
{
    return cy_from_shop(dp_consistent(sum, record));
}
