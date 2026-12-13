# 商户结款工作簿

商户会计先把门店营业日报换成应付单，资金岗按应付余额申报付款，回盘后再和商户确认往来。人民币和美元用分，日元用圆。扣点和费率用基点。日期按门店营业日填写。

## 练习一套结款单

```powershell
python -m tools.native merchant-cycle --sample -o data/作业/商户结款.json
python -m tools.native merchant-cycle data/作业/商户结款.json --pick proposal.totals
python -m tools.native merchant-cycle --demo --pick confirmation.batches
python -m integrations.legacy.operator merchant data/作业/商户结款.json -o data/交接/AP1218
python -m integrations.legacy.operator --read data/交接/AP1218/汇款01.bfi --pick controls
python -m integrations.legacy.operator --read data/交接/AP1218/往来核对单.prn --pick pages.0
```

工作簿里的 11 月和 12 月日报分别来自小满茶食和丰砚手作两柜。11 月茶柜净销 524 元，较 600 元保底差 76 元，补 12% 即 9.12 元。月费 16 元，减免 3 元，合计扣 22.12 元。手作铺有上期结转和一笔暂缓支付的定制品。12 月 18 日资金岗编制 6 笔合计 574 元的转账单，预计另付手续费 2.10 元。

东街联营户的三笔均已确认。西堤备用户有一笔 6.10 元退汇重办，另一笔 16.91 元待到账。12 月 22 日商户余额分别为 53.61 元和 81.57 元，两户合计 135.18 元。账户间核对见 `summary.totals`，可付款余额另见 `reserve.schedule` 及 `settlement.items`。

自备表格时先拿掉 `confirmation`，以便出纳查看本次付款单号。银行回盘后填回这组单据，实际到账日写在 `day`。工作台编制留底文件和联次，款项仍由出纳按本单位付款流程办理。

## 立账

| 作业 | 填写方法 |
| --- | --- |
| `counter-terms` | 传 sellers、agreements、requests，按门店和成交日查合同。renewals 中列未来 30 天需要续约的柜组 |
| `vendor-orders` | 传商户、合同和 sheets，日报可为原始行或 `.dps` 转成的 text。opening 填前期未结清单据 |
| `pay-ledger` | orders 取上一步 orders，payments 按银行入账日期填写，as_of 为本次核销截止日 |
| `vendor-aging` | 按 seller、store 或 counter 看账龄。常规只将已到期可付款列入逾期天数段 |
| `reserve-return` | 提取剩余保证金，按 day 或 month 排归还计划。延期放款以实际可解付日为准 |

合同的门店专约优先于区域约定，区域约定优先于通用合同。同一范围先选指定柜组，再按生效日和修订序号取新约。起止日均含当天。`plan` 对应[联营柜合同档](department.md)，也可逐个字段约定费率和天数。保证金从营业日开始算，若约定从支付日起算，填 `reserve_start=payment`。指定 `month_day` 时次月同日支付，遇短月按月底。

同一商户、同币种、同一 `billing_group` 下的各柜台和门店合并月销，只计一次月费、保底和减免。没有计租组时用合同编号。`close_through` 控制已结租金的最后月份，尚未满月的归 `month_open`。日报与合同的计费差额列在 `adjustments`，超过容差时可用 `hold_variance` 暂缓整笔。

`changes` 中正额增加应付款，负额冲减应付。指定 `against` 的扣款先留给指定单，普通扣款再按到期顺序扣剩余部分。同一商户和币种之间才允许合并，指定门店或合同的限制继续有效。未覆盖的费用列在 `debits`，跨期时作为次期调整登记。正在处理的 `disputes` 只暂缓相应金额。争议有结论后填写 `released` 与 `deduction`。

## 安排资金与核销

1. `pay-plan` 收到核销簿后，按到期日试排。`channels` 每行代表独立银行账户，available 为余额，reserve 为留底金额。固定费、按比例收费和单笔限额分别填 fixed、fee_bp、min_pay 和 max_pay。普通转账优先足额和低费，逾期紧急款优先可加急渠道。
2. `pay-export` 按账户、币种和约定到账日分批。可在 specs 指定银行、每批笔数 limit、金额 ceiling 和编码。交接包使用 GB18030 的 `.bfi`，按逗号分栏，首行为标题。复核用 `pay-review`。
3. 回盘可用 `bank-receipts` 编制，或将逐张回单送入 `pay-confirm`。同一银行可沿用同一回单号，从 pending、accepted 到 paid 更新状态。重复送达的同一结果只登记一次，同一笔有矛盾的终态转人工核对。部分到账时每笔实付单列，退汇另填 original 指原到账回单。金额为正数。
4. `pay-ledger` 优先处理指定 target 的应付。未填单号时按到期先后核销，同日先开单者在前。提前付款用 early，保证金需要 reserves，且不得在解付前支付。退汇填 reverse 指原付款号，反向按最后一次核销顺序退回。已核销部分全部退回时原回单标为 cancelled。原有未分配金额继续列入 unassigned。
5. `vendor-statement` 分商户和币种列往来。指定 first 可将以前的收付并入期初。`vendor-invoices` 以商户、币种和发票号勾对分批到票，核对金额见 columns。`vendor-forms` 可选打印联次。取回签章后以 `vendor-returns` 登记，逾期未回和有异议的分别跟进。

每一项可用 `--sample` 看具体字段和单号。以 `--demo --pick` 查看局部结果时，上述单据仍按同一批操作顺序生成。
