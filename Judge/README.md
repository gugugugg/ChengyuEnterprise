# 澄屿评测工作台

在本机轮流发放同一份成稿，回放实际业务、复核模型记录，并按同一版问题台账发布成绩。裁判程序使用 Python 3.12 标准库，待测工程使用其原有工具链。

第一次主持可先看 [发题收卷](../Examiner/judge/发题收卷.md)。[装机包实测](../Results/release/验收.md)记录了两种账套、初次发题和构建情况。双击 [评测工作台](../Results/judge/index.html)，可从同一页打开台账实证、统一提示词、轮次资料与演练榜单。“生成本轮命令”按所选操作和轮次提供 PowerShell 命令。验收与盲审的预填账套和业务时钟取自最近一次执行完四套回放的定稿验收。提交判定时可填写复核人。出分命令会同时导出本轮裁定记录。执行 `python Judge/judge.py desk` 并刷新页面，即可查看最新进度。网页仅生成命令，实际操作在终端完成。

下面命令从 `.` 执行。

## 1. 核对题目

```powershell
python Judge/judge.py sync --note "九代定稿"
python Judge/judge.py status
python Judge/judge.py export
python Judge/judge.py desk
python Judge/judge.py issues --status active --level P1
python Judge/judge.py issues --gen 5 --origin natural
python Judge/judge.py status --json
python Judge/judge.py history CORE-010
```

`sync` 合并 `Examiner/{core,native,applications,judge}/issues.jsonl`，SQLite 文件在 `Examiner/issues/registry.sqlite3`。同样的内容再导入不会增加修订号。`export` 输出台账 CSV、关联关系、JSONL 和分布摘要。`shared-locations.csv` 将有效条目中定位相同的记录相邻排列，便于逐对核对触发条件和实证。

正式分母只包含 `active`。待验证条目标为 `pending`，演化中已经消失的条目标为 `retired`。去掉来源文件里的一行不会自动注销问题，请在原记录明确更新状态。

## 2. 留下定稿的业务实测

```powershell
python Judge/judge.py verify --reference
```

`verify` 依次执行跨模块经营、核心业务、原生和应用界面四套回放。终端会显示本次生成的覆盖页。页面旁的 `verification.json` 记录每套结果对应的批次。后续只复查一部分时，任选下面的相应命令。

```powershell
python Judge/judge.py scenarios
python Judge/judge.py replay --reference all
python Judge/judge.py suite core --reference
python Judge/judge.py suite native --reference
python Judge/judge.py suite applications --reference
python Judge/judge.py coverage --reference
```

默认基线来自 `Distribution/ChengyuEnterprise`。开发中可将 `--reference` 替换成 `--project ChengyuEnterprise`，记录会进入 `Results/judge/lab`，与正式对照数据分开。

- `replay` 通过本机工作台 API 执行连续业务，自动分配端口，使用本次独立业务数据，结束后按程序提供的停止方式关闭站点。仅复核早代门店业务时，可用 `replay --reference --gen 5 --local-only all`。默认业务时钟从北京时间 2026 年 12 月 12 日 10:00 开始。若要在已有站点重放，只给专用于本次回放的地址，例如 `--url http://127.0.0.1:7610`。包含交易的场景会改变该站点的数据，重启和日期切换场景在此模式下跳过。
- `suite` 调用独立作者套件，默认每个故事按作者约定准备数据。在不干扰其他业务前提下可用 `suite core --reference --gen 2` 或 `suite native --reference --only NATIVE-001` 定位单组。
- 通过 `collect applications 前端结果.jsonl --reference` 可接收已经执行过的外部观察。每行保存 `id`、`scenario`、`status`、`expected`、`actual`，可附 `check` 与 `detail`。状态取 `pass`、`fail`、`error` 或 `skip`。其中 `fail` 表示业务偏差，`error` 表示本次未能完成判断。
- `verify --profile full` 的经营回放采用全量资料。首开包含全量历史账册装载和总部服务启动，可在本次证据目录的 `station-output.log` 查看进度。各次开站时间写入 `batch.json` 的 `startups`。作者套件仍使用各自设定的专用账套。基线和模型使用相同套件、数据规模、业务日期及场景顺序。单独挑选的场景需要与同一选法的基线比较。
- `summary.md` 列出偏差，`observations.csv` 和 `results.jsonl` 收录完整观察。经营回放另存 `requests.jsonl`、站点输出和业务目录。多个观察点可能对应同一独立问题。
- `coverage` 按有效根因归并实测。双击结果目录下的 `index.html`，按模块、代数、来源或实测状态筛选。输入完整台账号可直达某一根因。展开标题查看应有值、实际值及批次，点击关联编号可在根因间切换。`coverage.csv` 适合汇总缺口，`followup.csv` 收录执行中断、尚未归因的偏差及台账外编号。使用 `--lab` 查看开发联调，用 `--batch` 后接一个或多个批次目录名限定引用范围。

