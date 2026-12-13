"""门店后台作业。从前台业务核对制表结果、下载内容与交接。"""

from __future__ import annotations

import base64
import csv
import io
from datetime import date, timedelta

from .customer import new_member
from .fulfillment import finish_task
from .scenarios import DEFAULT, FIRST, OPERATOR, WEIGHED, Visit, case, line
from .supply import HUB, KEEPER, purchase


def report(v, kind, title, *, store=DEFAULT, name=None, **params):
    task = v.post("tasks", store_id=store, kind=kind, operator=OPERATOR,
                  output_name=name or title, params=params)
    result = finish_task(v, task)
    v.equal(title + "处理完成", result["status"], "done", detail=result.get("error") or "")
    key = result["result"]["document_id"]
    metadata = v.get("work/documents/" + key, store_id=store)
    v.equal(title + "回执对应申请人所在门店和作业",
            [metadata["store_id"], metadata["task"]], [store, task["id"]])
    return result["result"]


def download(v, result, store=DEFAULT):
    payload = v.get("work/documents/" + result["document_id"] + "/download", store_id=store)
    text = base64.b64decode(payload["content"]).decode("utf-8-sig")
    return list(csv.DictReader(io.StringIO(text)))


@case("cashier-report", "生成当班流水和门店快报，核对刚退回的一件商品", 6, "reports")
def cashier_report(v: Visit):
    day = v.get("status", store_id=DEFAULT)["business_date"]
    before = v.get("finance/preview", store_id=DEFAULT, period="day", date=day)
    v.start()
    ticket = v.pay([line(FIRST, 2000), line(WEIGHED, 750)], method="cash")
    refund = v.refund(ticket, [line(FIRST)], method="original")
    v.finish()
    record = report(v, "order_export", "收银交接流水", date=day, operator=OPERATOR)
    rows = download(v, record)
    entry = next(row for row in rows if row["单据"] == ticket["id"])
    remain = ticket["net"] - refund["amount"]
    v.equal("交班流水按原单列实收、退款和实销", [int(entry[k]) for k in ("实收", "已退", "实销")],
            [ticket["net"], refund["amount"], remain])
    summary = report(v, "store_summary", "门店营业快报", branch=DEFAULT, date=day)
    v.equal("快报应将退款冲减当日净额", summary["net"] - before["net"], remain)
    v.equal("增加一次成交", summary["tickets"] - before["tickets"], 1)


@case("member-report", "导出一名储值会员的充值、消费和部分退货流水", 6, "reports")
def member_report(v: Visit):
    member = new_member(v, "苏知晓", "15500005942")
    key = member["id"]
    v.start()
    v.post(f"members/{key}/topup", amount=15_000, method="card")
    ticket = v.pay([line(FIRST, 2000)], method="balance", member_id=key)
    refund = v.refund(ticket, [line(FIRST)], method="original")
    v.finish()
    receipt = report(v, "credit_report", "会员储值记录", member_id=key)
    rows = download(v, receipt)
    v.equal("下载仅含指定会员", sorted({row["会员号"] for row in rows}), [key])
    v.equal("三笔变动没有吞掉逆向记录", sorted(int(row["变动"]) for row in rows),
            sorted([15_000, -ticket["net"], refund["amount"]]))
    expected = 15_000 - ticket["net"] + refund["amount"]
    v.equal("汇总和会员账面余额一致",
            [receipt["movement"], v.get(f"members/{key}")["balance"]], [expected, expected])


@case("receiving-report", "对照两次采购收货记录与供应商催货清册", 6, "reports")
def receiving_report(v: Visit):
    po = purchase(v, [line(FIRST, 5000, cost=810)])
    url = "purchases/" + po["id"] + "/receive"
    first = v.post(url, operator=KEEPER, lines=[line(FIRST, 3000)])

    def wait_list(stage):
        sent = report(v, "vendor_daily", stage + "催货表", warehouse_id=HUB,
                      supplier_id=po["supplier_id"], operator=KEEPER)
        return [row["状态"] for row in download(v, sent) if row["订货单"] == po["id"]]

    v.equal("首批到货后仍在催货表", wait_list("首批"), ["partial"])
    second = v.post(url, operator=KEEPER)
    v.equal("收齐后催货表移除该采购单", wait_list("收齐"), [])
    receipt = report(v, "bulk_receipt", "当日采购验收单", warehouse_id=HUB)
    rows = [row for row in download(v, receipt) if row["采购单"] == po["id"]]
    v.equal("验收记录可追溯到两份独立收货单", sorted(row["验收单"] for row in rows),
            sorted([first["note_id"], second["note_id"]]))
    v.equal("两车货值等于原采购单", sum(int(row["合格货值"]) for row in rows), po["total"])


