#ifndef DP_HEADER_DP_HEADINGS
#define DP_HEADER_DP_HEADINGS
#include "DPCatalog.h"

static const struct dp_heading dp_headings[] = {
    {"serial", "柜组序号", "序号"},
    {"code", "柜号或名称", "联营柜"},
    {"sales", "销售额", "销售"},
    {"refunds", "退货额", "退款"},
    {"cost", "净销售成本", "成本"},
    {"tickets", "销售票数", "票数"},
    {"commission_bp", "扣点基点", "扣点"},
    {"hold_bp", "留存基点", "留存率"},
    {"commission", "销售扣点", "费用"},
    {"retention", "质量保证金", "留款"},
    {"payable", "本次划付", "划付"},
    {"net", "净销售额", "净额"},
    {"margin", "销售毛利", "毛利"},
};
#endif
