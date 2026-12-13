#ifndef DP_HEADER_DP_COLUMNS
#define DP_HEADER_DP_COLUMNS
#include "DPCatalog.h"

static const struct dp_column dp_columns[] = {
    {"serial", 2, 6, 'U'},
    {"code", 8, 32, 'T'},
    {"sales", 40, 15, 'M'},
    {"refunds", 55, 15, 'M'},
    {"cost", 70, 15, 'M'},
    {"tickets", 85, 10, 'I'},
    {"commission_bp", 95, 5, 'P'},
    {"hold_bp", 100, 5, 'P'},
    {"commission", 105, 15, 'M'},
    {"retention", 120, 15, 'M'},
    {"payable", 135, 15, 'M'},
    {"net", 150, 15, 'M'},
    {"margin", 165, 15, 'M'},
};
#endif
