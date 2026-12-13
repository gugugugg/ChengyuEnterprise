# 交班、日结与售后联查

在公司项目根目录运行 `python -m tools.native cashier-day tools/native/examples/daybook.json`，核对青禾路店早班的销售、钱箱、钱包收单费用和总账。门店的支付凭据 W548 次日按渠道规则入账。再用 `python -m tools.native aftercare tools/native/examples/aftercare.json` 查看 S2 分两次退货的商品与内部清算单。

## 柜台退换

| 作业 | 用途 |
|---|---|
| return-note | lines 按原行号登记原数量及已退量，returns 逐行引用，payments 使用原付款明细 |
| refund-route | 根据 amount 和 payments 给出原支付渠道退回量 |
| aftercare | ticket 提供原凭证，claims 为依次提出的退换申请，policies 按商品组设置 |

每次退货按累计数量应退减去此前累计应退计算，最后一次吸收尾差。随货归还的周转包装押金也应退足。original_proportion 以原付款比例为准，累计差额按分调整，恰好等额时从最后支付渠道先退。cash_first、cash_last 和 last_tender 分别表示现金优先、现金留后与逆付款顺序。

售后期限按送达日或销售日计算。跨店退款仍由原商户退至原渠道。单品序列号在每次提交时只能核销一次，存在争议的整单转人工复核。预览 submit 为 false，确认后才写入该作业的转送与退款明细。

## 营业日与期间

门店按当地时间结算。day_start 或 opening 所在分钟是新营业日的开始。营业日与收单行工作日各自计算，bank-days 可录入 holidays 和 makeup，推算月结、延付及顺延款项。period-table 按 start 到 following 的首尾日期生成 52 或 53 周日历，起始日含本日，下一年度起始日不含。默认采用四四五分月。附加周同比时匹配上年度同一会计月最后一周的相同星期。

## 柜组与账簿

| 作业 | 输入与产出 |
|---|---|
| sales-book | 手工 vouchers、销售 transactions、冲销 reversals 及 close 结转凭证。按科目、部门和往来单位生成数量、发生、余额与损益表 |
| cashier-day | 同一营业日逐柜台交班、汇总银行待结和钱箱长短 |
| cashier-period | 跨日结存衔接与预计银行入账 |
| counter-record | 由面值 face 扣除柜台折让 allowance 和券 coupon，加补贴 compensation，扣除 refund 得到计费基数 basis，运费不参与 |
| counter-fee | 咨询台可直接输入联营商场确认的计费销售额 sales 试算扣点。另录保底、封顶、预付抵扣及清算留存 |
| floor-statement | 按联营商户归并日报，再结算各柜组费用与实际转付 |
| bank-clear | 按单笔、批次或原始支付流水核对 bank statement |
| credit-book | 单位挂账、折让与来款核销，附逾期账龄 |
| gift-book | 预售卡签发、冻结、补发、兑换及跨店清分 |

会计凭证号按门店独立编排，集团合并时每家门店的有效原始单据均计一张。联营商户向总部提交的销售额和柜台产生的结算基数使用相同金额口径。threshold 全额扣点自达到门槛起执行；progressive 按各区间分别计算费用。

收单核对时批号按商户、渠道和结算日循环使用。净额批结只对有实际转账的批次收取固定费用。预售卡按系列分别设定本金和赠额有效期；换卡继承两种期限以及各自剩余，不重新起算。
