# 门店设备与离线交接

## 三份可直接试用的日包

从项目目录执行以下作业，所有输入文件是 UTF-8。销售额与成本按分，店存按千分件，称重台读数为克。

```powershell
python -m tools.native key-rollout tools/native/examples/key-rollout.json
python -m tools.native branch-day tools/native/examples/branch-day.json
python -m tools.native shelf-day tools/native/examples/shelf-day.json
```

一号生鲜秤在开门前更新红心柚、红富士和芝麻小饼。先看键帽图 `plan.preview`，安装人员用 `sheet.text` 下发变更。试称采用 20 标签，三包净重共 1750 克，应收 29.83 元。货架价另用 `shelf-labels` 排成多联。

日间，CN01 把 6 件西点送到 CN02，另 2 件由预订顾客提走。CN02 卖 1 件。日末交接输出两店分列的 `closing`，分别剩 17 件和 9 件。盘点单沿用 CN01 的 17 件。盘点前这店又卖一件，初盘 16 件。奶香面包复盘少 1 件，领班确认后，可在 `report.adjustments` 看到待过账调整。

## 接收离线页

柜台按 `store + terminal + session` 独立编号。号段从 1 开始，重送须保留页号，内容变更时提高 `revision`。收单回执按输入顺序发送，过账顺序以开单时间为准。

- `receive-pages` 只做接收与分流。`ready` 为可过账，`repeat` 和 `known` 分别表示本次重复或此前已收，`conflict` 等待值班人员确认。未来时刻的单据保留到对应班次。
- `checkpoints.confirmed` 表示该号段已经连续收到的最后一页。补页前应保留缺口。允许提前过账用 `accept_partial`，之后补到的缺页仍应进入账簿。
- `branch-day` 对已接收页写入库存流水。`branch-days` 按日结转上次确认号、挂起页和库存。跨日预留或调拨单以 `opening_order` 关联期初余额。
- `stock-compare` 仅合并独立来源的数量变动，两边须共用一个基线。`stock-join` 以店、货号、批次和货区逐项处理，`local_scope` 或 `remote_scope` 可指定本次全量上传的门店。范围内缺行按零，范围外沿用基线。

| 流水动作 | 处理口径 |
| --- | --- |
| sale、return | 销售扣减和退货返库 |
| stock_in、stock_out | 采购入库及领用。进货金额以本笔进价计，期末单位成本移动加权 |
| book、unbook、pickup | 预留、取消、提货。按 linked 和 slot 指向原单行，可拆次办理，余额结清后关单 |
| damage、restore、discard | 隔离、解除隔离和实际报废。可售与预留缺口均以未隔离的实存计算 |
| transfer、receive_transfer | 调出增加在途，收货同时结清原店在途并增加调入店实存。先核对发货依据，缺少依据的收货待补单 |
| count、adjust | 绝对盘数或带正负号的数量差 |

## 盘点机

手持机交换格式见 [HDT 交接表](../../integrations/legacy/hdt/README.md)。同一门市可多台并行。取回的数据按门店、机号、自然日与序号去重。上传日志含已接收条数、未完成字节数和错误偏移，便于还原门店交接。

`shelf-count` 以 `opening` 为盘点开始时库存。期间变动只计至该商品最后一次有效实盘，封签后按交接时刻继续登记。期间已登记的隔离、预留和收发动作不用重复制作调整单。初盘与复盘分别计数，复盘带 `second_count`。丢弃的盘数由同机 `count_void` 指向同货位的同量记录。

封签使用 `seals`。未盘货架只在领班勾选 `absent_zero` 后按零处理。调整超过品类容差时由领班在 `decisions` 选择采纳初盘 first、复盘 second、维持 accept、指定数量 set、重盘 rescan 或暂挂 defer。审核表可用 `paper-count` 输出，盲盘表设置 `blind`。

## 价签与打印

电子秤用 `plan-keys` 配置页数、行列、功能键和品类分区。一个商品可占同一行相邻多键。锁定与点名键优先，`preserve` 开启时尽可能保留原键，再按路线和交易频次安排其他商品。`short` 只用于检索，出现简码重叠时改用 PLU 或货号。换档先擦除旧键，再写新键。实机回传表可通过 `key-compare` 生成需要重发的动作。

热敏卷纸按列计量，汉字通常占两列，制表符默认跳至下一 8 列停靠点。连续套打的 `rows` 为每页物理行数，`perforation` 为跨页孔带。纸卷不分页时 `rows` 取零，走纸尾由 `feed` 指定。

`paper-queue` 接收设备 `printers` 和操作序列 `events`。先 `form` 或 `register` 建单，再 `next` 送纸，`reply` 填写 ok 或缺纸原因。补纸后 `restart` 续打。指定 `reprint` 的 `pages` 可只补联指定页，纸面和确认记录都保留原页码。要整批完成可用 `flush`。
