import {
  ArrowLeftRight, BadgePercent, Barcode, BookOpenCheck, Boxes, Building2, CalendarDays,
  ChartColumnBig, ChartNoAxesCombined, CheckCheck, ClipboardList, ClipboardPenLine, Coins,
  Contact, Container, CreditCard, Factory, FileClock, FileSpreadsheet, Globe2, HandCoins,
  Handshake, History, LayoutDashboard, ListChecks, ListOrdered, ListRestart, MapPinned,
  PackageCheck, PackageSearch, PackageOpen, PanelTop, Printer, ReceiptText, RefreshCcw,
  Repeat2, ScanBarcode, ScanLine, Settings2, ShoppingBag, ShoppingCart, SlidersHorizontal,
  SquareStack, Store, Tags, Truck, Users, WalletCards, Warehouse,
  type LucideIcon,
} from 'lucide-vue-next'
import type { Role } from '@/core/station'

export interface Screen {
  path: string
  name: string
  icon: LucideIcon
  words: string
  section: string
  role: Role
  view: string
}

type Destination = [slug: string, name: string, icon: LucideIcon, view: string, words: string]
export interface MenuGroup { title: string; links: Screen[] }

function group(role: Role, title: string, routes: Destination[]): MenuGroup {
  return {
    title,
    links: routes.map(([slug,name,icon,view,words]) => ({
      name, icon, view, words, role,
      section: title,
      path: '/' + role + (slug ? '/' + slug : '')
    })),
  }
}

