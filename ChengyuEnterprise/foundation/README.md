# 收款与营运基础库

柜台和营业部共享 Win64 计价库及门店工作表。在项目根目录用 Python 3 执行入口。现场人员需要的换价、交班、验收、领签和日报示例见[门店现场作业](../tools/native/README.md)。

## 装机和试算

```powershell
python foundation/build.py
python -m foundation.bridge price-line 4800 1000 1500
python -m foundation.bridge barcode 690712345004
python -m tools.native post-shift tools/native/examples/morning.json
```

第一张收银行的单价为 48.00 元，数量一件，折让率 15%。顾客实付 40.80 元，优惠 7.20 元。下一条命令补齐商品码末位，结果为 6907123450047。最后一条用早班工作表试办挂单、恢复、收款和交班。

`build.py` 使用 MinGW-w64 x64 的 gcc、g++、gfortran 和 ar。配套编译器为 15.2。入口从 PATH 找命令，也可把 `CY_GCC_HOME` 指向编译器前缀或其 bin 目录。`CY_JOBS` 选并行编译任务数。输出均在 `foundation/out`。

- 日常编译使用已有的柜台权益表。维护过会员等级表或 Lua 规则后，执行 `python foundation/build.py --rules` 更新。
- 装机编译可用 `python foundation/build.py --rebuild --rules`。规则编制程序使用 Python 2.7.18，从 `CY_PYTHON27` 所指的解释器、`CHENGYU_TOOLS` 或 `CY_TOOLCHAIN` 下的 `python27/python.exe`、项目旁的 `Toolchain/python27/python.exe`、PATH 中的 python2 依次查找。
- 编译阶段用到的 Lua 5.1.5 和 TinyXML 2.6.2 源码随库提供，见[组件说明](vendor/NOTICE.md)。门店营业程序直接使用编好的库。
- 如需单独设置联营柜工作站，使用[独立工作台](../integrations/legacy/depstore/README.md)的安装入口。总台使用已发放的 DPStore 计费库、柜组合同和地区表。

收款进程首次调用时将 `out/chengyu.dll` 装入本进程的临时目录。营业中的柜台继续使用当班已装入的程序，新开的进程使用当时的库。进程正常结束后释放临时映像。需要单独指定 DLL 时可在启动前设置 `CY_NATIVE_LIB`。

## 应用接口

```python
from foundation.bridge import basket
from foundation.summary import rollup
from integrations.legacy.depstore import turnover, read_turnover

ticket = basket([{"unit_price": 4800, "qty_milli": 1000, "discount_bp": 1500}])
counters = rollup([{
    "code": "烘焙", "sales": ticket["net"], "refunds": 0, "cost": 2400,
    "quantity": 1000, "tickets": 1,
}])
record = turnover(
    [{**row, "commission_bp": 800, "hold_bp": 100} for row in counters],
    "2026-12-17", "CN01", edition="current",
)
posted = read_turnover(record["text"])
print(posted["totals"])
```

日结记录的销售额和退款额分栏填正数，金额按分，数量按千分件，扣率按基点。`classic` 用于早期独立柜组，`current` 用于现行营业台。日报每行 180 字节，使用 GB18030 文字和 CRLF 换行。可以在[联营柜日结](../tools/native/department.md)查看合同、扣点和交接格式。

| 目录 | 工作 | 常用 Python 入口 |
| --- | --- | --- |
| runtime、register | 状态码、条码、称重、柜台计价、收款找零 | bridge、counter、drawer |
| supply | 备货、采购、到货验收、运费分摊 | forecast、sourcing、receiving、freight |
| accounts | 退货、佣金、往来、结账 | returns、commission、books、end_of_day |
| loyalty、rules | 会员权益、活动册、折让 | member、campaign_xml、campaigns、club_counter |
| terminal | 钱票排印、门店同步、计量键、条纹 | devices、branch_sync、symbol |
| dispatch | 预约与轮候、作业池、交接账本 | dispatching、job_pool、station_port、overnight |
| exchange | 报价、地区日历、外币收付 | forex、timebook、foreign_tender、fx_reports |
| reports | 营业统计、联营日报、商户应付、柜组接续 | summary、report_book、disbursement、apportion |

C 接口在 `include/cy`。`abi.py` 以 ctypes 对应固定宽度整数和记录布局，`RegisterError.code` 保留设备回报码。按模块编译 C89、C99、C11、C++98、C++11 与 C++17。供货和备用金程序采用固定格式 Fortran，柜台比例换算在 `runtime/ratio.S`。门店手持机接收库在 [hdt](../integrations/legacy/hdt/README.md) 归档，机台协议由[交接窗口](../integrations/legacy/README.md)统一收发。