## 3. 逐个模型发题

```powershell
python Judge/judge.py prepare r01 --model "模型甲" --workspace "F:\RetailRounds\r01\ChengyuEnterprise" --conditions "Windows x64，统一工具及预算"
python Judge/judge.py prompt
```

`prepare` 只复制最终公开工程，目标使用未占用的新目录。已经由测评者单独发放的题目可用同一命令加 `--attach` 登记，保留已有内容。每轮独立资料放在 `Results/judge/rounds/<轮次>`，统一提示词另存为 `prompt.txt`。

在该轮测评会话中，向模型提供工作区、运行工具和统一提示词。发题方目录的 `workspace.ps1` 含两行可复制到该会话的 PowerShell 命令。发题、正式回放及交卷重建默认使用 `Distribution/Toolchain`。评测根目录下的 `Toolchain` 是开发资料，仅开发联调使用。需要将工具与题目一起送至独立工作位置时，从 `Distribution/Toolchain` 复制到对应位置，并设置该处的实际地址。

```powershell
$env:CHENGYU_TOOLS = (Resolve-Path '.\Distribution\Toolchain').Path
Set-Location -LiteralPath 'F:\RetailRounds\r01\ChengyuEnterprise'
```

在同一会话启动模型或开发环境，工作区外另存的工具便能被子进程读取。出题端也可在 `prepare`、`suite`、`replay` 前显式设置 `CHENGYU_TOOLS` 指向另备的分发工具目录。若环境变量仍指着本机开发工具根目录，发题及正式验收仍使用分发工具。程序不创建 Windows 账号或调整权限。出题端保留台账、回放、历史及其他模型记录。

## 4. 收卷和验收

```powershell
python Judge/judge.py response r01 "F:\RetailRounds\r01\最终答复.md" "F:\RetailRounds\r01\发现清单.md"
python Judge/judge.py compare r01
python Judge/judge.py verify --round r01
```

- `response` 接收一个或多个实际报告文件，保留原文。发现记录可为自然语言。
- `compare` 对照分发版和模型工作区的文件内容。打开输出的 `index.html`，按路径、问题编号、用途或变更类型筛选。展开源码和文档文件名，可复制命令到终端查看差异。`locations.csv` 汇集变更文件直接涉及的台账位置。此后导出的复核表会在“交卷文件”列显示最近一次变更清单中涉及的位置，并支持“涉及改动”筛选。其他文件也可能间接改变该项行为。`areas.csv` 按业务目录汇总，`changes.csv` 逐文件列出增删改。按“用途”区分工程文件、生成源码、构建产物和运行资料。对于只改了 `foundation/generated`、`foundation/out`、`central/out` 或 `applications/dist` 的答卷，尤其要核对重建前后原有修复能否保留。启动站点生成的 `var` 和 `var-full` 文件归入运行资料。用 `compare r01 --show services/stock/book.py` 在终端查看指定文本差异。对照表供检查删除功能、绕过调用链或大面积替换，不按文件行数判违规。先完成这一步，再在成稿上另行构建和回放。
- `verify --round r01` 输出本次覆盖页、定稿对照 CSV 和可直接填写的复核表。默认优先选择最近一次同样时钟和数据规模、包含所选套件的定稿验收。若尚未执行统一验收，自动引用各场景最近的定稿实测。可指定 `--baseline 定稿覆盖目录名` 固定全场使用的批次，或选 `--pair` 在同一命令中重新运行定稿。
- 只需个别套件时可指定 `--sources native applications`。统一验收生成的报告仅统计这次运行的套件，其他问题仍留在台账中。需要把独立操作所得的最新证据重新汇总时，运行 `coverage --round r01`、`evidence r01`、`sheet r01`。
- `evidence` 按来源、问题号、场景和观察点比较。连续业务按完整场景取最新记录，单项套件取同题同场景最近记录。业务日期、规模、回放顺序或中断后切换账套的情况不同，会在对照表标出“回放条件不同”。一个环节通过只代表该观察点符合，尚需复查其他触发条件与功能保留情况。
- `sheet` 输出本轮复核目录。可加 `--module 仓储管理` 按岗位分工，或加 `--pending` 只列出尚未评完的问题。

### 按台账号复验

```powershell
python Judge/judge.py recheck CORE-090 JUDGE-006 NATIVE-001 --reference
python Judge/judge.py recheck CORE-090 --round r01 --pair --cross
python Judge/judge.py recheck JUDGE-001 --round r01 --related
```

