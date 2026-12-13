"""归档部门复印及异店柜台领用。"""

from base64 import b64decode
from io import BytesIO
from zipfile import ZipFile

from .scenarios import Visit,case,line


def bind(v, store, refs, machine, label):
    roll = v.post("films", store_id=store, template=machine, label=label, references=refs)
    path = "films/" + roll["id"]
    v.post(path + "/prepare", store_id=store)
    v.post(path + "/seal", store_id=store, memo="柜面清点无差")
    return path


def confirm(v, store, path):
    submission = v.post(path + "/publish", store_id=store)
    docket = "film-index/" + submission["code"]
    v.post(docket + "/change", store_id=store, status="listed", memo="收妥目录")
    return v.post(path + "/receive", store_id=store)


def pair(v, store):
    v.start(store)
    basket = [line("P000001"), line("P000002")]
    purchase = v.pay(basket, store=store)
    returned = v.refund(purchase, [line("P000001")], store=store)
    v.finish(store)
    return purchase,returned


@case("readers", "营业留存联在两种缩印机成卷，交复印室对账并送总目", 9, "filing")
def machine(v: Visit):
    branch = "CN04"
    sale, refund = pair(v, branch)
    amount = sale["net"] - refund["amount"]
    keys = [sale["id"],refund["id"]]
    preview = v.get("films/preview", store_id=branch, references=sale["id"])
    v.equal("按原号选件含挂在本号的退单", sorted(r["reference"] for r in preview["items"]),
            sorted(keys), issue="CORE-388")
    for machine, name in (("workroom","财务双栏"),("silver","银萍")):
        roll = bind(v, branch, keys, machine, name)
        labels = v.get(roll + "/references",store_id=branch,reference=sale["id"])["items"]
        v.equal(name+"按原单号找齐正退件", sorted(r["reference"] for r in labels), sorted(keys))
        cards = v.get(roll + "/cards",store_id=branch)
        v.equal(name+"带面金额", cards["summary"]["amount"], amount)
        media = v.get(roll + "/media",store_id=branch)
        with ZipFile(BytesIO(b64decode(media["content"]))) as archive:
            v.equal(name+"两张机内卡", len(archive.read("CATALOG.JB")), 256)
            body = archive.read("DETAIL.PRN")
            for entry in cards["items"]:
                offset = entry["offset"]
                content = body[offset:offset+entry["bytes"]]
                v.truth(name+entry["kind"]+"正文定位正确",entry["reference"].encode("ascii") in content)
        sample = v.post(roll + "/press",store_id=branch,form="day",printer="DP-80")
        v.equal(name+"连续纸机营业实收",sample["summary"]["amount"],amount)
        v.equal(name+"出纸 1 张",sample["pages"],1)
        figures = v.get(roll + "/project",store_id=branch,serials="1,2")
        v.equal(name+"放大件逐一对应", [row["reference"] for row in figures["items"]],
                [row["reference"] for row in cards["items"]], issue="CORE-380")
        receipt = confirm(v, branch, roll)
        v.equal(name+"领回列册批复",receipt["status"],"listed")
        v.equal(name+"中心金额",receipt["net"],amount,issue="CORE-384" if machine=="silver" else "")
        v.equal(name+"中心和柜台税额相符",receipt["tax"],cards["summary"]["tax"])


@case("loan-file", "档案员送目后上架，异地复印原件，领回存根，外借卷袋再清点", 9, "filing")
def service(v: Visit):
    store,outlet = "CN05","CN06"
    bought,red = pair(v,store)
    path = bind(v,store,[bought["id"],red["id"]],"workroom","核实顾客退货")
    receipt = confirm(v,store,path)
    key = receipt["volume"]
    locker = v.post("film-boxes",store_id=store,title="本月营业凭单",location="楼上资料柜",slots=8)
    door = "film-boxes/"+locker["id"]
    v.post(path+"/file",store_id=store,box=locker["id"],slot=5)
    v.post(path+"/location",store_id=store,memo="卷袋按月上架")
    v.equal("总目落位",v.get(path+"/registration",store_id=store)["changes"],[])
    register = v.get("film-index/search",store_id=outlet,number=bought["id"],folder=receipt["code"])
    v.equal("受理店按原号找到两项",register["total"],2)
    applying = v.post(path+"/request",store_id=outlet,reason="核原售金额和实退",source="directory",
                      serials=[r["serial_no"] for r in register["items"]],folder=receipt["code"])
    order = "film-readers/"+applying["id"]
    v.equal("柜台按实占底片登记",applying["summary"]["pages"],receipt["leaves"])
    v.equal("同一张底片只调一页",applying["mirror"]["pages"],receipt["leaves"],issue="CORE-386")
    v.post(order+"/issue",store_id=store,copies=1,reply="按原号调阅")
    selected = v.post(order+"/view",store_id=outlet,position=2)
    v.equal("第二件是申请单第二项",selected["card"]["reference"],register["items"][1]["reference"])
    job = v.post(order+"/print",store_id=outlet,positions=[2])["jobs"][0]
    printout = v.get("devices/jobs/"+job["id"],store_id=outlet)
    v.equal("柜面实际交付留存联一张",len(printout["stubs"]),1)
    closed = v.post(order+"/return",store_id=outlet,memo="交件完毕")
    v.equal("中心见到交还与实出联数",[closed["mirror"]["status"],closed["mirror"]["impressions"]],["returned",1])
    v.equal("申请店仍可查实出存根",v.get(order+"/copies",store_id=outlet)["printed"],1)
    v.equal("保管店可以核实同一联出纸",v.get(order+"/copies",store_id=store)["printed"],1,issue="CORE-389")
    ticket = v.post(path+"/lend",store_id=store,borrower="高宁",purpose="季末清点",due=receipt["through"])
    check = v.post(door+"/count",store_id=store,items=[])
    v.equal("整卷借走盘点有借卷卡",[check["issued"],check["missing"]],[1,0])
    v.post("film-leaves/"+ticket["id"]+"/return",store_id=store,condition="卷袋完好")
    count = v.post(door+"/count",store_id=store,items=[{"slot":5,"volume":key}])
    v.equal("归还到第五格",[count["named"],count["issued"],count["missing"]],[1,0,0])
    paper = v.get(door+"/book",store_id=store,format="xlsx")
    with ZipFile(BytesIO(b64decode(paper["content"]))) as book:
        v.truth("交接册包含格位表和实点单","xl/worksheets/sheet4.xml" in book.namelist())