@case("price-publication", "调整春节陈列价，核对新旧价签表并发布至门店", 6, "reports")
def price_publication(v: Visit):
    name = "年货陈列台签价"
    chosen = ["P000010", "P000014", "P000015"]
    store, sale = "CN02", chosen[1]
    old = report(v, "price_list", "调价前价目表", store=store, name=name, skus=chosen)
    first = {row["货号"]: int(row["售价"]) for row in download(v, old, store)}
    v.equal("只导出活动选品", sorted(first), sorted(chosen))
    next_price = first[sale] * 9 // 10
    v.post(f"products/{sale}/price", store_id=store, price=next_price, reason="年货促销")
    new = report(v, "price_list", "调价后价目表", store=store, name=name, skus=chosen)
    changes = v.post("work/documents/compare", store_id=store, before=old["document_id"],
                     after=new["document_id"], keys=["sku"])
    v.equal("同名报表更新一个版本", new["version"], old["version"] + 1)
    v.equal("版本差异只有这次改动的售价", changes["amended"],
            [{"position": [sale], "changes": [{"field": "price", "from": first[sale], "to": next_price}]}])
    v.post("work/documents/" + new["document_id"] + "/publish", store_id=store, operator=OPERATOR)
    available = v.get("work/shelf", store_id=store, name=name)["items"]
    v.equal("门店负责人领取最新一期", [row["document"] for row in available], [new["document_id"]])
    v.equal("新价表对应柜台成交价", v.price([line(sale)], store=store)["gross"], next_price)


@case("branch-calendar", "门店设置临时停业、周末补班和工作日催货计划", 6, "scheduling")
def branch_calendar(v: Visit):
    store = "CN02"
    today = date.fromisoformat(v.get("status", store_id=store)["business_date"])
    monday = today + timedelta(days=7 - today.weekday())
    closed = monday + timedelta(days=1)
    extra = monday + timedelta(days=5)
    v.post("work/calendar", store_id=store, date=closed.isoformat(), working=0, title="货架更换")
    v.post("work/calendar", store_id=store, date=extra.isoformat(), working=1, title="周末盘点")
    pattern = dict(kind="vendor_daily", begin_date=monday.isoformat(), first_at="08:45",
                   repeat_mode="business", count=5)

    def days(branch):
        preview = v.post("work/schedules/preview", store_id=branch, **pattern)
        return [row["local"][:10] for row in preview["items"]]

    def dates(offsets):
        return [(monday + timedelta(days=offset)).isoformat() for offset in offsets]

    v.equal("催货清单在营业日出表，停业日跳过，补班日照常", days(store), dates([0, 2, 3, 4, 5]))
    v.equal("其他门店沿用普通工作周", days(DEFAULT), dates([0, 1, 2, 3, 4]))


@case("close-calendar", "财务预览隔周核账与月末结账时间", 6, "scheduling")
def close_calendar(v: Visit):
    today = date.fromisoformat(v.get("status")["business_date"])
    monday = today + timedelta(days=7 - today.weekday())
    periods = v.post("work/schedules/preview", kind="ledger_extract", repeat_mode="week",
                     begin_date=monday.isoformat(), first_at="16:00", repeat_value=2, weekdays=[1], count=3)
    v.equal("双周周一核账应隔十四天", [row["local"][:10] for row in periods["items"]],
            [(monday + timedelta(days=i)).isoformat() for i in (0, 14, 28)], issue="CORE-160")
    start = date(today.year + 1, 1, 31)
    planned = v.post("work/schedules/preview", kind="statement_close", repeat_mode="month",
                     begin_date=start.isoformat(), first_at="23:30", repeat_value=1, count=3)
    v.equal("一月底开始的月结计划在三月恢复到月底", [row["local"][:10] for row in planned["items"]],
            [start.isoformat(), (date(start.year, 3, 1) - timedelta(days=1)).isoformat(),
             date(start.year, 3, 31).isoformat()], issue="CORE-161")


