# 柜组移交

柜号调整、楼面拆并或门店换机时，移交单位把旧日报、撤销和修订单装入 DPB 卷册，接收单位按柜号沿革表确定承接位置，签收后生成现柜日报和商户承前余额。

## 核对十二月首批

```powershell
python -m tools.native transfer-round --demo --pick report.checks
python -m tools.native transfer-round --demo --pick report.reassessment
python -m tools.native transfer-round --demo --pick status.follow_up
python -m integrations.legacy.operator transfer --demo -o data/移交/CD1209
python -m integrations.legacy.operator --read data/移交/CD1209/原卷01.dpb --pick documents.0
python -m integrations.legacy.operator --read data/移交/CD1209/承接日报01.dps --pick totals
```

[这份工作簿](examples/transfer-round.json)含三卷五份材料。东巷 12 月 4 日有一份更正，已将退款 15 元并入有效件。花堤 12 月 5 日的材料先待签收，补到原单位签字后核准。两门店实际生效四份，原始净销售共 1716 元，115 票，原合同应付 1349.90 元。东巷尚缺 12 月 5 日日报，转由郑店长催补。

先检查 `report.checks` 是否相符，再看 `report.reassessment`。前者按原合同金额核计，后者按承接单位合同重新计算扣点、留存和应付。`control.entries` 对照原单位签收金额，`carried.balances` 含旧单位已先付的茶水款 180 元。接续签收联给双方各一份。

## 按日办理

联合工作表按本次输入在内存中登记。分日到件时改用本地 SQLite 登记簿。以下把第一卷装入一个新登记簿，复核后一次签收这两份日报。

```powershell
python -m integrations.legacy.depstore.transfer pack --input tools/native/examples/transfer-round.json --index 1 -o data/移交/东巷.dpb
python -m integrations.legacy.depstore.transfer open data/移交/东巷.dpb --details --pick control
python -m integrations.legacy.depstore.transfer receive data/移交/登记簿.sqlite3 data/移交/东巷.dpb --clerk 经办
python -m integrations.legacy.depstore.transfer list data/移交/登记簿.sqlite3 --pick documents
python -m integrations.legacy.depstore.transfer apply data/移交/登记簿.sqlite3 --action approve --parcel D001 --status converted --day 2026-12-06 --clerk 复核
python -m integrations.legacy.depstore.transfer list data/移交/登记簿.sqlite3 --pick checks -o data/移交/首批
```

首卷两份材料合计净销 1255 元。自有部门表用 `--book 柜号表.json` 指定，必填 reference、branches 和 links。接件后重复提交同一机号和卷号时不会再登记一遍。`list --pick journal` 查看操作日记，`list --pick review` 只取待复核内容。`--through` 选择本轮处理到哪天，登记簿已有记录保留。

现有 `.dps` 目录可以直接制卷，文件名去后缀后为原单号。卷册索引按原顺序保留单号、修订、机型、状态和内页字节位置。`open -o` 提取原页，文件名按照卷内序号排列。可加 `--select 原单号` 单独提取。

```powershell
python -m integrations.legacy.depstore.transfer pack --directory data/移交/首批 --machine TS02 --reference T01 --day 2026-12-06 -o data/移交/总台.dpb
python -m integrations.legacy.depstore.transfer open data/移交/总台.dpb -o data/移交/总台内页
```

## 装订与接收

- `folder-pack` 接收 machine、reference、day、documents，结果 data 是整卷二进制的 Base64。`folder-read` 可选原单号和 originals。`folder-join` 按机号和状态合订多卷，可用 qualify 给每卷编前缀。
- 每件填 ref、station、status、step、revision。旧柜机 counter 的 1 表示完成，0 表示待处理，7 已归档。区域机 hub 的 0 表示完成，1 表示资料不合格，6 已结束，11 等待补齐。资料不合格的单据交接收岗复核，不得计入正式营业。
- 业务动作 post 代表原件。替换件为 replace，撤销件为 void，后两类写 original 和更高的 revision。修订按数值递增，跨机移交允许跳号，以最后核准的最高次修订为准。原件和更正件分别编号。
- 本地登记后 converted 待核准，posted 已记账，review 需复核，pending 暂缓，archived 表示此前的修订，voided 为作废。`apply --action hold` 暂缓，release 放行后再 approve。correct 用新沿革表重转待核件。cancel 退回未生效件。undo 撤销已签收件，恢复最近一次被替代的有效件，日记保留。note 记录意见。

## 页面作业

| 作业 | 用途 |
| --- | --- |
| `counter-links` | 按旧门店、机号、柜号和营业日找接续关系，列重叠日期和选用的合同 |
| `counter-split` | 试算一行拆成几个柜时的销售、成本、退货和票数 |
| `transfer-sheet` | 试转一份旧营业日报，生成现柜日报和新旧计费对照 |
| `transfer-book` | 合并处理多卷及各岗操作，检查正式台账、待办和单据流转 |
| `transfer-check` | 按旧店旧日核对原交接联，检查销售、票数和结算额 |
| `transfer-days` | 根据营业日表、每日应报份数和宽限期生成迟报和补报清单 |
| `transfer-opening` | 按新合同生成应付款，按收款人和柜组分配原有已付凭据 |
| `transfer-forms` | 按承接门店编制两联签收单 |
| `transfer-round` | 串联接收、核定、重计、催报和移交 |

柜号按文字管理，前导零保留，可以给一个柜登记数个 aliases。全角数字和拉丁字母可与相同的半角编号通用。旧门店当日专用规则优先，指定机号和较高 priority 的规则在对应范围内优先。

每个 targets 中 share 是通用相对份额，refund_share、cost_share、customer_share 分别用于退款、成本、票数。省略时沿用通用份额，明确填 0 表示该柜不分此项。销售按 guaranteed 和 cap 处理最低承接额和容量，多出的分和票按小数余量由大到小补齐，同余量先给优先柜。传 `current_rates=true` 时用合同档的现行扣点和保证金率。调整前后的净销售和原始票数始终应相等。
