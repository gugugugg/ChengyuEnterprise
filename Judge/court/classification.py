"""同一个子系统在不同年代有不同的简称。归并仅用于筛选和统计。"""

MODULES = {
    "商品中心": ("products", "catalog", "product", "商品管理"),
    "POS收银": ("pos", "sales", "register", "收银", "收银台"),
    "价格计算": ("pricing", "price", "定价", "价格中心"),
    "采购管理": ("sourcing", "purchase", "purchases", "purchasing", "procurement", "采购"),
    "仓储管理": ("warehouse", "stock", "inventory", "quality", "仓储", "仓库", "库存质检"),
    "订单中心": ("orders", "order", "订单"),
    "售后中心": ("refund", "refunds", "returns", "aftersales", "售后"),
    "财务总账": ("ledger", "finance", "accounting", "总账", "财务", "财务管理"),
    "会员中心": ("members", "member", "membership", "loyalty", "club", "会员"),
    "促销引擎": ("promotions", "promotion", "offers", "marketing", "促销"),
    "设备管理": ("device", "devices", "设备", "门店设备"),
    "门店联网": ("sync", "offline", "replication", "离线同步", "门店同步"),
    "电商履约": ("ecommerce", "web-orders", "weborders", "fulfillment", "online", "电商"),
    "任务调度": ("jobs", "tasks", "scheduler", "dispatch", "任务中心"),
    "城市配送": ("delivery", "配送管理"),
    "集团结算": ("fx", "settlement", "settlements", "跨国结算"),
    "报表中心": ("report", "reports", "reporting", "报表", "营业分析"),
    "联营商户": ("merchant",),
    "经营预算": ("planning", "budget"),
    "商品经营": ("merchandise",),
    "客流与排班": ("traffic",),
    "旧版联营交接": ("legacy",),
    "旧版组件构建": ("native_build",),
}
_CANONICAL = {alias.casefold(): name for name, family in MODULES.items() for alias in (name, *family)}


def module(name):
    return _CANONICAL.get(name.casefold(), name)