export const menu: Record<Role, MenuGroup[]> = {
  pos: [
    group('pos','柜台',[
      ['', '收银台', ScanBarcode, 'pos/Counter', '扫码 销售 收款 称重 挂单'],
      ['orders', '交易与退货', ReceiptText, 'orders/Orders', '小票 销售 退款 补打 售后'],
      ['assistance', '异店退货', Repeat2, 'aftercare/Returns', '售后 退款 异店 回执 受理 退货'],
      ['gate', '门岗收带', FileClock, 'roster/Gates', '工牌 考勤 打卡 交接'],
      ['shift', '交接班', HandCoins, 'pos/Shifts', '开班 班次 支取 备用金 收银员'],
      ['members', '会员服务', Contact, 'club/Members', '入会 积分 会员卡 储值'],
      ['pickup', '自提与配送', ShoppingBag, 'online/OnlineOrders', '自提 网单 电商 包裹'],
    ]),
    group('pos','门店',[
      ['products', '商品查询', Barcode, 'catalog/Products', '价签 查询 标签 价格 货号'],
      ['aisles', '卖场巡架', MapPinned, 'aisles/Layout', '位置 陈列 巡架 盘点 缺货 补面'],
      ['rail', '货架巡签', Tags, 'rail/Console', '货架 夹条 巡架 价签 制卡'],
      ['equipment', '门店设备', Printer, 'station/Equipment', '打印机 扫码枪 电子秤'],
      ['visits', '凭单调阅', FileClock, 'film/Visits', '原单 调阅 异店 打印 申请 总目'],
      ['sync', '离线与同步', RefreshCcw, 'station/Sync', '网络 回传 冲突 离线'],
      ['settings', '柜台设置', SlidersHorizontal, 'station/Settings', '设置 打印 票尾'],
    ]),
  ],
  warehouse: [
    group('warehouse','仓内作业',[
      ['', '作业台', Warehouse, 'stock/Overview', '仓库 库存 概览'],
      ['inventory', '库存与补货', Boxes, 'stock/Inventory', '库存 账面 补货 阈值 报损'],
      ['movements', '出入库流水', ArrowLeftRight, 'stock/Movements', '库存变动 进销存'],
      ['bins', '货位管理', MapPinned, 'stock/Bins', '货位 配置 移库 容量'],
      ['lots', '批次与质检', PackageSearch, 'stock/Lots', '批次 追溯 验收 召回 效期 销毁'],
      ['inspection', '退货验收', PackageOpen, 'aftercare/Inspection', '退货 售后 验退 接收 包裹'],
      ['cycles', '库存盘点', ClipboardPenLine, 'stock/Cycles', '盘点 初盘 复盘 过账'],
      ['transfers', '跨仓调拨', Truck, 'stock/Transfers', '在途 发运 调拨 签收'],
      ['picks', '预留与拣货', ListChecks, 'stock/Reservations', '拣选 占用 领用 分配'],
    ]),
    group('warehouse','进货',[
      ['planning', '补货计划', CalendarDays, 'purchase/Planning', '需求 采购 补货 审议 下发'],
      ['purchases', '采购订单', ClipboardList, 'purchase/Purchases', '订货 采购 到货 退供'],
      ['dock', '到货月台', Truck, 'dock/Diary', '排车 到货月台 卸车 进场 验收'],
      ['capacity', '箱规与库容', Boxes, 'dock/Space', '托盘 库容 货位 实测'],
      ['inbound', '月台交费', FileClock, 'dock/Accounts', '承运联 月台结算 签收 报支'],
      ['receipts', '收货记录', PackageCheck, 'purchase/Receipts', '入库单 验收 退货'],
      ['suppliers', '供应商', Factory, 'purchase/Suppliers', '供应商 协议价 资质'],
    ]),
    group('warehouse','履约',[
      ['web', '线上订单', ShoppingCart, 'online/OnlineOrders', '线上 发货 订单 出库'],
      ['delivery', '同城配送', MapPinned, 'online/Dispatch', '调度 车班 配送 签收'],
      ['waves', '波次拣货', SquareStack, 'online/Waves', '波次 拣货 分区 分货 封签'],
      ['tasks', '作业任务', ListOrdered, 'station/Tasks', '异步 调度 任务'],
    ]),
  ],
  hq: [
    group('hq','营运',[
      ['', '经营总览', LayoutDashboard, 'hq/Dashboard', '指标 趋势 门店 销售榜'],
      ['orders', '销售与售后', ReceiptText, 'orders/Orders', '零售 小票 退款 售后 调账'],
      ['web', '线上订单', ShoppingBag, 'online/OnlineOrders', '线上 下单 物流 配送 自提'],
      ['calendar', '排班与工时', CalendarDays, 'roster/Staffing', '值班 人事 班表 工资 费用 成本 考勤'],
      ['gate', '门岗收带', FileClock, 'roster/Gates', '机号 工牌 考勤 打卡 门岗 交接 抄收'],
      ['shifts', '收银交班', History, 'pos/Shifts', '收银员 班次 备用金'],
      ['products', '商品档案', Barcode, 'catalog/Products', '标签 条形码 新品 商品 资料'],
      ['aisles', '陈列与巡架', MapPinned, 'aisles/Layout', '动线 陈列 排面 货位 巡架 专柜 货架'],
      ['baskets', '关联购买', ShoppingBag, 'aisles/Baskets', '购物篮 联购 原票 毛利桥 调架'],
      ['assortment', '品类月评', ListChecks, 'aisles/Assortment', '上架 新品 品类 评审 退市 清货 组合 进退场'],
      ['rail', '价签控制', PanelTop, 'rail/Console', '制卡 编版 控制盒 海鸥 巡签'],
      ['prices', '调价与价签', Tags, 'catalog/Pricing', '价格 标签 集中调价'],
      ['members', '会员中心', Users, 'club/Members', '会员 合并 储值 变更 积分'],
      ['campaigns', '促销与券', BadgePercent, 'club/Promotions', '折扣 优惠券 活动 发券'],
    ]),
    group('hq','供应链',[
      ['inventory', '库存查询', PackageOpen, 'stock/Inventory', '余额 仓储 测算 补货'],
      ['planning', '补货计划', CalendarDays, 'purchase/Planning', '需求 采购 补货 审议 下发'],
      ['dock', '到货预约', Truck, 'dock/Diary', '月台 排车 收货 卸车'],
      ['inbound', '承运费用', FileSpreadsheet, 'dock/Accounts', '月台 报支 承运联 收货周转'],
      ['sourcing', '采购中心', Handshake, 'purchase/Purchases', '采购 明细 变更 履约'],
      ['suppliers', '供应商', Building2, 'purchase/Suppliers', '资质 协议价 商情 供应商'],
      ['delivery', '同城配送', MapPinned, 'online/Dispatch', '调度 车班 配送 签收'],
      ['claims', '退供与结算', Repeat2, 'purchase/Claims', '供货商 退货 赔付 入账'],
    ]),
    group('hq','财务',[
      ['ledger', '总账分录', Coins, 'finance/Ledger', '账务 分录 科目 财务 明细'],
      ['vouchers', '记账凭证', BookOpenCheck, 'finance/Vouchers', '凭证 记账 冲销 草稿'],
      ['invoices', '销售发票', FileSpreadsheet, 'finance/Invoices', '发票 票据 红冲 抬头'],
      ['expenses', '费用报支', WalletCards, 'finance/Expenses', '报销 费用 报支'],
      ['bank', '渠道对账', Handshake, 'finance/Bank', '收单 银行卡 对账 差异 到账'],
      ['closing', '日结与月结', CalendarDays, 'finance/Closing', '试算 核对 关账 重开'],
      ['advances', '退货垫付清算', HandCoins, 'advances/Advances', '异店 退货 账龄 垫款 清算 应收 应付'],
      ['settlement', '集团结算', Globe2, 'finance/Settlement', '多币种 汇率 折算 往来'],
    ]),
    group('hq','联营厅',[
      ['floor', '铺位与开柜', Store, 'mall/Floor', '招商 铺位 联营 租区 点交 合同 认领'],
      ['merchants', '商户往来', Contact, 'mall/Tenants', '商户 结款 账户 指示 账龄 往来'],
      ['daily', '柜组日报', ReceiptText, 'mall/Daily', '专柜 日报 扣点 签账 交接 营业归属'],
      ['arrivals', '独立机交接', PanelTop, 'mall/Arrivals', '机台 收单 联营 交接 柜号 签回'],
      ['counter-pay', '商户结款', WalletCards, 'mall/Payments', '货款 应付 留存 出纳 商户 资金 回单'],
    ]),
    group('hq','区域营业',[
      ['handoff', '营业交接', BookOpenCheck, 'district/Handoff', '开账 账簿 营业递送 回执 封袋 交接'],
      ['balance', '会核底稿', FileSpreadsheet, 'district/Balance', '营业会核 尾差 底稿 复核 差异'],
      ['agency', '联合柜面', Handshake, 'district/Agency', '营业委托 主办 通知 查单 存根 经办'],
      ['returns', '退货审批', ReceiptText, 'aftercare/Returns', '委托 异店 审批 退货'],
      ['disputes', '差异转办', ClipboardPenLine, 'district/Disputes', '承办 复查 取证 差异单'],
    ]),
    group('hq','资料交接',[
      ['register', '联合登记', ClipboardList, 'register/Booklets', '登记 交接簿 旧资料 导入 资料复核 核发'],
      ['master', '主档与对照号', Contact, 'register/Dossiers', '条码 并号 对照号 修订 主档'],
      ['editions', '柜组领册', BookOpenCheck, 'register/Editions', '分发 领用 装订 续页 资料 回执'],
      ['pilots', '分柜启用', ArrowLeftRight, 'register/Pilots', '柜组 试用 并行 试点 取号'],
      ['surveys', '开门点收', ListChecks, 'register/Surveys', '点收 补交 待办 价差 异动'],
    ]),
    group('hq','营业档案',[
      ['films', '编卷与复阅', BookOpenCheck, 'film/Volumes', '缩印 留存 营业卷 索引 复印 底片'],
      ['boxroom', '资料柜', Container, 'film/Boxroom', '保管 封存 借卷 移交 格位 盘点'],
      ['film-index', '档案总目', ListOrdered, 'film/Central', '签收 总目 查卷 营业 调阅'],
      ['visits', '调阅登记', FileClock, 'film/Visits', '借阅 申请 出纸 复印 核发 取证'],
    ]),
    group('hq','分析与运维',[
      ['targets', '营业目标', ChartColumnBig, 'targets/Plans', '下达 目标 日历 销售 营业 预算 修订'],
      ['morning', '经营晨会', Users, 'targets/Morning', '追踪 跟踪 晨会 同店 实绩 达成 进度 源单'],
      ['books', '工作簿编审', FileSpreadsheet, 'sheets/Library', '月报 打印 表式 定稿 批注 Excel'],
      ['reports-out', '报送与传阅', FileClock, 'sheets/Mailbox', '传阅 文件柜 报送 订阅'],
      ['sales', '销售报表', ChartNoAxesCombined, 'reports/Sales', '销售 经营 报表 导出'],
      ['stock', '库存报表', ChartColumnBig, 'reports/Stock', '库存价值 货类 报表'],
      ['tasks', '后台任务', ListRestart, 'station/Tasks', '定时任务 管理 重试 取消'],
      ['sync', '门店同步', RefreshCcw, 'station/Sync', '离线 联网 回传 冲突'],
      ['settings', '经营设置', Settings2, 'station/Settings', '门店 设置 终端 收据'],
    ]),
  ],
}

export const workstations = Object.values(menu).flatMap(groups => groups.flatMap(g => g.links))

export const historic = [
  { path: '/legacy/index.html', name: '柜台销售', icon: Store, detail:'老机型销售及小票' },
  { path: '/legacy/warehouse.html', name:'仓储清册', icon: Container, detail:'单据录入与清册打印' },
  { path: '/legacy/central.html', name:'营业内勤', icon: PanelTop, detail:'会籍与门店账册' },
  { path: '/legacy/dispatch.html', name:'发运台', icon: FileClock, detail:'合并拣货与装箱' },
  { path: '/legacy/clearing.html', name:'往来结算', icon: FileSpreadsheet, detail:'集团往来对账联' },
]
