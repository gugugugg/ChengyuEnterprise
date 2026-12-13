"""商品部制卡，门店写签、换电、巡架和交班。"""

from base64 import b64decode

from .scenarios import Visit, case
from .station import RequestFailed


def cabinet(v, store, label, **options):
    where = {"store_id":store}
    board = v.post("rail/panels", **where, code=label, name="入口 " + label, **options)
    v.equal("接入指定控制盒", board["code"], label)
    return where, "rail/panels/" + label


def sign(v, where, order, **options):
    path = "rail/orders/" + order["id"]
    receipt = v.post(path + "/review", **where, action="approve", operator="张纯")
    v.equal("复核员签名", receipt["signer"], "张纯")
    cycle = v.post(path + "/send", **where, operator="李闻", **options)
    v.equal("送件归本版", cycle["booklet"], order["id"])
    return path, cycle


@case("floor-install", "陈列批装、写入、拣签试校和巡架交班", 9, "rails")
def installation(v: Visit):
    panel = "FR4"
    where, path = cabinet(v, "CN04", panel, fixture="A1", install=True,
                          cabinet=31, limit=8, bundle=8, workers=2)
    initial = v.get(path, **where)
    v.equal("按首排八个位置装签", initial["connected_labels"], 8)
    expect = [[r["address"], r["sku"]] for r in initial["items"]]
    preview = v.post("rail/orders/preview", **where, panel=panel)
    v.equal("签样货号和签位", [[r["address"], r["sku"]] for r in preview["items"]], expect)
    order = v.post("rail/orders", **where, panel=panel, title="鲜品早班")
    book, receipt = sign(v, where, order)
    v.equal("初装回条数", receipt["sent"], len(expect))
    mounted = v.get(path, **where)
    v.equal("整排安装后签位与实显相符",
            [[r["address"], (r["image"] or {}).get("sku")] for r in mounted["items"]], expect,
            issue="CORE-391")
    read = v.get(book + "/inspect", **where)
    v.equal("纸签单和回条逐签相符", read["incorrect"], 0, issue="CORE-391")
    revised = v.post("rail/orders", **where, panel=panel, title="开门前逐行校样")
    _, result = sign(v, where, revised, trace=True)
    v.equal("逐行校样回条数", result["sent"], 8)
    scan = v.post("rail/surveys/preview", **where, panel=panel)
    v.equal("校样后读回相符", scan["matched"], scan["total"])
    shelf = v.post("rail/surveys", **where, panel=panel, purpose="早班手抄")
    watch = "rail/surveys/" + shelf["id"]
    first = shelf["items"][0]
    error = {"address":first["address"], "sku":first["sku"], "price":first["expected"]["price"]+50}
    v.post(watch + "/check", **where, items=[error])
    checked = v.post(watch + "/check", **where, machine=True)
    v.equal("已抄一张，其余机读", [checked["inspected"], checked["differences"]], [8,1])
    issues = v.post(watch + "/refer", **where)
    v.equal("巡架收到手抄差异", len(issues["items"]), 1)
    fix = v.post(watch + "/change", **where, memo="店员复点")
    v.equal("修正单只重做相关签位", [r["address"] for r in fix["items"]], [first["address"]])
    _, run = sign(v, where, fix, hold=True)
    v.equal("修正单暂留", run["held"], 1)
    v.post("rail/cycles/" + run["id"] + "/confirm", **where)
    final = v.post(watch + "/resolve", **where, memo="已对照实物")
    v.equal("修正单已核实", final["differences"], 0)
    closed = v.post(watch + "/close", **where)
    v.equal("原巡签已交回", closed["status"], "closed")
    v.equal("关联巡架办结", v.get("floor/checks", **where, batch=shelf["id"], state="open")["total"], 0)


