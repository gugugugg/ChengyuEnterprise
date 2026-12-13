"""营业目标从柜台实收、晨会到经营日报的独立核对。"""

from datetime import date, timedelta
from .scenarios import Visit, case, line
from .station import RequestFailed


def span(v, store):
    day = v.get("status", store_id=store)["business_date"]
    tomorrow = (date.fromisoformat(day) + timedelta(days=1)).isoformat()
    return {"from": day, "to": tomorrow, "store_id": store, "branches": [store]}


def approve(v, shop, ref):
    path = "targets/" + ref
    v.post(path + "/submit", store_id=shop, operator="营运经理", note="已对过活动档期")
    v.post(path + "/approve", store_id=shop, operator="门店主管", note="办理下达")
    return path


@case("daily-target", "双指标门店晨会，分组看小票、出具实绩表，再分两次签回", 8, "briefing")
def meeting(v: Visit):
    store = "CN02"
    scope = span(v, store)
    outlet = {"store_id": store}
    day = scope["from"]
    plan = v.post("targets", **scope, name="次日主题周促销", targets=[
        {"ref": "销售", "metric": "net", "amount": 300000, "method": "flat"},
        {"ref": "乳品", "metric": "net", "amount": 24000, "department": "冷藏乳品"},
    ])
    path = approve(v, store, plan["id"])

    def board():
        return v.get(path+"/board", **outlet, metric="net", group="store", at=day)["rows"][0]["posted"]

    def tickets(item):
        return v.get(path+"/drill", **outlet, ref=item, branch=store, at=day, detail=1)

    def workbook():
        result = v.post("forms/preview", **outlet, template="plan",
                        values={"target": plan["id"], "from": day, "to": day})
        return result["sheets"][0]["totals"]["posted"]

    before, total, printed = board(), tickets("销售")["posted"], workbook()
    v.start(store)
    receipt = v.pay([line(), line("P000005")], store=store, method="card")
    v.finish(store)
    whole = tickets("销售")
    milk = tickets("乳品")
    v.equal("全店新增销售额等于刷卡实收", whole["posted"]-total, receipt["net"])
    selected = next(r for r in milk["items"] if r["id"] == receipt["id"])
    v.equal("乳品展开记录仅有鲜奶", [r["sku"] for r in selected["detail"]], [line()["sku"]])
    v.equal("两项目标使用同一张原票", sum(r["id"] == receipt["id"] for r in whole["items"]), 1)
    v.equal("门店达成额每笔实收只计一次", board()-before, receipt["net"], issue="CORE-307")
    v.equal("销售目标追踪表同样按门店实收", workbook()-printed, receipt["net"], issue="CORE-307")
    note = v.post(path+"/reviews", **outlet, branch=store, ref="销售", due=scope["to"],
                  actions=["查看实收记录", "核对乳品流水"], owner="值班店长")
    key = "targets/reviews/"+note["id"]
    v.equal("晨会留存的是登记时全店数字", note["summary"]["posted"], whole["posted"])
    answers = [str(receipt["net"]), str(selected["contribution"])]
    for i, expected in enumerate(("open", "answered"), 1):
        reply = v.post(key+"/report", **outlet, operator="财务值班",
                       lines=[{"index":i,"checked":True,"result":answers[i-1]}])
        v.equal(f"签回第 {i} 项后的实际状态", reply["state"], expected)
    done = v.post(key+"/close", **outlet)
    v.equal("结案保留两次回复", [r["result"] for r in done["actions"]], answers)
    v.post(path+"/close", **outlet)
    v.equal("晨会办结后关闭计划", v.get(path, **outlet)["stage"], "closed")


@case("dual-revision", "两个经理从同一计划起草修订，先后下达后查在用版", 8, "briefing")
def fork(v: Visit):
    shop = "CN06"
    scope = span(v, shop)
    title = "门店冲刺期临时修订"
    plan = v.post("targets", **scope, name=title, amount=240000, method="flat")
    base = approve(v, shop, plan["id"])
    proposals = []
    for person, amount in (("店长室", 260000), ("营运部", 290000)):
        revision = v.post(base+"/revise", store_id=shop, operator=person, effective=scope["to"],
                          adjustments={"T01":amount})
        totals = {r["day"]:r["net"] for r in revision["daily"]}
        v.equal(person+"从次日执行，本日不调", [totals[scope["from"]], sum(totals.values())], [120000,amount])
        proposals.append(revision["id"])
    approve(v,shop,proposals[0])
    try:
        approve(v,shop,proposals[1])
    except RequestFailed as error:
        if not 400 <= error.code < 500:
            raise
    active = v.all_items("targets", store_id=shop, stage="approved", q=title)
    family = [entry for entry in active if entry["id"] in proposals+[plan["id"]]]
    v.equal("同一营业计划只能有一个当前有效的版本", len(family), 1, issue="CORE-306")
