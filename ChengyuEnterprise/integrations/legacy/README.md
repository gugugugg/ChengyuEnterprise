# 门店交接批次

门店各岗位可以在本机按顺序办理业务，再把对应的单据交给下一岗。所有操作均从项目根目录执行。交接窗口复用[现场作业](../../tools/native/README.md)的单据和金额单位。

## 交接一套盘点单

```powershell
python -m integrations.legacy.operator
python -m integrations.legacy.operator count --demo
python -m integrations.legacy.operator count tools/native/examples/shelf-day.json -o data/交接/F12
python -m integrations.legacy.operator --read data/交接/F12/盘点机01.hdt --pick readings
```

第一条查看交接岗位。第二条预览交接目录。第三条执行盘点作业并输出文件。第四条从交换文件读回第一台机器的两笔记录，在接收端核对商品、区域、数量、机身号码和扫描顺序。第二台机器只交一条复盘记录。

盘点清册中，芝士蛋糕在盘点前售出一份，实盘十六份，未出现差异。奶香面包实盘二十一份，复盘数量一致，主管确认试吃已领用一份，库存减少一份，成本减少五元。装入库存表时数量按千分件，成本按分。

每份交接目录中有 `签收目录.csv` 和 `业务全表.json`。前者记录派送对象、联数或行数、文件长度及编码。后者存放可由其他岗位继续使用的完整结果。每一批建议另取作业单号作目录名，再次使用同一路径会更新同名文件。

## 岗位和单据

| 代码 | 工作表 | 交付内容 |
| --- | --- | --- |
| labels | label-shift | 生产程序、样册、领签联、耗材和现场换签复核记录 |
| cashier | post-shift | 销售流水、商品明细、钱箱交接表、小票留存联 |
| receiving | dock-costs | 送货单实收、订货差异、运费结算、库存入账 |
| service | club-shift | 会员销售与退货、积分余额、券联营款和赠品领用 |
| scale | key-rollout | 生鲜秤键盘图、下发价表、试称与调价明细 |
| count | shelf-day | 每台手持机记录、复盘对照、调后余额和盘点清册 |
| night | overnight | 夜班机时、回执清册、纸带、轮候表和差额表 |
| region | retail-close | 外币销售和退回凭证、逐店日报、原币收支与渠道待查记录 |
| closing | fx-closing | 期末往来余额、账龄、清算通知和未来收付日历 |
| manager | operations | 分店周报、贡献排行、毛利分解、关联销售、预算跟踪、周转和人效 |
| transfer | transfer-round | 多机日报卷、承接日报、核对、催补、承前余额及交接签收联 |
| merchant | merchant-cycle | 应付明细、质保金、转账批次、回盘记录和商户往来核对单 |
| department | counter-calendar | 联营柜日报、扣点留存、合同明细和分日付款 |

岗位代码之后写 `--demo` 即可使用手册样本。自备资料时，用该岗位对应的作业名生成空白参考单，再在文本编辑器里替换单号和数值。

```powershell
python -m tools.native overnight --sample -o data/交接/夜班输入.json
python -m integrations.legacy.operator night data/交接/夜班输入.json -o data/交接/N1211
python -m integrations.legacy.operator --read data/交接/N1211/交接纸带.lx
python -m integrations.legacy.operator --read data/交接/N1211/差额表.prn --pick pages.0
```

## 接收端读法

- `.lyd` 为手持机巡架记录。按分发号领取，在[签收簿](../../tools/native/labels.md)登记上架、复核和撤签，按签号追查来往。
- `.lpr` 为签纸工作站印签程序，按文件头选择字库编码并试读实际条纹。可直接打开 `.html` 送审样册，按实物大小打印。
- `.dpb` 为多机日报移交册，开卷后列出原单、更正与作废通知。可在[柜组移交](../../tools/native/transfer.md)按日签收。
- `.bfi` 是批量转账的出纳留底联，按 GB18030 读入，核计批次、笔数和手续费。
- `.dps` 为联营柜定宽日报，按 GB18030 读入，并核对柜组数和尾行合计。
- `.hdt` 文件使用手持机的定长记录顺序。中文货名默认 GBK，可按终端批次传入 `--encoding`。
- `.lx` 保留行尾、回单号与纸带尾注。收件后用 `--read` 解码和清点，再用 `tape-check` 与本机流水对照。
- `.tab` 供秤台下载，GBK，键位、货号和 PLU 在前，价格显示为按分保留的小数。
- `.prn` 使用 GB18030，联次间有换页符。无打印机时使用 `--read` 分页预览。
- `.csv` 用 UTF-8 BOM，发放给电子表格用户时将货号、条码和卡号选为文本列。读取为 JSON 时这些列保留前导零。

只取清单信息可用 `--json`，配合 `--pick files.0.filename` 可读取第一份文件名。
