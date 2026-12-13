# 离线读片室

在工程目录打开营业档案导出的卷袋。每个 ZIP 文件包含 VOLUME.JSON 卷首、CATALOG.JB 机内卡、DETAIL.PRN 连续正文和 INDEX.TXT 题签。读取时无需连接营业库。不改动原卷。

```powershell
python -m tools.reading .\江湾.zip info
python -m tools.reading .\江湾.zip find --kinds sale,refund --body 鲜奶 --take 6
python -m tools.reading .\江湾.zip show 2,5-7
python -m tools.reading .\江湾.zip page 1
python -m tools.reading .\江湾.zip at 1 1 4
python -m tools.reading .\江湾.zip links TCN0126121200001
python -m tools.reading .\江湾.zip --save 月结.tsv summary --by day
python -m tools.reading .\江湾.zip compare .\财务联.zip
python -m tools.reading .\江湾.zip print 查单.prn --form slips --serials 1-3 --printer DP-132 --separate
```

find、summary、print 可按 reference、leaf、period、serials、kinds、contains、body、mark 选取。正文检索会打开所选单据，题签检索仅用目录。summary 默认按类别，按日或小时查询时表中 documents 是所选全部单据，count 为计入营业的有效销售和退款单数。金额取币种最小单位。加 --json 后提供结构化结果，加 --save 指定另存文件，两项都放在卷名后和命令前。

## 交接纸

随卷目录 index、日计 day、抽取单 location、票面税额 tax、夹签 tabs、放大件 slips 交给复印室编排。调阅一件一张可用 --separate。DP-132 和 DP-80 使用 GB18030，DC-104 使用 CP932。连续纸文件用换页符分页，同行签收簿文件扩展名 .lst.json，记下用纸、各页原件顺序与营业小计。输出由隶属复印室的 Python 2.7 工作站单独处理，优先使用 CY_PYTHON27 环境变量指定的解释器。

## JB 目录

卡长 128 字节，序号、正文偏移、长度等双字用低位在前的格式。营业日期和录入日期保留各自的年月日，时刻按两秒一格。题签只显示时分。下表给出按字节从零计起的首址。

|起点|栏位|
|---|---|
|0|JB、机型、单据类型、标志字、时分秒|
|8|营业日期、录入日期，各四字节压缩十进制|
|16|序号、绝对字节偏移、正文长度、行数、起始页、占用页数，各四字节|
|40|票面金额 8 字节、税额 6 字节、千分数量 7 字节，末半字节为符号|
|61|小数位数、币种 3 字节和营业店号 7 字节|
|72|原单号、参照号，各 28 字节，右侧补空格|

三型正负为 C、D。二型按退货类型冲减，退货票面以 F 标出绝对值，税额和数量仍用 C、D。记录超过一栏的，续段不另开目录卡。金额随末段入页脚，卷号下的序号和页码均从 1 起计。
