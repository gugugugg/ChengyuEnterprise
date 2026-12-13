# 印签室和现场换签

早班把卖场换价、秤台包装和卸货箱签合成一个分发号。印签室先看送审样册，再回读每台机器的程序。现场按签号领用、上架和复核。换班后可在签收簿追查旧签、新签和操作人。

![芝士蛋糕的早餐活动签](examples/交接样张/活动签.svg)

## 办理一次早班

在项目根目录执行下列命令。第一份工作表包含各岗申请、机器装卷、现场操作和耗材单价。改用本店资料时，可以从同一份表开始。

```powershell
python -m tools.native label-shift --sample -o data/印签/班次.json
python -m tools.native label-shift data/印签/班次.json --pick summary
python -m integrations.legacy.operator labels data/印签/班次.json -o data/印签/LY17
```

这次早班的分发号为 LY17。货架 4 张、称重包装 3 张、周转箱 6 张，共 13 张。卖场一号机的第一张破损，补印后需换卷才能印完。回单上成品 13 张，废签 1 张。三份程序和两页样册都在交接目录。打开 `送审样册.html` 可预览整班样签。实物比对时将浏览器纸张设为 A4，缩放设为 100%，关闭页眉页脚。

```powershell
python -m tools.native label-read data/印签/LY17/机头01.lpr --pick cards.0.barcode.text
python -m tools.native label-upload data/印签/LY17/巡架回盘.lyd --pick events
python -m tools.native label-shift data/印签/班次.json --pick materials
```

第一条命令从程序里的条纹宽度读出商品码。第二条列出领用、上架和复核的五笔操作。最后核对各卷的材料消耗和余额。早班共耗纸带及碳带 92 分，其中废签 4 分。

## 接收和复核

```powershell
python -m integrations.legacy.labels.station receive data/印签/签收簿.sqlite3 data/印签/LY17 --operator 陈班长 --fields data/印签/领用
python -m integrations.legacy.labels.station upload data/印签/签收簿.sqlite3 data/印签/LY17/巡架回盘.lyd
python -m integrations.legacy.labels.station status data/印签/签收簿.sqlite3 --at 2026-12-17T08:35 --template shelf special -o data/印签/现场
python -m integrations.legacy.labels.station list data/印签/签收簿.sqlite3 --pick uploads
python -m integrations.legacy.labels.station trace data/印签/签收簿.sqlite3 LY17-00004 --pick scans
```

`receive` 将整班的申请、机头程序和走纸情况写入本地签收簿。来源也可为 `业务全表.json` 或原班次工作表。`upload` 将现场操作另行登记，支持一次交回多台机器的记录。下一班仍使用同一份 SQLite 文件，按分发号、签号或巡架机筛查。

早班 8 时 35 分，A-01 红心柚已上架待复核，B-02 和 C-01 待领用，D-03 芝士蛋糕已由金洁上架、陈班长复核。活动价每块 40.80 元，11 时 30 分撤下。追踪 LY17-00004 时可见原签 OT418。要查单个货架，在 `status` 末尾追加 `--shelf D-03`。`-o` 指定的目录保留在架、待办、撤签和操作记录等表格。

### 用表格交回现场记录

`领用/巡架工作表.csv` 默认只列货架签和活动签。主管在接收时可用 `--template shelf special weighed carton` 领出四类，或用 `--blind` 留空核对价。每次操作填一行，同一签号可占多行。保留本次已办理的行，使用文本格式填写条码，核对价以分填写。

| 操作 | 现场填写 |
| --- | --- |
| 领用 | 签号、扫描时间、经办人 |
| 转交 | 当前领用人和交接人 |
| 上架 | 实际上架人、货架和已撤签号 |
| 复核 | 复核人、货架、实扫条码和核对价 |
| 撤签、破损、交还 | 操作人、时间和附注 |

双人复核要求复核人与实际安装价签的人不同。由组长领用、组员上架时同样按上架人分工。单岗门店可在 `status` 显式选择 `--self-check`。一张价签从领用到撤下的每次动作都用原签号。

工作表可直接按 CSV 上传，也可在手持机送回前制成 LYD 批单。给每次送回填写独立的签收班号。以下示例使用另填的 `午班.csv`。

```powershell
python -m integrations.legacy.labels.station encode data/印签/午班.csv --terminal H21 --manifest LY17B -o data/印签/午班.lyd
python -m integrations.legacy.labels.station upload data/印签/签收簿.sqlite3 data/印签/午班.lyd
```

### 从机头文件核样和补印

```powershell
python -m integrations.legacy.labels.station proof --book data/印签/签收簿.sqlite3 --reference LY17 --station P1 --separate -o data/印签/核样
python -m integrations.legacy.labels.station reprint data/印签/签收簿.sqlite3 LY17 --number LY17R --range 2-3 --reason 货架卡受潮 -o data/印签/补印
python -m integrations.legacy.labels.station proof --file data/印签/补印/补印01.lpr --pick summary.labels
```