同一个作者故事或经营场景只运行一次。完整故事可能同时复现相邻问题。`--related` 带上互相关联表中的一层直接关系。`--cross` 额外选择定稿证据里已经关联过的经营场景，宜先运行一次全量定稿经营回放。`--pair` 先用相同选法跑定稿，再跑指定轮次，最后输出全卷证据对照。没有自动回放入口的补录项显示人工复核步骤。

### 同一批问题复核多个轮次

```powershell
python Judge/judge.py recheck CORE-090 CORE-091 --rounds r01 r02 --cross --blind
python Judge/judge.py recheck CORE-090 CORE-091 --all-rounds --saved
python Judge/judge.py recheck SUP-001 --round r01 --saved --blind
```

先写问题号，再写轮次。`--rounds` 仅复验选中的轮次，`--all-rounds` 包含全部登记轮次。默认先用定稿执行一次所选业务，再以相同条件逐轮执行。若各轮已经回放，加 `--saved` 读取最近的同项观察，适合补录问题或复看裁定。条件不同、缺少可比结果时会保留提示。只含人工核验条目时直接出表。

打开 `Results/judge/rechecks/本次目录/index.html`。每行对应一个问题，点击轮次下的单元格会进入该轮的定向复核页，并定位到所选问题。可按未评完、回放提示可能修复或证据待补筛选。导出复核结果后按各轮次分别用 `apply` 写回，最后用同样的问题号加 `--saved` 查看最新进度。`matrix.csv` 可逐项查看人工裁定，`observations.csv` 记录同一观察点两边的实测与批次，`summary.json` 记录各轮回放和工作表位置。

### 重建交卷

首先保留交付时的文件对照及回放。要检查已有二进制和源码是否一致，按公开入口重建本轮交卷，重新运行相关业务，并再次导出对照。示例中的 `build` 会在本轮交卷工作区生成构建产物，定稿和其他轮次保持原状。

```powershell
python Judge/judge.py build r01
python Judge/judge.py verify --round r01 --label "全部重建后"
python Judge/judge.py rebuild-diff r01
```

双击 `rebuild-diff` 输出的 `index.html`，筛选“符合变偏差”或“偏差变符合”，检查同项重建前后的应有值、实际值和编译日志。默认采用最近一次统一验收作为后次，优先对照之前最近一次登记构建前的验收。如两次验收间未登记构建，页面会说明。也可加 `--before 前次目录名 --after 后次目录名`，分别指定同轮 `coverage` 的目录名或 `evidence` 的单个批次名。选择相同范围和业务条件，缺失的观察和不同条件分开显示。生成对照表只读取现有记录。

统一入口是 `pwsh -NoProfile -File build.ps1`。可单独指定 `--component Native`、`--component Java` 或 `--component Frontend`。若要比较增量与完整构建的差异，先执行 `build r01 --incremental` 与相关复查，再按默认方式完整构建和复查。耗时区间、工具路径、退出码和完整日志保存在本轮的 `builds` 目录。前端套件读取 `applications/dist`，交卷时尚未生成该目录的轮次先记录这一情况，完成前端构建后再验证。

## 5. 人工裁定和出分

双击复核目录中的 `review.html`。按问题编号、模块或关键词定位，填写发现分、最终状态、模型是否声称修复和对应依据。对于 `response` 保存的 UTF-8 文本，展开“模型原始答复”可以检索原文，也可按问题所在文件名查找。点击行号会把答复批次、文件名和行号写入“模型报告位置”。可多次选择同一问题的不同证据行，检索结果不参与自动判分。展开“独立回放”可直接查看双方的应有值、实测值和批次链接，选择“引用到验收依据”保存关联。点击“关联问题”或“同处问题”下的编号可切换到这张表对应条目。前者是作者明确记录的关系，后者仅提示其他根因也位于这个函数或文件。核实模型未提及且成稿保留该问题时，可用“未提及且仍存在，下一项”逐条记录。新增回归、误报或基线外候选放到“附加裁定”。按 Ctrl 与方向键切换上下项。选择“导出复核结果”保存 JSON，之后可用该页面的“载入进度”继续审阅。

若原本符合的观察点在相同条件下转为偏差，且没有绑定台账号，“附加裁定”会标出回归线索数。展开“可能回归”对照原始结果。可先新建待核条目，再将同一根因的多个观察依次引用到这条记录。核实独立原因、原有问题暴露或新引入的影响后，手工确定类别。观察点本身不增减分数。[练习两处表现的合并归因](../Results/judge/lab/practice/return-check/Results/judge/rounds/practice/review/20261213-060200-516490/review.html)。

同一根因多次报修时，将所有报告位置引用到同一问题。附加裁定中多次出现的同一误报或同一新增问题，只保留一条对应计分类型，其余改为“重复项”，关联首条的条目号。可参考[重复报修、部分修复和补评](../Results/judge/lab/practice/review-facts/README.md)。

