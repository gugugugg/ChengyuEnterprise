"""从购物小票、实际货架到评审执行结果。"""

from .scenarios import Visit, case, FIRST, line


@case("weekend-pair", "鲜奶搭配吐司，两张原单有一单退掉吐司，核对购物篮与品类构成", 8, "merchandise")
def baskets(v: Visit):
    shop = "CN02"
    outlet = {"store_id":shop}
    bread = "P000002"
    date = v.get("status", **outlet)["business_date"]
    values = {**outlet, "from":date, "to":date}
    start = v.get("reports/baskets", **values, only_members="0")["sample"]["baskets"]
    v.start(shop)
    first = v.pay([line(),line(bread)],store=shop,method="card")
    second = v.pay([line(),line(bread)],store=shop,method="card")
    v.refund(first,[line(bread)],store=shop,method="original")
    v.finish(shop)
    selection = v.get("reports/baskets",**values,only_members="0")["sample"]
    v.equal("保留鲜奶的第一单和完整第二单均有实收", selection["baskets"]-start,2,issue="CORE-298")
    receipts = v.all_items("reports/baskets/receipts",**values,base=FIRST,related=bread,deduct=1)
    included = {r["ticket"] for r in receipts}
    v.equal("未退的一单可原票展开",second["id"] in included,True)
    v.equal("退款后第一单不再属于联购组合", first["id"] in included,False,issue="CORE-297")
    portfolio = v.get("reports/range/portfolio",**values,skus=FIRST+","+bread,group_by="category")
    net = {}
    for sku in (FIRST,bread):
        rows = v.all_items("reports/range",**values,sku=sku)
        net[rows[0]["category"]] = rows[0]["net"]
    v.equal("各组销售与单品账吻合",{r["key"]:r["net"] for r in portfolio["rows"]},net)
    v.equal("两类商品按本次范围的总销售计算占比",
            {r["key"]:r["sales_bp"] for r in portfolio["rows"]},
            {k:round(n*10000/sum(net.values())) for k,n in net.items()},issue="CORE-305")


@case("fixture-review", "店长巡架先换签，再转补货并按月评给新品让出两个排面", 8, "merchandise")
def fixtures(v: Visit):
    shop = "CN05"
    outlet = {"store_id":shop}
    item = v.get("products/"+FIRST, **outlet)
    shelf = v.get("floor/fixtures/A4", **outlet)
    placed = next(r for r in shelf["items"] if r["sku"] == FIRST)
    mission = v.post("floor/walk", **outlet, articles=[FIRST,"P000002","P000005"])
    v.equal("巡架依次可达各品种", sorted(sku for s in mission["stops"] for sku in s["pick"]),
            [FIRST,"P000002","P000005"])
    v.equal("返回结账台",mission["path"][-1],"OUT")
    check = v.post("floor/checks",**outlet,items=[
        dict(fixture="A4",sku=FIRST,units=placed["units"]-9,label=item["price"]+100)
    ])["items"][0]

    def remaining():
        items = v.get("floor/restock", **outlet)["items"]
        return sum(p["units"] for r in items for p in r["destinations"] if p["check"] == check["id"])

    v.equal("巡架记录与后仓需求一致",[check["gap"],remaining()],[9,9])
    v.post("floor/checks/"+check["id"]+"/resolve",**outlet,action="label",copies=1)
    v.equal("先换签后，待补九瓶仍应在送货单",remaining(),9,issue="CORE-301")
    meeting = v.post("range/reviews", **outlet, skus=[FIRST,"P000005"], title="新规格借用排面")
    path = "range/reviews/"+meeting["id"]
    v.post(path+"/decide",**outlet,lines=[
        dict(sku=FIRST, choice="reduce", face=2, remarks="保留冷藏位置"),
        dict(sku="P000005", choice="terms", remarks="采购核对端架费用")
    ])
    v.post(path+"/submit",**outlet)
    v.post(path+"/approve",**outlet,operator="门店经理")
    v.post(path+"/apply",**outlet)
    after = v.get("floor/find",**outlet,sku=FIRST)["items"]
    changed = next(r for r in after if r["fixture"] == "A4")
    v.equal("在既有位置调整至两面",changed["face"],2)
    v.equal("调减不撤销专柜固定",changed["pinned"],placed["pinned"],issue="CORE-304")
    tasks = v.get(path+"/pending",**outlet)
    invoices = tasks["groups"]["采购经理"]
    v.equal("采购只收到重谈条件的货号", [r["sku"] for r in invoices], ["P000005"])
    final = v.post(path+"/finish",**outlet,lines=[dict(position=invoices[0]["position"],receipt="端架费用核准")])
    v.equal("相关负责人交回意见后办结",final["state"],"closed")
