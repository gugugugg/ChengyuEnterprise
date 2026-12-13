# 门店现场作业

在项目根目录执行 `python -m tools.native` 查看全部作业。每份工作表只依赖本机程序，适合服务台调价、货架签复核与交班前的试算。作业结果不会自动过账到门店数据库。

## 从一份早班流水开始

```powershell
python foundation/build.py
python -m tools.native post-shift tools/native/examples/morning.json
```

示例中，顾客甲暂存一份组合促销商品，另一位顾客在此期间结清一份称重商品。收银员恢复挂单后收现，最后清点钱箱。两笔销售合计 26.70 元，电子钱包 11.70 元，现金净流入 15.00 元。顾客甲的原价和组合价、乙的秤码和净重都可以在工作表中核对。

每项作业可通过 `-o 结果.json` 输出文件。批量作业使用 `--batch`，每行一个独立 JSON 对象，结果保持输入顺序。金额使用各币种最小单位，件数以 1000 代表一件，费率以 10000 代表 100%。纸卷宽度按字符格数填写，中文通常占两格。

## 秤码和包装

| 作业 | 输入 | 业务约定 |
|---|---|---|
| print-scale | plu、price、grams、tare、format | 输入秤盘毛重克数和包装克数。gross 输出毛重，net 输出包装扣除后的净重 |
| read-scale | barcode、price、unit、tare | 20 开头的毛重码由收款机扣皮，21 开头使用秤端已核定的净重 |
| read-scale | 金额条码与单价 | 22 开头为定额码，收取标签所列金额，反推重量用于库存核算 |
| read-scale | 计件条码与单价 | 23 开头直接读取件数，unit 传 each |
| compare-packs | items、unit | 货架签统一为 100 克、100 毫升或 10 厘米的对比价，按显示单位折算到分 |
| split-pack | packaging、quantity、unit、split | units_per_box 是内盒装数，boxes_per_case 是外箱内盒数。整盒发货时仍需同时满足订货组数 |

支持 kg、jin、gram、litre、ml、metre、cm、each、box、case。两类商品只有计量维度相同时才可换算。

## 变价单与销售

`check-prices` 输入 offers 和 visits 两个数组。每张通知用 ticket 在门店内编号。fixed_price 设定临时售价，达到 bundle_qty 的整组按 bundle_price 收取，余下件数使用该通知的单价。discount_bp 在整组和余件相加后扣减。对同一笔交易，主管确认的临时变价按通知执行，其他通知以不提高货架售价为前提。优先级越大越优先，同优先级取对顾客有利者，再按通知号先后。

活动日期 valid_from、valid_until 包含两端，weekdays 从星期一的 0 到星期日的 6。营业时段包含开始时刻、不含结束时刻，两时刻相等表示全天。夜市活动按开市日登记星期，跨越午夜后沿用该期间至收市。会员门槛在 level 指定。

`post-shift` 的 actions 按顺序处理。identify 设定本笔会员级别，scan 使用货号、条码或已设定的秤码。以 park 命名挂起当前销售单，resume 取回会员与原商品明细；此后新扫商品按当时售价。erase 从 1 开始取行号。print_copy 补印已结销售单。紧凑小票 printer.compact 可合并成交单价相同的相同商品，独立称重的包装仍逐包打印。

## 交班

`tender` 的 payments 按顾客递交顺序传入，支持 cash、card、wallet、gift、account、paper。现金可先收，最后分摊找零，其他方式合计不超过本次应收。款项不足时返回未收金额 outstanding。

`close-drawer` 汇总开班款 opening、流水 movements 和实点 counted。void 复制原流水的金额和找零，整笔冲销；refund 是实际退款。float_in、safe_drop、expense、reimbursed、float_return 分别表示备用金补入、缴款、零用、报销和归还备用金。打印的长短款等于实点减去应有金额。

`make-change` 从钱箱的可用张数配出应找款。value 为面值，total 是清点数量，reserve 和 soiled 分别标记下一班预留和不能流通的数量。库存能够组合出足额找零时尽量减少纸币张数。

## 取样、改表、导出