@case("label-press", "柜组纸签和外来制卡分别复核，交叉读回 SG", 9, "rails")
def press(v: Visit):
    panel, sku, seat = "FR6", "P000003", 3504
    where, path = cabinet(v, "CN06", panel, cabinet=35)
    v.post(path + "/bind", **where, items=[{"sku":sku,"unit":"jin","face":"paper","address":seat}])
    full = v.get("products/" + sku, **where)["price"]
    half = (full+1)//2
    order = v.post("rail/orders", **where, panel=panel)
    book, _ = sign(v, where, order)
    output = v.get(book + "/download", **where)
    v.equal("机读卡单条宽度", len(b64decode(output["content"])), 128)
    paper = v.post(book + "/claim", **where, received="吕昕")
    v.equal("门店直发半公斤实显", v.get(path, **where)["items"][0]["image"]["price"], half)
    v.equal("机读卡使用一公斤基价", paper["items"][0]["price"], full, issue="CORE-394")
    v.equal("独立台按牌面打印半公斤", paper["items"][0]["amount"], half, issue="CORE-394")
    table = v.get(book + "/paper", **where, format="csv", encoding="gb18030")
    records = b64decode(table["content"]).decode("gb18030").splitlines()
    v.equal("汉字列名保留计量单位", records[0].split(",")[4], "单位")
    v.truth("柜组交换表保留货号和半公斤单位", sku in records[1] and "500克" in records[1])
    from_office = ("签位,货号,印字,型号,单位,币种,正常价,附注\r\n"
                   "035-04,%s,洛川红富士苹果,paper,500克,CNY,%d.%02d,散称\r\n") % (
                   sku, full//100, full%100)
    tape = v.post("rail/punch", **where, panel=panel, text=from_office)
    v.equal("独立制卡金额", [tape["items"][0]["price"],tape["items"][0]["amount"]], [full,half])
    incoming = v.post("rail/import", **where, panel=panel, name="鲜品柜.sgd", content=tape["content"])
    new, _ = sign(v, where, incoming)
    v.equal("机读卡落到同一签位", v.get(new, **where)["items"][0]["address"], seat)
    view = v.get(path, **where)["items"][0]
    v.equal("读外制卡的屏显和原纸单吻合", view["image"]["price"], half, issue="CORE-395")
    v.equal("独立制卡后重新导出仍按公斤计", v.get(new + "/paper", **where)["items"][0]["price"], full)


@case("label-receipt", "暂留局部回条、低电换电、旧架换货后接收", 9, "rails")
def tickets(v: Visit):
    panel = "G9A"
    where, path = cabinet(v, "CN05", panel, cabinet=14)
    first = {"address":1401, "sku":"P000001"}
    second = {"address":1402, "sku":"P000002"}
    v.post(path + "/bind", **where, items=[first, second])
    order = v.post("rail/orders", **where, panel=panel)
    _, run = sign(v, where, order, defer=[1402])
    v.equal("一张写入，一张暂留", [run["sent"],run["held"]], [1,1])
    collected = v.post(path + "/collect", **where)
    v.equal("本次领回一张", collected["sent"], 1, issue="CORE-398")
    v.equal("没有二次领取", v.post(path + "/collect", **where)["sent"], 0)
    v.post(path + "/slots/1402/cell", **where, voltage=7)
    order = v.post("rail/orders", **where, panel=panel, addresses=[1402])
    _, low = sign(v, where, order)
    v.equal("低电件待恢复", low["held"], 1)
    v.post(path + "/slots/1402/cell", **where, voltage=95)
    completed = v.post("rail/cycles/" + low["id"] + "/confirm", **where)
    v.equal("换电后回条完成", completed["sent"], 1)
    v.equal("领取后归还所有字盘", v.get(path, **where)["busy"], 0, issue="CORE-392")
    change = 1403
    v.post(path + "/bind", **where, items=[{"address":change, "sku":"P000003"}])
    old = v.post("rail/orders", **where, panel=panel, addresses=[change])
    _, late = sign(v, where, old, hold=True)
    v.post(path + "/slots/1403/remove", **where, memo="端架更换")
    v.post(path + "/bind", **where, items=[{"address":change, "sku":"P000005"}])
    before = v.get("rail/orders/" + old["id"] + "/compare", **where)
    v.equal("编版复查识别到易主", before["changes"], 1)
    try:
        v.post("rail/cycles/" + late["id"] + "/confirm", **where)
    except RequestFailed as exc:
        if exc.code not in (400,409):
            raise
    slot = next(r for r in v.get(path, **where)["items"] if r["address"]==change)
    v.truth("易主后不显示旧货号", not slot["image"] or slot["image"]["sku"]==slot["sku"], issue="CORE-397")
