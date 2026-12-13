"""开店班长与费用会计交接。"""

from base64 import b64decode

from .scenarios import Visit, case
from .station import RequestFailed


def tap(v, machine, badge, records, where):
    return v.post(machine+"/tap", **where, entries=[
        {"wall":wall,"event":event,"badge":badge} for event,wall in records
    ])


@case("clock-hand-in", "机上打卡、签收入册、补卡、更正后计薪入账", 9, "timeclock")
def hand_in(v: Visit):
    store = "CN06"
    badge = "0062"
    worker = store+"-01"
    where = {"store_id":store}
    day = v.get("status", **where)["business_date"]
    period = {"from":day, "to":day}
    plan = v.post("roster/plans", **where, **period, blank=True)
    path = "roster/plans/"+plan["id"]
    duty = v.post(path+"/duties", **where, day=day, pattern="A", staff=worker)
    v.post(path+"/submit", **where, reason="早班点名")
    v.post(path+"/publish", **where, operator="早班经理")
    v.equal("开店班计划七小时", duty["paid"], 420)
    v.post("roster/readers", **where, code="M6", name="一楼员工通道", revision=4, rows_per_page=2, speed=2400)
    v.post("roster/badges", **where, badge=badge, staff=worker)
    station = "roster/readers/M6"
    marks = [("in","07:00"),("pause","11:00"),("resume","11:30"),("out","14:30")]
    tap(v, station, badge, marks, where)
    csv = v.get(station+"/download", **where, format="csv")
    rows = b64decode(csv["content"]).decode("gb18030").splitlines()
    v.equal("原始逐行清册四笔", len(rows), 5)
    v.equal("工牌前导零", rows[1].split(",")[1], badge)
    options = {**where, "readers":["M6"], "origin":"serial"}
    clock = v.post("roster/collections/preview", **options)
    v.equal("普通抄收时末页齐全", clock["total"], len(marks), issue="CORE-402")
    book = v.post("roster/collections", **options, detailed=True)
    v.equal("另出清册后抄收四笔", book["total"], len(marks))
    selection = "roster/collections/"+book["id"]
    receipt = v.post(selection+"/review", **where, decision="approve", operator="值班经理")
    v.equal("考勤联签收笔数", receipt["posted"], 4)
    v.equal("四笔同属一人一班", {row["duty"] for row in receipt["items"]}=={duty["id"]}, True)
    compare = v.get(selection+"/compare", **where)
    v.equal("机内留底与工时流水相符", compare["aligned"], 4)
    v.equal("收带后无待抄", v.get(station, **where)["pending"], 0)
    file = v.get(selection+"/spools/M6", **where)
    second = v.post("roster/collections", **where, code="M6", content=file["content"])
    v.equal("同号原盘重交识别全部流水", second["repeats"], 4)
    v.post("roster/collections/"+second["id"]+"/review", **where, decision="approve")
    attendance = v.get(path+"/attendance", **where)
    v.equal("打卡重交未增加出勤", attendance["totals"]["actual"], 420)
    pending = v.post("roster/timecards", **where, duty=duty["id"])
    sheet = "roster/timecards/"+pending["id"]
    end = receipt["items"][-1]["record"]
    v.post("roster/punches/"+end+"/correct", **where, at="14:00", reason="核实离岗")
    clock = v.get("roster/duties/"+duty["id"]+"/clock", **where)
    v.equal("打卡更正后实到", clock["actual"], 390)
    try:
        signed = v.post(sheet+"/confirm", **where)
    except RequestFailed as exc:
        if exc.code not in (400,409):
            raise
        replacement = v.post("roster/timecards", **where, duty=duty["id"])
        signed = v.post("roster/timecards/"+replacement["id"]+"/confirm", **where)
    v.equal("签认工时与订正后的记录相符", signed["actual"], 390, issue="CORE-291")
    pay = v.post("roster/pay", **where, **period, staff=worker)
    post = "roster/pay/"+pay["id"]
    v.post(post+"/confirm", **where)
    recorded = v.post(post+"/post", **where)
    v.equal("已入账人事清单采纳最终工时", recorded["rows"][0]["minutes"], 390, issue="CORE-291")
    voucher = v.get("finance/vouchers/"+recorded["expense"], **where)
    v.equal("本次入账归属于费用清单", voucher["id"], recorded["expense"])
    v.equal("交接表导出一个人", v.get(post+"/file", **where)["lines"], 1)


@case("clock-two-doors", "两款卡钟相反按键与校时，交接期间换卷", 9, "timeclock")
def passage(v: Visit):
    where = {"store_id":"CN05"}
    badge = "B003"
    v.post("roster/badges", **where, badge=badge, staff="CN05-02")
    v.post("roster/readers", **where, code="IN5", name="北门", revision=4, adjustment=-120)
    v.post("roster/readers", **where, code="OUT5", name="东门", revision=9, adjustment=30)
    a, b = "roster/readers/IN5", "roster/readers/OUT5"
    tap(v, a, badge, [("in","07:02")], where)
    tap(v, b, badge, [("out","14:29:30")], where)
    take = "roster/collections/preview"
    north = v.post(take, **where, readers=["IN5"])["items"][0]
    east = v.post(take, **where, readers=["OUT5"])["items"][0]
    v.equal("两款卡钟同一实物键码", [north["key"],east["key"]], [1,1])
    v.equal("不同机型的进出含义", [north["event"],east["event"]], ["in","out"])
    v.equal("分门抄录还原当地时间", [north["local"][11:],east["local"][11:]], ["07:00:00","14:30:00"])
    combined = v.post(take, **where, readers=["IN5","OUT5"])
    v.equal("合抄保持各机校时", {s["device"]:s["local"] for s in combined["items"]},
            {"IN5":north["local"],"OUT5":east["local"]}, issue="CORE-401")
    v.post(a+"/reel", **where)
    tap(v, a, badge, [("in","16:00")], where)
    mark = v.get(a+"/marks", **where)
    v.equal("不同卷的同号流水留底", sorted((r["reel"],r["seq"]) for r in mark["items"]), [(1,1),(2,1)])
    sep = v.post(take, **where, readers=["IN5"])
    v.equal("换卷后同号记录均收录", sep["total"], 2, issue="CORE-403")