@case("daily-bulletin", "补发开店前计划，确认已出表且值班员重复点派发不重做", 6, "scheduling")
def daily_bulletin(v: Visit):
    today = v.get("status")["business_date"]
    schedule = v.post("work/schedules", store_id=DEFAULT, kind="price_list", title="早班必查价目",
                      params={"skus": [FIRST, WEIGHED]}, repeat_mode="once", begin_date=today,
                      first_at="00:00", operator=OPERATOR)
    route = "work/schedules/" + schedule["id"]
    v.post(route + "/dispatch")
    repeated = v.post(route + "/dispatch")
    v.equal("已派发的单次计划无需再发", repeated["count"], 0)
    state = v.get(route)
    v.equal("排班履历中只有一项作业", [state["issued"], len(state["recent"])], [1, 1])
    task_id = state["recent"][0]["task"]
    result = finish_task(v, v.get("tasks/" + task_id))
    v.equal("作业完成后能回溯原排班", [result["status"], result["schedule"]], ["done", schedule["id"]])
    rows = download(v, result["result"])
    v.equal("领用价目表含早班选品", sorted(row["货号"] for row in rows), [FIRST, WEIGHED])


@case("remote-price-card", "江湾代收松港的价签交班单，下载后核对实际门店和售价", 6, "scheduling")
def remote_price_card(v: Visit):
    store, sku = "CN02", "P000019"
    reference = v.get(f"products/{sku}", store_id=DEFAULT)["price"]
    price = reference * 9 // 10
    v.post(f"products/{sku}/price", store_id=store, price=price, reason="松港社区日")
    card = ("单号,门店,作业,通道,处理,经办,货号,说明\n"
            f"J08,{store},02,report,待办,杨绮,{sku},按松港社区日价更新陈列\n")
    view = v.post("work/handovers/preview", store_id=DEFAULT, text=card)
    v.equal("交接台识别出原始门店和作业类型",
            [view["rows"][0]["data"]["store_id"], view["rows"][0]["data"]["kind"]], [store, "price_list"])
    accepted = v.post("work/handovers", store_id=DEFAULT, text=card, title="松港社区日价签")
    task_id = accepted["rows"][0]["task"]
    task = finish_task(v, v.get("tasks/" + task_id))
    v.equal("领取后仍对应委托门店", task["store_id"], store, issue="CORE-167")
    rows = download(v, task["result"], store=task["store_id"])
    v.equal("下载的价签符合松港当日售价", [(row["货号"], int(row["售价"])) for row in rows],
            [(sku, price)], issue="CORE-167")
    v.equal("江湾店价格未变化", v.get(f"products/{sku}", store_id=DEFAULT)["price"], reference)


@case("night-handoff", "调价清单留给晚班，核对旧交班机与现行文件里的待办", 6, "scheduling")
def night_handoff(v: Visit):
    request = v.post("tasks", store_id=DEFAULT, lane="night", kind="price_list",
                     params={"sku": FIRST}, operator="张妍", note="夜班核对冷柜价签")
    v.equal("交接前作业待领取", request["status"], "queued")
    for edition, label, problem in (("current", "现行", ""), ("WQ97", "旧式", "CORE-164")):
        file = v.get("work/handover-file", store_id=DEFAULT, lane="night", edition=edition)
        result = v.post("work/handovers/preview", store_id=DEFAULT, edition=edition, content=file["content"])
        row = next(row for row in result["rows"] if row["reference"] == request["id"])
        v.equal(label + "文件能还原作业范围", [row["data"]["operator"], row["data"]["params"]["sku"]],
                ["张妍", FIRST])
        v.equal(label + "文件把同一份作业列为待办", row["action"], "take", issue=problem)
    v.post(f'tasks/{request["id"]}/cancel', reason="已打印纸质清单交班")
