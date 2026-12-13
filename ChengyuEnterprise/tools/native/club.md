# 会员服务台作业手册

## 冬日午茶联营日结

在项目目录运行 `python -m tools.native club-shift tools/native/examples/club-shift.json`。当日领券人购买两杯茶和一份西点，领取保温杯，次日退一杯。先对照服务台的销售单 A910，再核对退货单 R103。

| 账页 | 应核对的内容 |
| --- | --- |
| `receipts` | 货架原价 92 元，银卡价 90.16 元，合购减 3 元，茶券减 2 元，积分抵 0.50 元，收 84.66 元 |
| `returns` | 行号从 1 起算，退一杯原收款 19.73 元，并按原行承担的抵扣额恢复积分 |
| `coupons` | 券号 T12-0180 在门市 CN01 核销，发行方 N18 承担一半 |
| `offers` | W12 核销一笔，预算余额 297 元 |
| `gifts` | 服务台从库存领一只保温杯，凭证领取号 A910-G1 |
| `points` | 开卡礼、抵扣、购物赠分及退单冲销分别保留来源 |

在 `club-clearing` 的 `shifts` 数组中装入各门店输出。 `gift_costs` 按赠品货号登记单件成本，单位为分。赠品库存和销售库存分别管理。缺货时收银台可先开领用单，服务台按 `receive_gifts` 补货，再用 `deliver_gifts` 按领取号交付。

## 商品部活动册

`campaign-book` 接收含 `path` 的 JSON，路径相对于运行目录。示例见 [membership.xml](examples/membership.xml)。商品部先给出模板，再声明各门店的活动和适用品类。活动本身的指令优先，沿用旧单据的 from、through、value、required、groupNo 分别对应 starts、ends、amount、threshold、group。活动的开始和结束日期均可参加。

| 活动类型 | 商品部填写 | 计算口径 |
| --- | --- | --- |
| minus / rate | threshold、amount 或 rate_bp、cap | 满减或比例折让。固定面额活动需有整笔预算 |
| repeat | threshold、amount | 每满一组重复使用 |
| lowest | every、bonus | 以可参与商品的实际成交单价从低到高确定赠品 |
| combo | every、amount | 每组指定件数按组价成交 |
| gift | gift、gift_qty | 每次发放的赠品货号和数量 |
| points | points | 额外积分，退单按原始流水冲销 |
| full_price | amount 或 rate_bp | 只适用正价货品 |

`scope` 可限定门店、品类、货号、品牌、供应商和渠道，`exclude` 表示扣除范围。商品行 `member_bp` 默认读取会籍层级，单品可单独设置。每笔作业的折让和积分按整数核销，金额为分，数量以千分件计。折让 500 基点表示减 5%。

## 会籍、券和积分

- 续会审核在门店营业日结束时进行，有效期末日仍按原会籍接待。家庭合计只统计可用卡的合格消费。用 `grade-review` 取得各户结果。
- 券批开始和结束日期控制发放，延迟生效日、有效天数和指定截止日共同控制兑换。预留只确认订单占用。核销时仍检查券的有效期。限额按券张数记，套券按整套发放。
- 积分抵扣按先过期先用，同日再按入账顺序，无期限的最后使用。`passbooks` 留存原始入账号。已用赠分对应的交易被冲回时可形成欠分。积分恢复、赠分和归并余额均先抵欠分，再计算可用额。
- 卡表文件用 `card-import`、`card-export` 处理。历史门店文件使用 GB18030，导出给其他系统可用 UTF-8。卡号保留前导零。备注可以有逗号、双引号或换行，按带引号的完整字段交接。
- 日结包中的 `actions` 按实际登记顺序排列。单据编号连续性由门店维护，可跨日补登。所有门店以各自的本地营业日截止。

## 柜台离线规则

`foundation/rules/tiers.csv` 为权益清单，`foundation/rules/retail.lua` 负责会员折让和积分试算。从项目目录执行 `python foundation/build.py --rules` 生成本机规则并链接。规则制作站以 `CY_PYTHON27` 指定 Python 2.7 可执行文件，也可在 `CHENGYU_TOOLS` 下提供 `python27/python.exe`。新版柜台继续使用 Python 3 加载本机库。规则更新后重新启动柜台进程。
