# DPStore 独立联营工作台

区域商场和临时柜组可单独安装日结、收表与合同查询程序。总部保留[门店工作簿](../../../tools/native/department.md)和[资金结款单](../../../tools/native/merchant.md)。工作台接收同一份固定栏位的日报。

## 开设一台工作站

从公司系统根目录执行以下命令。安装目录默认在 `foundation/out/depstore/station`，可用 `--station` 单独指定。使用配套 MinGW-w64 GCC 15.2 和 Python 3。`--install` 在本机编制九个独立程序。

```powershell
python foundation/build.py
python -m integrations.legacy.depstore.station --install
python -m integrations.legacy.depstore.station --demo -o data/联营工作站/午班 --pick checks
python -m integrations.legacy.depstore.station --receive data/联营工作站/午班 --pick ready
```

用 `--input integrations/legacy/depstore/profiles/tea-shift.json` 替换 `--demo` 即可指定单据。样例的两柜净销 126.66 元，工作台独立读取日报、试算扣款及核对付款日。`checks` 下的 tape、payable、calendar 各有两个柜组的核对结果。主管在 `workbooks` 查看每台程序的原始回单，出纳用 `--receive` 打开门店交来的日报目录，按营业日汇总。

`areas` 填区域或门店。`agreements` 用柜号查合同。`notices` 中 change_bp 为扣点增减值，负值下调。`rent` 中 sales 按分填写每日销售清单，rent_bp 为营业额提成租金基点。工作台统一处理中文、元分换算和调价通知的字节格式。

## 独立程序

在本目录运行 `python kit.py` 列出客户端及安装组合。命令接受程序名或安装组合，`--out` 选择工作站目录。各客户端可分别接入其他收款程序。标准输入按制表符分栏，一行一笔，标准输出的第一行是字段名。

| 程序 | 终端输入 |
| --- | --- |
| dpbill | 柜号、销售分、退款分、成本分、扣点、留存基点、票数 |
| dpscan | 原始 GB18030 文字的 180 字节定宽日报，保留首行和合计 |
| dpcontract | 命令行可加一个合同号，如 C02 |
| dpregion | 命令行可加区域名或门店号 |
| dpday | 门店、销售分、退款分，按门店档中的常用扣点结算 |
| dpcalendar | 流水号、合同号、营业日，日期用 YYYY-MM-DD |
| dpchange | 柜号、销售分、原扣点、变化基点。变化值以有符号单字节的十六进制传输，例如 E7 下调 25 基点 |
| dprent | 柜号、租金基点、第一日销售元、第二日销售元等。当月租金按总销售额乘费率，四舍五入到分 |
| dplist | 在日报目录运行，按文件名列出 .dps 页数与完整性 |

```powershell
Set-Location integrations/legacy/depstore
python kit.py exchange controller charges --out ../../../foundation/out/depstore/front
python kit.py offices --out ../../../foundation/out/depstore/region
python kit.py calendar --out ../../../foundation/out/depstore/cash
python bulletin.py --terms
```

`controller` 为门店汇总，`calendar` 为出纳，`offices` 为区域档。商品维护台用 `bulletin.py --terms` 发放扣点通知程序和合同工作表。批量租金表可用 `kit.py dprent --speed` 编制。

## 营业档案

- `lib/libdpbill.a` 是配套的联营计费库。`archive.py --out 目录` 用本目录的源程序重编联营库，需要改用其他计费库时以 `kit.py dpbill --library 文件名` 指定。
- `published` 是工作台的在用档案，包含地区、合同、日报栏位和表头。柜组合同由商品部在 `profiles/contracts.csv` 填写。`metadata.py --table contracts --out 目录` 单独编制合同表，`--table regions` 编制地区表，装机时 `kit.py dpcontract --published 目录` 指向选定的表。
- `metadata.py --table columns --table headings` 用报表字典编制日报格式和中文标题。工作台按关系表中的栏号和对齐方式排印。装机人员可用 `kit.py headings` 同步。
- `profiles` 下的门店、公共假期和营业时段用于装机。营业时间按门店当地时间。约定还款日和返还日遇非营业日顺延。