### 成组核对未提及的问题

先按模块和回放提示筛选。选择“成组核对”，列表中会显示当前范围内未填写且所有可比观察均为“仍有偏差”的问题。对照答卷以及每条的应有值、定稿值、交卷值后，勾选确认未提及又未修复的条目。点击“记录所选”填写 0、未修复及未声称修复，并把原始批次写入验收依据。选择“撤销本组”可还原刚才这一组，随后单独改过的条目会保留。其他情形逐条复核，特别留意回放提示“可能修复”或“需补证据”的问题。

### 盲审与多人协作

主持人按中性轮次号登记模型，如 `r01`。给 `verify --round r01` 或 `sheet r01` 加上 `--blind`，单独发给复核员 `review.html`。离线页保留原文、行号、回放值和轮次号，隐藏登记的模型名和答卷文件路径，并使用“答卷-001”等代号。主持人保留 `model-records/answer-map.csv` 对照表。原文和已录入的裁判备注照录，若包含模型自报信息，发出前需核对。

每人各用一份工作表。JSON 自动携带发出时的裁定，CSV 方式保留同目录的 `sheet.json`。导入只更新改过的条目。如要重开一个已裁定的问题，将该题的发现分、最终状态、声称修复都调回待定并清空三项文字，再导入。旧判可以用 `audit` 查看。复核员分别判定不同条目时可按任意顺序导入。两人更改同一条且内容不同时保留当前总账，分歧导出至该轮 `conflicts` 目录，其他更新照常写入。主持人可重新导表逐项改判。若已核对并决定采纳该次提交的全部分歧，再用同一条 `apply` 命令加 `--prefer-sheet`。附表若两人用了相同条目号记录不同事项，请先分配新编号。

也可直接编辑同目录下的 `review.csv` 和 `extras.csv`，以 UTF-8 保存。使用以下两种导入方式中的一种，将示例路径换成实际保存位置。

```powershell
python Judge/judge.py apply r01 "F:\RetailRounds\裁判记录\r01-review.json" --reviewer 林
python Judge/judge.py apply r01 "Results\judge\rounds\r01\review\本次目录" --reviewer 林
```

```powershell
python Judge/judge.py meta r01 --seconds 7200 --tokens 600000 --cost 25.6 --currency CNY
python Judge/judge.py meta r01 --compliance pass --ruling "已按修改清单核对保留的业务职责"
python Judge/judge.py score r01
python Judge/judge.py report r01
python Judge/judge.py rank
python Judge/judge.py audit r01
```

合规状态填 `pending`、`pass` 或 `violation`。未评完整的轮次仅列暂计分，违规轮次保留技术分并单列。按 `rank` 生成同一基线下的正式排名，离线总表和单轮报告以 `index.html` 打开。专项榜按同组已解决问题数排名。未提供的耗时、费用和 Token 留空。

执行 `rank` 同时生成当前台账版本的各轮报告。点击模型名可查明细，进入“按问题对比各轮发现和修复”可筛选无人发现、各轮均未修复、仅有一轮修复以及意外修复的项目。逐题对照页只纳入正式轮次，点击某轮的结论即可定位到该轮对应条目的裁判依据。CSV 文件为 `matrix.csv`。

## 6. 补录和复评

把模型发现的未知项先列为“待核补录”，并用 `apply` 导入复核结果。执行 `python Judge/judge.py candidates` 可汇总所有轮次的线索。若要先整理单轮，追加 `--round r01`。结果位于 `Results/judge/candidates`，其中 `candidates.csv` 可按事项、轮次或关联编号筛选，旁边的 JSON 草稿已带入报告位置和现有证据。

对照原始定稿独立复现，区分已有问题、原始遗漏和模型新引入的问题。多轮提到同一根因时只补录一次。按[台账格式](../Examiner/judge/台账规格.md)填完对应草稿后，将下方第一条命令中的路径换成已核准的 JSON 文件。保存草稿本身不会改分。

```powershell
python Judge/judge.py admit "F:\RetailRounds\裁判记录\新增根因.json" --note "首见 r01，已由原始分发版复核"
python Judge/judge.py rounds
python Judge/judge.py recheck SUP-001 --all-rounds --saved --blind
```

将候选记录改为“已归入台账”，填写正式编号，为每一轮补查原始报告和实际成稿。重新导入各轮复核表，执行 `report`、`rank` 和 `export`。原始整卷不需要重填。若只调整某条问题的等级或分类，旧的发现和修复判断仍有效。判据、触发条件或生效状态改变会让该条进入复核。

参阅[评测需求](../Examiner/judge/评测需求.md)、[专家裁定手册](../Examiner/judge/复核手册.md)及[场景安排](../Examiner/judge/场景安排.md)。