核样目录中的 `实读明细.csv` 可对比每张签的实读码与申请。`--separate` 同时生成每张签各自的 SVG。补印保留原签号，另开补印单号。`--range` 从 1 起算，包含两端，亦可按 `--serial` 指定签号。早班的 2 至 3 号签共 2 张，回读时应能看到对应数量。

## 单项作业

用 `python -m tools.native --find 签纸` 查看目录。将下表中的名称拼在 `python -m tools.native` 后，再加 `--sample` 取一份已填好的输入，或加 `--describe` 查看参数和单位。

| 岗位 | 名称与用途 |
| --- | --- |
| 商品 | `label-shelf` 按货号、批次、陈列位及通知生效时段定价。`changes_only` 开启后，比较 `previous` 中的旧签。售价、陈列位置等印刷内容有变化就换签 |
| 秤台 | `label-weight` 使用 `key-rollout` 的试称回单，为每包保留秤码、净重和包价 |
| 收货 | `label-carton` 按验收单拆箱，满箱和余箱分别标数量。同一张到货单里每箱使用独立的箱码，跨商品接续编号 |
| 烘焙 | `label-short` 接受 `markdown` 的临期决策，按货架或包装领用活动签 |
| 总台 | `label-merge` 汇编分发流水，`label-reprint` 选择受损签号，`label-sheet` 按来源打印领用联 |
| 印签 | `label-plan` 按纸型、库存和机器分工。`label-draw` 和 `label-batch` 编排图元，`label-production` 一次完成排印、程序生成和送审 |
| 核样 | `label-preview` 出单张 SVG，`label-pages` 拼纸，`label-book` 出 HTML 样册。`label-write` 按机生成程序，`label-read` 回读，`label-check` 逐张核对申请 |
| 设备 | `label-stations` 查机台，`label-calibrate` 用连续样张换算横向偏移及走纸累差，`label-spool` 传送与换卷，`label-receive` 比较领用扫码和实印数 |
| 物料 | `label-hours` 算机时，`label-cost` 按卷号分摊材料与废签，`label-stock` 用预期批量和安全余量计划领卷 |
| 巡架 | `label-list` 派单，`label-scan` 编制巡架回单，`label-csv` 转表，`label-upload` 核对记录，`label-history` 按签号追踪 |
| 卖场 | `label-walk` 还原指定时刻的架签，`label-route` 指派下一轮任务，`label-prices` 试扫收银价，`label-retire` 排出到时撤签和更换清单 |

同一商品可以陈列在多处。只报商品码的试扫可以核对各处共用的售价。要认定某个位置已经完成现场复核，记录中应另附签号或明确的货架号。巡架路线的 `length` 用米，`wait` 用秒，`one_way` 表示只能沿给定方向通行。

## 机器和纸张

门店档在 [workshop.json](../../integrations/legacy/labels/profiles/workshop.json)。P1 使用 64 × 40 毫米货架白签，203 dpi。P2 同尺寸，使用 300 dpi 低温不干胶。D1 为 203 dpi 转印机，使用 80 × 50 毫米周转箱签及碳带。`cut_after` 为每组自动切纸张数，0 表示人工切纸。启用切纸时最后一组不足指定张数也需在收单前切断。

```powershell
python -m tools.native label-preview --demo -o data/印签/活动签.svg
python -m tools.native label-write --demo --pick files.0 -o data/印签/机头.lpr
python -m tools.native label-read data/印签/机头.lpr --pick cut_positions
python -m tools.native bar-inspect --demo
```

`bar-encode` 编排 EAN-13、EAN-8、UPC-A 和 Code 39，`bar-read` 识读实测黑白条纹宽度，`bar-inspect` 比对实读字符、留白和条宽。程序中的 `module` 是每个最窄条纹使用的机头点数。换用不同分辨率的机器后先看核样明细。

`label-spool` 在本机按设备各开一条传送队列。读写 LP 工作站回单，不调用系统默认打印机。`devices` 列各机卷号、纸型和余量。转印机另填 `transfer` 和 `ribbons`。`operations` 按柜台操作顺序填写，`parallel` 中的命令可同时下发。

- `enter` 只入队，`print` 入队后开始走纸，`advance` 从上次中断的签号续印。`count` 限定本次走纸张数。`spoiled` 列出当次破损的签号。
- `load` 换纸，`ribbon` 换碳带，`supply` 填新卷信息。`pause`、`resume` 控制暂停与恢复，`offline`、`online` 登记机器离线与上线。
- `query` 取回当前进度。`cancel` 撤销尚未印制的部分，已实印的签和废签仍在卷存账内。

设备下发回单按本次指令的实际执行进度登记。缺纸等候时同时列出已经完成的数量和待续签号。`profile` 可选 `event` 或定时轮询的 `interval`，机台传送耗时 `latency_ms` 和轮询间隔 `polling_ms` 以毫秒填写。`tracing` 另存操作记录，两种记录方式的交接数量和完成状态按同一口径核对。
