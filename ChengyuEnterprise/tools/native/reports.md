# 区域经营周报

青禾路和白露桥在 12 月第二周开设午茶档。按销售明细、原店退货、分店客流、排班和批次购进分别核对营业额、毛利、库存及月计划。

```powershell
python -m tools.native operations tools/native/examples/operations.json --pick summary
python -m tools.native operations --demo --pick walk.products --fields code=货号 opening=上期毛利 closing=本期毛利 volume=销量影响 price=售价影响 procurement=进价影响 -o data/作业/毛利.csv
python -m integrations.legacy.operator manager --demo -o data/交接/经营周会
```

## 周会看哪些数字

打开[周报输入](examples/operations.json)。本期是 11 日和 12 日，上期是 9 日和 10 日。收款机按各小票实收金额列出销售，退货凭证 R103 关联销售 A910。

| 位置 | 核对内容 |
| --- | --- |
| summary | 6 张销售小票，1 张退货单，销售 418.66 元，退货 19.73 元，净销售 398.93 元 |
| branches.items | 青禾路 176.93 元，白露桥 222 元 |
| walk.total | 毛利从 200.40 元变为 253.53 元，销量贡献 59.20 元，成交价格贡献负 6.07 元 |
| association.sample | 净销售数量 13 件。六张小票中有五张同时买了多种商品 |
| progress.targets | 净销目标 400 元，尚差 1.07 元。毛利目标 220 元，超出 33.53 元 |
| stock.items | 芝士蛋糕两店期末分别余 6 件和 3 件。青禾路乌龙茶另有 10 件到货，期末共 19 件 |
| forms | 分店、部门、毛利、预算、周转五张打印表 |

通过 `--pick` 选取对应位置，使用 `--format text` 查看打印内容。报告的计量单位由商品主档声明，数量以该单位的千分之一表示。两种不同单位合计时应另外按品类或计量单位查看明细。

## 从其他窗口收表

`sales-import` 的 sources 按窗口填入输出，outlets 和 articles 使用门店编码及商品编码进行对应。操作时先从各窗口导出 JSON，再把单据放到对应的 report 位置。`sales-import --sample` 提供多岗合并范例。

| kind | report | 另填 |
| --- | --- | --- |
| post-shift | 早班作业的完整数组 | 用 store 指定档案编号，保留小票上的 register |
| daybook | 营业日、班次和交易原表 | 每行成本和数量依业务发生时记录 |
| retail-close 或 currency-shift | 外币收单结果 | 在 quotes 中给出相应交易时间的原币汇率 |
| club-shift | 会员总台整份输出 | 含会员价、活动、积分冲抵和原单链接 |
| aftercare | 同一原销售的售后结果 | original 填被退货的小票号 |

收表后可把 documents 交给 `sales-journal`，也可在 `operations` 中直接填写 sources。一般选择一个业务来源，重复使用同一小票的消费端和核算端数据时先按小票归属核对。

- 营业日使用门店的本地开账时刻 cutover。无明确时间的日期视作营业日。显式 day 优先。
- 票号由各门店的收款机在每个营业日独立编排，票据类型也参与区分。客单统计按本次合计所覆盖的不同销售小票计数。同一小票跨多个品类时，每个品类各有一张，门店合计只算一张。
- 币种默认 CNY。原币金额列在 native，报表币种由 currency 指定。商品 unit_cost 采用所在门店币种，有跨区差价时在 costs 按门店填写。成本也可直接在小票行用 cost_total 指定。
- 交易日按当时报价折算。指定 rate_at 后按统一口径复算。调价人员可分别导出两张报表，以识别人民币销售额的汇率影响。
- 退款金额在单据中为正值，action 用 refund。净销售等于销售减退货，毛利等于净销售减净成本。柜台交回的商品成本也从成本中转出。没有成本资料的行会进入 review。
- `sales-match` 逐门店、营业日和原币与柜台日结单勾对。单据可报总净收，也能报销售、退货、税额、票数。tolerance 仅放宽金额差异。

## 商品部

`rollup` 输入 groups。每行包括 code、sales、refunds、quantity、tickets、cost。返回保留编码出现顺序，补 net 和 margin。适合已经完成客单归属的柜组日报。

`rank` 按净额、毛利、客单等指标排列。按贡献分层时使用组首开始前的累计比例，默认 70% 和 90% 两条分界。相同指标同名次同级别，top 为名次上限。并列后的下一名按已排列的实际家数计算。

