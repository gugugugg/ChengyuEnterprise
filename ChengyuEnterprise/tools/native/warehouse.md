# 采购、仓配与收货台

## 一张从订货到出库的工作表

在工程根目录分别运行下面三份业务单。工作表保留了供应商、货号和明细号，便于跨岗位复核。

```powershell
python -m tools.native purchase-round tools/native/examples/weekly-order.json
python -m tools.native dock-costs tools/native/examples/dock.json
python -m tools.native wave tools/native/examples/pick-wave.json
```

早餐部的挂面先按星期估算下一周期消耗，再比较整箱报价。日化类商品的检验资料补齐后放行。运费计入库存成本，搬运费用记在当期。第三张工作表上，CN02 要求整单发货，日化库存不足时不中途占用挂面的库存。

## 需求与询价

| 作业 | 适用岗位 | 填写方法 |
|---|---|---|
| stock-sheet | 补货员 | as_of 为计划首日，history 从最早一天排至昨日，policy 指定提前期和订货间隔 |
| compare-bids | 采购员 | demand 指定需求与到货限制，bids 逐项填报供应商条款 |
| purchase-round | 采购主管 | requirements 每项含 history、stock、quotes，按优先级和供货缺口使用预算 |
| ration | 仓库计划员 | stock 是可分配库存，reserve 留仓数量，requests 录入各门店整箱需求 |
| campaign | 配送主管 | 合并门店日历、仓库库存和各门店库存状态，输出分店配货计划 |

提前期与下一次复核间隔共同组成计划长度。在途到货 arrival_days 以计划首日为 0 计，对未列入表格的到货日暂不抵减需求。正常开门没有售出也保留样本；闭店用 open_minutes 为零的日记录代替。weekday 取同星期平均值，daily 为日均值，level_trend 跟踪趋势，intermittent 用于间歇出货。实际采购必须是 pack_size 整倍数，不足 order_min 的建议退回采购员重新协调；保鲜期允许采购的最高数量填 life_limit。

交货数量可以包括促销赠送的整箱。供应商阶梯价只累计付费箱数，free_at 按折后货款计算，包装押金与运输费用不计入免运费门槛。多份报价可按 low_cost、first_available 或 working_capital 选择。资金占用调整使用年度内部资金费率与账期。

## 到货、成本与月台

| 作业 | 主要输入 |
|---|---|
| schedule-bays | bays 为月台可用时间，visits 为车辆预约，occupied 登记已被占用的时段，按当日分钟数填写 |
| receive-goods | 列示 items、orders、deliveries 和人工复验 reviews |
| invoice-review | 以采购单 orders、已实收行 receipts、到票清单 invoices 三方匹配 |
| dock-costs | receiving 装入到货台账，logistics 按采购行号附加运单资料，expenses 为分摊表 |
| allocate | 按 weight、chargeable、purchase、cube、units、cases 或 equal 分摊费用 |
| compare-routes | 将各承运商的首重、续重、冷链、保运和多站服务费率并排试算 |
| pallet | 指定方向限制、箱体、平台和整板限重，输出装板建议 |
| put-away | 计算按温区、固定货位、余容、承重和路线排序的上架任务 |

每家供应商分别编号送货凭证。收货数量可按 cases 箱数、quantity 千分件、gross_grams 毛重三种方式录入。鲜度以自然可售日计算，收货当日与标注有效期最后一日均可销售。多次到货累计金额须与整行实纳金额一致，尾差计入本行最后一批。

收货台的温度精度为 0.1 度。库位与装板用毫米、克；承运报价以立方厘米和克计，标准体积重除数为 6000。纸箱带朝上标记时只允许水平转向。要求整批同位时勾选 one_bin。

## 出库与盘点

`release` 按单个货号的 lots 与要货单 order 安排出库。fefo 先挑有效期最近的库存，旧表无期限库存排在所有有期限库存之后。fifo 按到货先后，nearest 按货位路线。keep_days 是送达时仍须保留的天数。预留字段 held 包括本单预占 own_hold。禁止份拆时 split 为 false，禁止部分发货时 partial 为 false，后者无法凑齐整单数量时不得产生扣货单。

`wave` 一次安排多张门店要货单。entire 要求同张要货单各行一起发货。出货路线表 stops 由货区、库位、货号和批次合并，保留每个门店所需数量。delivery-board 中的 intervals 是相邻站点间的分钟数，第一段从仓库到首站。车辆装货时间和回库时间都计入工作周期。

`cycle-count` 从开始时账面余额 opening 推算盘点时理论数。occurred 是实物离架或回仓时间，posted 是系统记账时间，实物先后以 occurred 为准。非实物调整用 physical 为 false 登记。超出 tolerance 的差异交由复核，复核前不作自动盘盈盘亏分录。
