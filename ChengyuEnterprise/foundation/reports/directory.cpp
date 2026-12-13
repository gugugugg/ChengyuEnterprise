#include "cy/base.h"

#include "DPBands.h"
#include "DPColumns.h"
#include "DPHeadings.h"
#include "DPRegions.h"

namespace {
template<class Item, size_t Count>
const Item *lookup(const Item (&records)[Count], size_t row)
{
    return row < Count ? &records[row] : 0;
}
}

extern "C" {
CY_API const dp_column *cy_counter_column(size_t index)
{
    return lookup(dp_columns, index);
}

CY_API const dp_heading *cy_counter_heading(size_t index)
{
    return lookup(dp_headings, index);
}

CY_API const dp_contract *cy_counter_contract(size_t index)
{
    return lookup(dp_contracts, index);
}

CY_API const dp_region *cy_counter_region(size_t index)
{
    return lookup(dp_regions, index);
}
}