`indicator` 和 `comparison` 支持本期、上期和计划对照。增长幅度以变动额除以上期绝对值给出，正值代表改善，负值代表下降，基数为零时留空。毛利从亏损收窄至微利时也按此口径。

| 作业 | 常用输入和用途 |
| --- | --- |
| sales-table | dimensions 如 region、store、department。开启 levels 提供逐层合计，detail 提供底层凭证 |
| sales-matrix | side、heading 各为一组维度。indicators 选择各格列示的金额、毛利、票数等指标 |
| sales-flags | 按差异或变化幅度挑选值得经理复核的门店、品类和商品 |
| rolling-sales | 按营业日生成日均值、峰值和最近一段变化。正常营业无成交也计入日均 |
| same-store | 两期共同营业范围按日期的相对顺序一一对应，期间开闭的门店单列 |
| basket-links | 基准货号的有效销售小票去除同一期间已退商品，再统计同时购买的对方货号 |
| adjacency | 用 displays 给出当前货架和可移动性，用 paths 描述步行距离，优先复核关联贡献较大的组合 |
| margin-walk | 按货号分别列示销量、价格、采购、新品、停销、结算和舍入影响 |

筛选用 selection。values 的每个维度接收一个候选列表，例如 `{"values":{"store":["CN01","CN02"]},"since":"2026-12-11","through":"2026-12-12"}`。except_values 用于排除。门店本地小时区间从 from_hour 开始，到 to_hour 之前结束，可跨午夜。

关联销售以一张有效小票中出现过的品种为集合。支持度是同时购买两品的人次占有购买人次的比例。置信度是其中同购人次占购买主商品人次的比例。提升度为置信度除以关联商品的总体购买比例。三者以基点返回。可按 sku、category 或 department 出表，分多行加购和多件包装的同商品小票只计一次。

## 下达计划和核对进度

`trading-calendar` 输入 stores、since、through 和 changes。每店营业日历默认为全周。weekdays 按星期一至星期日的 1 到 7 编号。门店可自行设定时段和日期权重。开业和停业日期确定外层范围，close 和 open 用于变更具体营业安排，promote 设定营业中的预计增幅。门店休息和停业期间不参与可分配日的占比。

`allocate-plan` 在 targets 中逐项填写计划号、指标、金额和适用范围。可通过 method 选 calendar、flat、area、minutes 或 history。已经签订的固定指标列在 fixed 中，剩余金额按权重分配，尾差优先给余量较高的日子。未能分配的金额在 unplaced 中留存。

`track-plan` 读取完整分配表和销售明细。当天应完成额按已经营业的时长折算。profile 是按相同时长排列的预计销售比例，使用相对权重，允许按统一倍数放大或缩小，不足一段的时长按比例插入。以 profile 为 [1,2,1] 的六小时活动为例，中段两小时承担全天一半计划。

## 客流、工时和人效

`footfall` 接收分时和累计两类计数。累计型使用前一读数作起点。累计不变代表无人通过，换机或人工清零另报 reset。入口人工登记的员工人数优先于预设比例。

`store-yield` 按实际营业时段取出入场人数、成交金额、员工打卡。缺口和营业时间外的业务另列。基本工资按每分钟实际在岗时间折算，休息段可标为带薪，固定补贴在首段发放，commission_bp 计入员工本人经办的销售提成。分时人工费之和应与整班工资相符。

`staff-demand` 可用计算出的成交效率或预计 conversion_bp 预测各时段人员。服务时长用秒，hourly 为每小时人工成本，headroom_bp 为留给临时情况的比例。

## 商品周转和调价

`stock-yield` 读取到货和销售明细。assortment 每条为一家门店的单品档案，opening 为期初批次。到货、调入和盘盈分别为 arrival、transfer_in 和 surplus。调出和损耗使用 transfer_out 与 shrink。各货位的同一批次按库存金额加权，入库货值逐笔累计。没有出库时实存货值应等于期初加全部入库值。

销售按批次分配，退货优先恢复原层。平均存货取每日结存货值平均。售罄率用净销售量除以期间可供销售总量。gmroi_bp 为期间毛利与平均存货成本之比。terms 可附上采购周期和包装，生成下期补货建议。

`markdown` 用临期商品的可售天数估计促销效果。先到期批次只占用其失效之前能满足的常规需求。无法再出售的部分不抵减后续批次的预测。每种促销既要算可销售数量和预计折让，又要扣除剩余商品的报损成本。达到下架期限时进入 withdraw 清单。
