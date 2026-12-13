"""楼面交接，复核和出纳分笔核销。"""

from base64 import b64decode

from .scenarios import Visit, case, line
from .station import RequestFailed


@case("shopfront-journal", "两人同柜收款，制表、签账、独立柜留底", 9, "concourse")
def shopfront(v: Visit):
    store = "CN04"
    where = {"store_id": store}
    lease = store + "-L01"
    day = v.get("status", **where)["business_date"]
    selector = {**where, "lease": lease, "date": day}
    v.start(store)
    left = v.pay([line("P000002", 2000)], store=store, method="card")
    basket = [line("P000002")]
    quote = v.price(basket, store)
    right = v.post("orders", **where, operator="张葵", lines=basket,
                   payments=[{"method": "card", "amount": quote["net"]}])
    v.finish(store)
    forecast = v.get("mall/daily", **selector)
    moves = v.all_items("mall/movements", **where, lease=lease, **{"from": day, "to": day})
    v.equal("柜款试算与销售行相符", forecast["totals"]["net"], sum(row["net"] for row in moves))
    v.truth("两位收银员的销售都在本日", {left["id"], right["id"]} <= {r["ticket"] for r in moves})
    book = v.post("mall/daily", **selector, operator="张葵")
    path = "mall/folios/" + book["id"]
    v.equal("送签经办人", book["creator"], "张葵")
    v.equal("整柜送签包含两名收银员", book["totals"]["net"], forecast["totals"]["net"], issue="CORE-390")
    source = v.all_items(path + "/lines", **where)
    v.equal("交接单覆盖本柜小票", sorted({r["ticket"] for r in source}),
            sorted({r["ticket"] for r in moves}), issue="CORE-390")
    approved = v.post(path + "/review", **where, action="approve", operator="朱宁")
    v.equal("会计签回", approved["status"], "approved")
    billed = v.all_items("mall/obligations", **where, source=book["id"])
    amounts = {r["kind"]: r["amount"] for r in billed}
    v.equal("签账联挂入货款", amounts.get("goods"), approved["totals"]["payable"])
    v.equal("签账联挂入质保金", amounts.get("retention"), approved["totals"]["retention"])
    file = v.get(path + "/download", **where)
    v.equal("定宽日报长度", len(b64decode(file["content"])), file["bytes"])
    entry = v.post("mall/arrivals", **where, machine="柜组甲", reference="MA-07",
                   content=file["content"], name=file["name"])
    arrival = "mall/arrivals/" + entry["id"]
    v.equal("独立机读回净额", entry["total"], book["totals"]["net"])
    v.post(arrival + "/lines", **where, items=[{"line": 1, "decision": "confirm", "memo": "已有本店账"}])
    signed = v.post(arrival + "/sign", **where, memo="柜组已核对")
    v.equal("核对件无二次接账", signed["folio"], None)
    again = v.get(arrival + "/download", **where)
    v.equal("核对后仍可追原件", b64decode(again["content"]) == b64decode(file["content"]), True)
    v.equal("货款仍为原笔数", v.get("mall/obligations", **where, source=book["id"])["total"], len(billed))


def supplement(v, store, seller, amount):
    where = {"store_id": store}
    proposal = v.post("mall/charges", **where, tenant=seller, amount=amount, kind="commission",
                      description="上月扣点补退", operator="孙宁")
    charge = v.post("mall/charges/" + proposal["id"] + "/review", **where,
                    action="approve", operator="宋佳", memo="与商户结算联相符")
    v.equal("补款记账", charge["state"], "approved")
    v.truth("补款生成凭证", charge["voucher"])
    return charge["obligation"]


def open_fund(v, store):
    return v.post("mall/funds", store_id=store, name="柜款", source="FT-119",
                  bank="东港结算行", opening=80000, fixed=25)


