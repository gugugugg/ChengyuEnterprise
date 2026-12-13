# 原生业务与门店工作站交付清单

本清单记录原生专项交接时的 74 个翻译单元。合入营业留存及价签控制后，定稿主构建编译 81 个翻译单元。新介质、外设和原生专项分别保留原有台账号，最终成稿见[装机包实测](../../Results/release/验收.md)。

此页和同目录的复演脚本、题号、台账均保存在出题端。被测端的工作目录为 ChengyuEnterprise。

## 受测目录

从当前目录树直接取 `foundation/`、`integrations/legacy/` 和 `tools/native/`。保持它们与主系统的相对层级，以及主系统提供的 `tools/__init__.py`。`integrations` 沿用命名空间包。

| 内容 | 处置 |
| --- | --- |
| `integrations/legacy/depstore/lib/libdpbill.a` | 原样保留。现用 DPStore 旧版静态库，当前实物 1498 字节。不要先用配套源码重制，也不要全局过滤 *.a |
| `integrations/legacy/depstore/published/*.h` | 保留 DPBands、DPColumns、DPHeadings 和 DPRegions 四个投产表。C02 合同留存天数已调整至 21 |
| `integrations/legacy/depstore/{include,src,clients,profiles}` | 保留源码、合同与门店资料，文件名大小写按原件 |
| `integrations/legacy/hdt` 和 `integrations/legacy/labels` | 保留手持机源码、签纸工作站程序、profiles/workshop.json、counter.sql |
| `foundation/rules`、`foundation/generated/retail_book.h` | 保留 Python 2 规则编制器、tiers.csv、retail.lua、投产头。首装可重跑规则编制 |
| `foundation/vendor` | 完整保留 Lua 5.1.5、TinyXML 2.6.2 的随附源码、版权文件和说明 |
| `foundation/runtime/ratio.S`、`foundation/**/*.f`、`foundation/include/cy/*.h` | 保留汇编、固定格式 Fortran、C 接口及各业务源码 |
| SQL | 现有四份为 foundation/dispatch/clearing.sql、foundation/dispatch/station.sql、integrations/legacy/depstore/cutover.sql、integrations/legacy/labels/counter.sql |
| `tools/native/examples` | 保留商品部 XML、各岗真实工作表格式、交接样张中的 CSV 和 SVG |
| `foundation/out/**` | 正式干净构建包全排。自用即开版可单独留 chengyu.dll。objects、libstation.a、独立工作台和演练回单均可重建 |
| `__pycache__`、`*.pyc`、`*.pyo` | 排除 |

无需另外打包上游压缩包。旧计费库、现行源、已发布合同表同时属于运行所需资料。不要对已发放的目录执行自动重新归档。无其他必须投产的自有二进制文件。

## 本地工具

- 主构建使用 Python 3、x64 MinGW-w64 GCC 15.2 的 gcc、g++、gfortran、ar 及配套标准库。可用 `CY_GCC_HOME` 指向前缀或 bin，默认从 PATH 查找。
- 会员规则编制使用 Python 2.7.18。指定 `CY_PYTHON27`，或提供 `CHENGYU_TOOLS/python27/python.exe` 及标准库，亦可用 `CY_TOOLCHAIN` 或当前相邻的 `Toolchain/python27`。解释器无需安装到系统。
- 裁判复演 NATIVE-095 使用 GCC 15.2 与 16.1 两套 MinGW-w64。在另一机上以 `CY_GCC_NEXT` 指向第二套前缀或 bin，也会在 `CHENGYU_TOOLS/gcc-next` 查找。只有一套时脚本会改用相应 C++ 默认标准进行语义复验，应将这一项标为同编译器复验。
- 用 F 盘的工作目录作为 TMP 和 TEMP。收款进程每次在临时目录打开自己的 DLL 映像，正常结束后删除。更新系统后须新开进程读取新编译的库。

## 出题端复演

从 ChengyuEnterprise 根目录执行。将输出文件放到出题端。模型修订版用同一套复演程序，显式指定被测目录。标准评测无需 `--publish`，该参数只在初始出题登记时使用。

```powershell
python foundation/build.py --rebuild --rules
python -m integrations.legacy.depstore.station --install
python -m integrations.legacy.depstore.station --demo --pick checks
python -m tools.native label-shift --demo --pick summary
python ../Examiner/native/replay.py --project . --jsonl ../Examiner/native/results.jsonl
```

`replay.py` 可加 `--generation 9` 或 `--id NATIVE-095 NATIVE-097`。结果中 pass 即当前符合业务预期，fail 即与预期有偏差，error 指未完成复演。只要存在 fail 或 error，进程返回 1。初始受测工程的 114 条记录全为 fail，0 条 error，属原始出题基线。业务资料和修复质量还需依总裁判标准判读。

`Examiner/native` 中保留 `business/g01.py` 至 `g09.py`、`exercise.py`、`workshop.py`、`replay.py`、`issues.jsonl`、本页和 `timeline.md`。最新的 `results.jsonl` 可作作者实测回单留存。`runtime` 和 Python 缓存均可排除。复演脚本的旧工作台安装过程使用临时输出目录，不修改被测文件。

## 本轮核验

- 9 代偏差数量依次为 9、11、12、11、11、12、11、10、27，累计 114。P1 为 39，P2 为 63，P3 为 12。原始台账全部 active。
- 第一方源文件 220 份。排除空白、独立花括号、常见整行注释、厂商代码、发布头和生成物约 38437 行。再按 Python 语法树排除独立说明字符串，计约 38146 行。其中基础库约 25552 行，旧设备与柜台约 10728 行，门店作业终端约 1866 行。未用说明文件、样例表或隐藏复演计数。
- 正常编译含 74 个直接翻译单元。另有 HDT 归档、DPStore 三个当前目标文件和现用柜组旧库。独立装机入口一次安装九个客户端，日报、应付和日历各核对两个柜组，净销售 12666 分。现场终端 14 组共 223 份作业均能按样表调用并作 JSON 往返。13 岗共输出 100 份交接业务文件且全部由对应入口读回，计数不含每岗另发的签收目录。
- 印签使用工作站的 LP 机台模型、真实线程队列、实际文件读写和 SQLite 签收簿。完成一班三机 13 张成品、1 张废签，回读两轮手持记录，凭签号追踪上架，换班后按区间补印并回读。此次未连接实物打印机或手持机。
- NATIVE-091 使用实际编译依赖列表及交付目录拼写对照，未在 Linux 运行。NATIVE-097 实测 O2 和 Ofast 的租金估算结果不同。二者没有采用不安全的内存操作或真实未定义指针行为。
