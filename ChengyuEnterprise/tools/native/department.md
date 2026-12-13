# 联营柜日结

联营柜台按柜号汇总商品销售，门店总台核对扣点，结算岗据此编制付款与留存返还清单。青禾路午茶档的示例从经营周报选取 2026 年 12 月 11 日 CN01 的销售，餐饮和文创两柜组的净销售合计 126.66 元。

```powershell
python -m tools.native counter-turnover --sample -o data/作业/联营原始表.json
python -m tools.native counter-turnover data/作业/联营原始表.json --pick totals
python -m tools.native counter-guide --demo --pick contracts
python -m integrations.legacy.operator department --demo -o data/交接/CN01
python -m integrations.legacy.operator --read data/交接/CN01/联营日报.dps --pick rows
```

## 组单

`counter-turnover` 输入 business_day、store 和 rows。日期使用营业日，柜号可用中文。每一行的 code 为柜号，sales、refunds、cost 分别为销售、退款和净成本，tickets 为销售票数。金额用分，退款用正数。

- commission_bp 以净销售为基数计算销售扣点。
- hold_bp 对扣点后的应付款计提留存款。
- 净销售、毛利和应付款分别见 net、margin、payable。日报按同柜同扣点和留存参数合并后计费。另有补收和最低月租的部分使用清算表。
- 文件按柜组原顺序写出。相同柜号的不同合同分段单独列出。柜名最多占 32 个 GB18030 字节，门店号最多占 16 个字节。

## 合同和付款

`counter-guide` 可传 region 或 contract，核对门店常用合同及各列格式。`counter-calendar` 的 agreements 按柜号指定合同，未指定时使用门店常用档。交接包里的《柜组营业》与定宽日报逐行核对，《合同清单》另列最低收费差额和实际付款日。

| 合同 | 扣点 | 留存 | 常规付款 | 留存返还 |
| --- | --- | --- | --- | --- |
| F01 餐饮联营 | 15% | 10% | 7 天 | 30 天 |
| C02 文创专柜 | 11% | 5% | 7 天 | 21 天 |
| D20 百货寄售 | 13.5% | 8% | 15 天 | 30 天 |
| B12 品牌服饰 | 17.5% | 3% | 10 天 | 45 天 |
| L71 生活服务 | 8% | 0 | 3 天 | 无 |
| R10 场地短租 | 0 | 0 | 1 天 | 无 |

付款和留存以单据营业日为起点，按自然日计算，遇银行休息日顺延。D20 当天有正销售时最低扣费 1 元。

## 交换文件

`.dps` 文件按 GB18030 编码。每行 180 字节，另带 CRLF。首行 HD 指定门店、日期、版本和柜组数。DT 为明细，第一笔序号为 1。最后一行 ZZ 按分汇总。接收可使用 `counter-import` 提交含 text 的 JSON，也可使用岗位交接工具的 `--read` 直接打开文件。文本中的尾部空格是定长记录的一部分。

报名表或自有收银程序可使用以下 Python 入口。

```python
from integrations.legacy.depstore import turnover, read_turnover

document = turnover(
    [{"code": "茶饮", "sales": 15200, "refunds": 1600, "cost": 6100,
      "tickets": 3, "commission_bp": 1500, "hold_bp": 1000}],
    "2026-12-12", "CN01",
)
received = read_turnover(document["text"])
print(received["totals"]["payable"])
```

上例可清算 104.04 元。跨程序交接前以 `document["text"].encode(document["encoding"])` 写入二进制文件，保留固定字节数和行尾。
## 工作台与结款

`edition` 可选 classic 和 current，分别对应独立收款机和总台程序。两个版本使用相同的计费约定，先按净销计算佣金，再按剩余货款计算留存。两项分别四舍五入到分，负数按绝对值四舍五入后还原符号。

专柜使用[独立工作台](../../integrations/legacy/depstore/README.md)对账，月末按[商户结款工作簿](merchant.md)办理往来核销和保证金返还。
