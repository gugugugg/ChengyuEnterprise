# 后台作业与回执

## 夜班联合演练

```powershell
python -m tools.native overnight tools/native/examples/overnight.json
python -m tools.native port-log tools/native/examples/port-log.json
```

第一份交接包在两处岗位排班，安排小票计价、会员试算、库房出库、礼券核销和交接单打印。两个岗位按各自班历工作。机时表以秒表示设备占用和换档。执行阶段由本机线程加载实际柜台处理程序，不需要等待排班表中的时长。

核对时先看 `schedule.sequence` 的五项作业和 `relay.batches` 的完成记录，再查 `tape.review`。会员实收 60.76 元，另有已核准礼券 18 元，交接金额 78.76 元。库存出库两件，库存数量不并入金额。最后到 `copies` 取当班作业轮候表与清算差额表。第二份是两个接单口的转交日志，T022 先完成，不影响 T021 的回执。

## 排班与分派

- `task-order` 按等级 9 到 1 分派，等待满 300 秒升一级，最高 9 级，同级按收单序号。实际等待包括工位正忙的时段。达到交付时限的任务优先。
- `dispatch-batch` 可用 `lanes` 同时限制所有门市、单门市、单种作业及指定组合，各行填 `capacity` 和已占用的 `running`。省略门市或种类表示所有。结果按 `accepted` 和 `backlog` 分列。
- `plan-window` 的岗位带 `skills`、`stores`、`devices`、`shifts` 和 `breaks`。一个工作项需完整放入同一可用时段。某项任务等候特定资质或机器时，其他可用岗位应从后续任务递补。已得的等待时长不因尝试分派清零。
- 共享设备用 `device` 约束，互斥作业用同一 `group`。前置输入写在 `previous`。开启 `inherit` 时，紧急任务的前置工作沿依赖链获得同样的优先级，保障输入尽早可用。
- `changes` 可登记暂停、恢复、调级、取消、岗位离开和设备停机。 `compare-staff` 比较若干套供应能力，先看未排作业数，再看错过截止、工时成本与最长等待。
- 计划内的 `seconds` 为操作时长，机器耗时 `elapsed_us` 来自本机执行记录。两者用途不同。 `station-load` 汇总时段占用，`service-level` 对照承诺时限，`machine-time` 给下班推荐任务时长。

## 执行合同

并行作业包以 `jobs` 给出作业，以 `workers` 指定可以使用的本机工作台。固定工位 `station` 从 1 编号，与岗位编号一一对应。机器 `machines` 可以另行控制是否上线及最大并行数。运行完毕按输入顺序核对 `jobs`，实际发出和完成顺序分别在 `dispatched` 和 `completed`。

`payload` 与同名柜台作业的输入一致。`links` 可以用 `previous.net` 取上步金额、`previous.lines.0.sku` 取第一行货号、`owner.clerk` 取制单人。作用域为单次工作项。无人班未设置的员工字段留空。同批次作业号唯一，允许多个作业汇入同一回执。静默作业 `quiet` 只省略手续回单，后台失败和诊断信息仍要入册。

常用的种类包括 charge、member-offer、voucher-list、paper、form、stock-post、stock-sheet、shelf-count、shelf-day、count-sheet、branch-day、stock-join、device-tray、barcodes、shelf-labels、weigh、wave、forecast、allocate 和 club-shift。可通过 `result_key` 选择向后续工作移交的字段。

## 接单口

`port-log` 记录接单状态， `port-report` 合并多台接单口的历史。接单口号码由槽位和登记轮次组成。设备格式 1 仍使用短号，接收端以原单归属校对。旧回执即使迟到，也不能记到新一轮占用同槽的任务。

| 动作 | 含义 |
| --- | --- |
| reserve、send | 占用接单槽并送往岗位 |
| wait、notify | 登记等待和接到就绪通知，允许先收到通知再登记等待 |
| complete | 完成，状态 0 为成功，result 由业务类型解释 |
| stop | 确认取消，保留撤销状态直到返还 |
| acquire、release | 临时借用及归还，完成后最后一个持有人返还槽位 |
| post、inspect | 完成登记、查询当前单据 |
| reassign、renew | 换班转交、延长预留 |
| sweep、rewind | 回收逾期标记及失败后补发 |

## 回执交接与旧报表

`relay-day` 用门店日记账与清算账分别提交。默认两本账只保存在本次作业中，可分别传入 `journal` 和 `clearing` 路径继续使用门店自己的 SQLite 文件。事件按登记录入次序执行。

1. listen 以门店和 route 登记目标柜台。相同名称的路线允许在不同门店使用。
2. batch 据运行结果的 exports 生成单据，record 也可直接录入。adjust 可追加带正负方向的订正，phase 为 void 时按累计值填反向金额和数量。
3. dispatch 发送，deposit 清算入账，confirm 回执确认。transfer 合并三个动作。柜台断开后通过 resend 补传。清算端按设备、单号和修订识别同一条账务，发送尝试次数只用于交接统计。
4. 较新的修订先到时，金额仍按各版本增量汇总，当前状态以最高修订为准。collect 按目标柜台领取通知。snapshot 保存该时点的两账勾稽结果。更正已收单据用 propose 和 approve，流水保留更正依据。
5. `tape-board` 从清算账导出 LX 纸带，`tape-read` 核对定宽行数、卷号和总额，`tape-check` 与原始回单勾兑。LX 的 1 表示接收，0 为等待；本机回执中 0 表示成功。金额为有符号整分，数量为千分件，文本默认 GBK。