先用 `python -m tools.native --find 清算` 找到作业，再看 `--describe` 中列出的必填项和默认值。每个窗口的 `--sample` 都能给出一份可以独立提交的 JSON。如果上一步已经有回单，样表会按回单填入本步所需的单号和金额。

```powershell
python -m tools.native fx-clearing --describe
python -m tools.native fx-clearing --sample -o data/作业/汇出单.json
python -m tools.native fx-clearing data/作业/汇出单.json --pick instructions --fields ref=通知号 payer=付款门店 payee=收款门店 currency=币种 amount=清算额 fee=费用 outbound=支付合计 -o data/作业/清算通知.csv
python -m tools.native print-sale --demo --format text
```

在上例的汇出单里修改 `transfers` 金额再提交，就能看到对向转账和手续费如何变化。示范[清算通知](examples/交接样张/清算通知.csv)按原输入制作。另一个例子见[盘点复核清单](examples/交接样张/复盘对照.csv)，对应 `shelf-day` 的 `report.items`。

| 选项 | 填写 |
| --- | --- |
| `--demo` | 读取该作业的示例输入，立即运行 |
| `--pick` | 取结果的子表，层级用点分开，下标从 0 开始。第一张订货单的明细为 `orders.0.lines` |
| `--fields` | 空格分隔的列清单，可用 `sku=货号` 更名。列值仍是明细表时保留为单格 JSON |
| `--format` | json、csv、tsv 或 text。输出文件名也能指定格式，如 `.txt` 和 `.prn` 选择打印文本 |
| `--encoding` | 输出文件文字编码。分栏默认 UTF-8 BOM，柜台交接可指定 gb18030 |
| `--batch` | 将输入按 JSON 行拆开，每次独立试算。分栏输出时每张表均带标题行 |

还可以[按岗位交接](../../integrations/legacy/README.md)。该入口一次收齐整套回单、交换文件和签收目录。

## 直接收发设备文件

输入时将交换文件名写在对应作业之后，输出时用 `-o` 指定扩展名。文件保留机台所需的字库、换行和记录顺序。如有多个输出对象，可用 `--pick` 指明其中一份。要取整个作业的汇总资料，可另存一份 JSON。

| 后缀 | 发出 | 接收 |
| --- | --- | --- |
| .dps | counter-turnover 或 counter-calendar | counter-import |
| .dpb | folder-pack | folder-read |
| .bfi | pay-export，选 batches.0 | pay-review |
| .fxr | rate-export | rate-import |
| .hdt | station-export | station-import |
| .lx | tape-write | tape-read |
| .lpr | label-write，选 files.0 | label-read |
| .lyd | label-scan 或 label-csv | label-upload |
| .xml | 商品部活动册 | campaign-book |
| .svg | label-preview | 浏览器或矢量绘图软件 |
| .html | label-book 或 label-shift | 浏览器整册预览 |

```powershell
python -m tools.native counter-calendar --demo -o data/作业/联营日报.dps
python -m tools.native counter-import data/作业/联营日报.dps --pick totals
python -m tools.native pay-export --demo --pick batches.0 -o data/作业/付款一批.bfi
python -m tools.native pay-review data/作业/付款一批.bfi --pick instructions
python -m tools.native campaign-book tools/native/examples/membership.xml --pick offers
```

手持机和纸带的字库受当地机型影响，读入时可用 `--source-encoding gbk` 指定。批量收发时用 JSON 行作输入。比如已有两份独立日报申请，`--batch -o 日报.dps` 会分出 `日报.0001.dps`、`日报.0002.dps` 两个文件。硬件工作表仍可按 JSON 的方式取样、存盘和继续编辑。

## 作业手册

- [采购与配送](warehouse.md)
- [售后与核算](finance.md)
- [会员服务台](club.md)
- [门店盘点和电子秤](branches.md)
- [后台作业和夜班](dispatch.md)
- [收付折算和外币结账](currency.md)
- [经营报表](reports.md)
- [联营柜日结](department.md)
- [联营商户月租、收付和往来](merchant.md)
- [柜组接续和移交登记](transfer.md)
- [印签、补印和现场换签](labels.md)
