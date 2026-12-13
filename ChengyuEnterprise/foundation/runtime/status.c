#include "cy/base.h"

const char *cy_message(cy_status result)
{
    switch (result) {
    case CY_OK:           return "OK";
    case CY_BAD_ENTRY:    return "输入与业务规则不符";
    case CY_NOT_FOUND:    return "没有找到匹配的明细";
    case CY_UNSUPPORTED:  return "当前业务不支持此操作";
    case CY_INCOMPLETE:   return "凭证尚未结清";
    case CY_NO_STOCK:     return "可用数量不足";
    case CY_CLOSED:       return "业务期间已关闭";
    case CY_INCONSISTENT: return "明细与汇总不符";
    case CY_CAPACITY:     return "已超过单张凭证可容纳的记录数";
    case CY_DUPLICATED:   return "重复的明细编号";
    case CY_NOT_ELIGIBLE: return "不满足适用条件";
    case CY_DEFERRED:     return "已转入下一个处理批次";
    default:              return "柜台未能完成操作";
    }
}