@case("bursar-receipts", "改收款指示、划付两笔、旧回盘复读和专户对账", 9, "concourse")
def account(v: Visit):
    store, seller = "CN03", "CN-M01"
    where = {"store_id": store}
    day = v.get("status", **where)["business_date"]
    order = supplement(v, store, seller, 1262)
    fund = open_fund(v, store)
    account_path = "mall/funds/" + fund["id"]
    merchant = "mall/tenants/" + seller
    replacement = "JTG-9107"
    change = v.post(merchant + "/accounts", **where, channel="bank", bank="滨河结算行",
                    reference=replacement, valid_from=day, operator="宋佳")
    v.post("mall/accounts/" + change["id"] + "/review", **where, action="approve", operator="祝晶")
    v.equal("新收款指示生效", v.get(merchant, **where)["terms"]["accounts"]["CNY"], replacement)
    options = {**where, "tenant":seller, "funds":[fund["id"]], "orders":[order]}
    suggestion = v.post("mall/instructions/preview", **options)
    v.equal("预估付款和费用合计", suggestion["totals"]["total"], 1287)
    record = v.post("mall/instructions", **options)
    path = "mall/instructions/" + record["id"]
    slip = record["rows"][0]
    v.equal("按拟付时的收款指示出单", slip["destination"], replacement, issue="CORE-332")
    v.equal("复核前没有资金预占", v.get(account_path, **where)["reserved"], 0)
    v.post(path + "/review", **where, action="approve", operator="罗丹")
    v.equal("授权后预占含手续费", v.get(account_path, **where)["reserved"], 1287)
    package = v.post(path + "/send", **where)["files"][0]
    v.equal("银行文件字节数", len(b64decode(package["content"])), package["bytes"])
    v.truth("银行付款行引用所列的收款账号", slip["destination"] in
            b64decode(package["content"]).decode(package["encoding"]))
    receipt = {"ref":slip["id"], "day":day, "action":"paid", "currency":"CNY"}
    first = v.post(path + "/reconcile", **where, receipts=[{**receipt,"receipt":"K-410","amount":500,"fee":25}])
    step = v.get(account_path, **where)
    v.equal("首笔到账和费用只扣一次", step["balance"], 79475)
    v.equal("部分汇入后只占剩余货款", step["reserved"], 762, issue="CORE-333")
    source = v.get("mall/receipt-batches/" + first["id"] + "/download", **where)
    review = v.post(path + "/preview", **where, content=source["content"])
    v.equal("文件重读识别原回单", review["counts"].get("duplicate"), 1)
    again = v.post(path + "/reconcile", **where, content=source["content"])
    v.equal("重送不产生新核销", again["posted"], [])
    v.equal("旧回盘不再扣款", v.get(account_path, **where)["balance"], 79475)
    v.post(path + "/reconcile", **where, receipts=[{**receipt,"receipt":"K-411","amount":762,"fee":0}])
    advice = v.get(path + "/audit", **where)
    v.equal("两笔银行净付", advice["batches"][0]["net"], 1262)
    v.equal("费用差额", advice["batches"][0]["variation"], 0)
    final = v.get(account_path, **where)
    v.equal("扣完货款手续费后余额", final["balance"], 78713)
    v.equal("交接已结清", final["reserved"], 0)
    left = v.get("mall/obligations/" + order, **where)["payment"]
    v.equal("商户余款", left["remaining"], 0)
    v.equal("账户勾稽", v.get("mall/controls", **where, tenant=seller)["totals"]["variance"], 0)


@case("window-journal", "出纳换班交接手填回单，按付款专户核账", 9, "concourse")
def cashier(v: Visit):
    store, seller = "CN05", "CN-M03"
    where = {"store_id": store}
    order = supplement(v, store, seller, 1450)
    fund = open_fund(v, store)
    transaction = {**where, "reference":order, "fund":fund["id"], "transaction_no":"G-721", "amount":555}
    first = v.post("mall/remittances", **transaction, operator="唐青")
    v.equal("补登记指向原单", first["reference"], order)
    try:
        v.post("mall/remittances", **transaction, operator="傅晓")
    except RequestFailed as exc:
        if exc.code not in (400, 409):
            raise
    audit = v.get("mall/remittances", **where, transaction_no=transaction["transaction_no"])
    v.equal("同一回单换班后仍为一笔", audit["total"], 1, issue="CORE-335")
    journal = v.get("mall/funds/" + fund["id"] + "/statement", **where)
    v.equal("专户只扣一次", journal["closing"], 80000 - 555, issue="CORE-335")
    v.equal("账面余额可由明细重算", journal["closing"], journal["opening"] + sum(r["amount"] for r in journal["rows"]))
