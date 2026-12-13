"""月台、验收、承运人及费用会计按同一张预约单交接。"""

from .scenarios import FIRST, Visit, case, line
from .supply import HUB, KEEPER, on_hand


def book(v, bottles, plate, carrier="海辰乳品冷运"):
    day = v.get("status")["business_date"]
    order = v.post("purchases", warehouse_id=HUB,supplier_id="S0001",expected=day,
                   operator=KEEPER,lines=[line(FIRST, bottles*1000, cost=900)])
    shipment = v.post("inbound/visits",purchase=order["id"],day=day,carrier=carrier,plate=plate,
                      trailer=11000,duration=50,area="chilled",earliest="08:30",latest="12:00")
    return order,"inbound/visits/"+shipment["id"]


def cold_space(v):
    row = v.get("inbound/capacity",warehouse_id=HUB,area="chilled")["areas"][0]
    return row["committed"]


@case("unload-bay", "两车先后预约，后车失约，交回低温月台和预留库位", 8, "receiving-office")
def missed(v: Visit):
    initial = cold_space(v)
    first,lead = book(v,24,"浙A·C013")
    v.post("inbound/schedule")
    front = v.get(lead)
    v.equal("预约数量从可再发量中扣除",
            v.get("inbound/purchases/"+first["id"])["lines"][0]["available_milli"],0)
    order,path = book(v,12,"浙A·C082")
    v.post("inbound/schedule")
    other = v.get(path)
    v.equal("窄车口不接十一米长车辆", [front["bay"],other["bay"]],["C01","C01"])
    v.truth("首车收尾后才让后车入位",other["appointment"]>=front["release_at"],
            detail=front["release"]+" / "+other["arrival"],issue="CORE-278")
    diary = v.get("inbound/diary",area="chilled")
    v.equal("月台日历没有交叠",diary["overlaps"],0,issue="CORE-278")
    placed = v.post(path+"/reserve")
    units = sum(x["volume"] for x in placed["moves"])
    v.truth("两箱占用冷藏体积",units>0)
    v.equal("预约后冷藏区记录预留",cold_space(v),initial+units)
    v.post(path+"/absent",reason="承运方确认未装车")
    v.equal("供货员可以重新约两箱",v.get("inbound/purchases/"+order["id"])["lines"][0]["available_milli"],12000)
    v.equal("失约后释放预留",cold_space(v),initial,issue="CORE-279")
    v.equal("值班表仅留首车",v.get("inbound/diary",area="chilled")["total"],1)
    v.post(lead+"/cancel",reason="供方改日重报")


@case("dock-to-ledger", "少到一箱鲜奶，从上架指引逐笔查到费用凭证", 8, "receiving-office")
def cartons(v: Visit):
    carrier = "鸣川冷运"
    before = on_hand(v)
    order,path = book(v,24,"浙A·CX07",carrier)
    v.post("inbound/schedule")
    packaging = v.get("inbound/cartons/"+FIRST)
    per_case = packaging["per_case"]
    cartons = 18000//per_case
    v.equal("本品外箱规格",per_case,6000)
    v.equal("发车装箱清单",v.post(path+"/pallets")["totals"]["cartons"],4)
    v.post(path+"/reserve")
    v.post(path+"/arrive",at="08:23")
    v.post(path+"/unload",at="08:34")
    actual = "MC-7319"
    v.post(path+"/check",at="08:59",lines=[{"sequence":1,"qty_milli":18000,"temperature":3,"batch":actual}])
    record = v.post(path+"/accept",at="09:08")
    note = v.get("receipts/"+record["notes_issued"][0])
    v.equal("实收按三箱入货",on_hand(v)-before,18000)
    v.equal("采购单未收的一箱可重新预约",
            v.get("inbound/purchases/"+order["id"])["lines"][0]["available_milli"],6000)
    v.equal("验收单按实际批号和进价记账",[note["lines"][0]["batch"],note["lines"][0]["amount"]],[actual,16200])
    schedule = v.get(path+"/putaway")
    tasks = [task for stop in schedule["route"] for task in stop["tasks"]]
    v.equal("上架和验收数量一致",schedule["quantity_milli"],18000)
    v.equal("上架标签的实物批号",list({task["batch"] for task in tasks}),[actual],issue="CORE-280")
    v.equal("少交一箱后的上架箱数和毛重",
            [sum(t["cartons"] for t in tasks),sum(t["weight"] for t in tasks)],
            [cartons,cartons*packaging["gross"]],issue="CORE-282")
    exit_note = v.post(path+"/depart",at="09:16",charges={"entry":1000,"per_case":75})
    charge = exit_note["charges"][0]
    due = 1000+cartons*75
    v.equal("实卸三箱的入场及装卸费用",charge["amount"],due,issue="CORE-283")
    report = v.get("reports/inbound",carrier=carrier)["totals"]
    v.equal("候卸十一分钟，月台停留五十三分钟，实收十八瓶",
            [report["waiting_total"],report["minutes"],report["accepted_milli"]],[11,53,18000])
    v.post("inbound/charges/"+charge["id"]+"/confirm",reference="MC-C01")
    expense = v.post("inbound/statements/submit",carrier=carrier,charges=[charge["id"]],dept="配送中心")
    claim = "finance/expenses/"+expense["id"]
    v.post(claim+"/approve",operator="非贸会计")
    v.post(claim+"/pay",method="bank",operator="仓库出纳")
    paid = v.get(claim)
    entry = v.get("finance/vouchers/"+paid["voucher_id"])
    v.equal("凭证、费用单和承运联保留对应关系",
            [entry["ref"],expense["lines"][0]["ref"]],[paid["id"],charge["id"]])
    v.equal("已确认的承运联只申请报销一次",
            v.get("inbound/statements",carrier=carrier)["rows"][0]["filed"],expense["amount"])
    v.equal("仓储费用凭证回查实卸金额",entry["total"],due,issue="CORE-283")
