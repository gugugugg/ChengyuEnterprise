"""营业课与报表室之间的编报、复阅、领取和签回。"""

from base64 import b64decode
from decimal import Decimal
from io import BytesIO
from xml.etree import ElementTree
from zipfile import ZipFile

from .fulfillment import finish_task
from .scenarios import FIRST, Visit, case, line
from .station import RequestFailed


def totals(v, root, shop):
    proof = v.get(root+"/proof",store_id=shop,sheet="manager-2",kind="grand")
    return proof["items"][0]["data"]


def sales_amount(raw):
    with ZipFile(BytesIO(b64decode(raw))) as book:
        names = ElementTree.fromstring(book.read("xl/workbook.xml")).findall(".//{*}sheet")
        index = [sheet.attrib["name"] for sheet in names].index("营业日走势")+1
        sheet = ElementTree.fromstring(book.read(f"xl/worksheets/sheet{index}.xml"))
        for row in sheet.findall(".//{*}row"):
            cols = ["".join(cell.itertext()) for cell in row]
            if cols[0] == "合计":
                return [int(cols[1]), int(Decimal(cols[4])*100)]


@case("monthly-copy", "柜台日结单签发后追加销售，查旧版、签发补刊并领取附件", 8, "workbooks")
def monthly(v: Visit):
    shop = "CN04"
    outlet = {"store_id":shop}
    day = v.get("status",**outlet)["business_date"]
    v.start(shop)
    v.pay([line(FIRST)],store=shop)
    row = v.post("forms/issues", **outlet, template="manager", values={"from":day,"to":day},
                 operator="报表室",memo="闭店前一次编报")
    old = "forms/issues/"+row["id"]
    base = totals(v,old,shop)
    note = v.post(old+"/questions", **outlet, operator="店长",sheet="manager-2",
                  position=1,field="net",subject="末笔团购是否已入")
    v.equal("定稿留存批注时的实销金额", int(note["prior"]),base["net"])
    v.post(old+"/review",**outlet,operator="值班主管",decision="approve")
    sale = v.pay([line(FIRST,2000)],store=shop,method="card")
    v.finish(shop)
    v.equal("末笔交易不改变旧版底稿", totals(v,old,shop),base)
    later = v.post(old+"/reissue",**outlet,operator="报表室",memo="补入末笔团购")
    key = "forms/issues/"+later["id"]
    final = totals(v,key,shop)
    v.equal("补刊收到增加的一单", [final["tickets"],final["net"]],
            [base["tickets"]+1,base["net"]+sale["net"]])
    delta = v.post("forms/issues/compare",**outlet,before=row["id"],after=later["id"],
                   sheet="manager-2",keys=["day"],fields=["tickets","net"])
    v.equal("新旧两单差额逐项核对", {cell["key"]:cell["delta"] for cell in delta["sheets"][0]["totals"]},
            {"tickets":1,"net":sale["net"]})
    v.post("forms/questions/"+note["id"]+"/reply", **outlet,answer="补刊见 "+later["id"],
           action="resolve",operator="报表室")
    v.post(key+"/review",**outlet,operator="值班主管",decision="approve")
    closed = v.get(old,**outlet)
    v.equal("原刊保留答复和补刊编号", [closed["state"],closed["questions"][0]["state"],closed["successors"][0]["id"]],
            ["replaced","resolved",later["id"]])
    job = v.post("forms/send", **outlet,issue=later["id"],reply_hours=6,format="xlsx",
                 recipients=[{"recipient":"江佳","desk":"营业部"},{"recipient":"江佳","desk":"总账"},
                             {"recipient":"季卓","desk":"店长室"}])
    v.equal("工作簿编送结束",finish_task(v,job)["status"],"done")
    letters = v.get("forms/deliveries",**outlet,task=job["id"])["items"]
    v.equal("同名两人按收件岗分别出单", sorted(d["desk"] for d in letters),
            sorted(["营业部","总账","店长室"]),issue="CORE-322")
    desk = next(d for d in letters if d["desk"]=="店长室")
    route = "forms/deliveries/"+desk["id"]
    received = v.post(route+"/open",**outlet)
    v.equal("取件保留原定稿号并记为已阅",[received["issue"],received["state"]],[later["id"],"seen"])
    v.equal("附件列印票数和净销售与补刊一致", sales_amount(received["attachment"]["content"]),
            [final["tickets"],final["net"]])
    extra = v.post(route+"/forward",**outlet,recipient="崔华",desk="片区")
    v.equal("转阅沿用同一附件",extra["document"],desk["document"])
    v.post(route+"/reply",**outlet,operator="季卓",action="sign",memo="与交班表一致")
    return_page = "forms/deliveries/"+extra["id"]
    v.post(return_page+"/remind",**outlet)
    returned = v.post(return_page+"/reply",**outlet,operator="崔华",action="return",memo="请加盖部门章")
    v.equal("催签记录和退回意见同时保留", [returned["reminded"],returned["state"],returned["answer"]],
            [1,"returned","请加盖部门章"])
    summary = v.get("forms/delivery-summary",**outlet,issue=later["id"])["totals"]
    v.equal("签回和退件分别汇总",[summary["signed"],summary["returned"],summary["pending"]],
            [1,1,len(letters)-1])


@case("sales-format", "营运部并行审两版品类表，核对同日跨品类一票的小计", 8, "workbooks")
def formats(v: Visit):
    store = "CN05"
    outlet = {"store_id":store}
    sheet = v.get("forms/templates/manager", **outlet)["sheets"][0]
    v.start(store)
    operator = "营业会议临柜"
    goods = [line(FIRST),line("P000005")]
    bill = v.price(goods,store)
    receipt = v.post("orders",**outlet,operator=operator,lines=goods,
                     payments=[{"method":"card","amount":bill["net"]}])
    v.finish(store)
    copy = v.post("forms/definitions",**outlet,form={"sheets":[sheet],"title":"营业会议复核表"})
    design = "forms/definitions/"+copy["ref"]
    sheet.update(dimensions=["day","category"],groups=["day"])
    edited = v.post(design+"/revise",**outlet,form={"sheets":[sheet],"title":"营业会议复核表（分日）"})
    v.post(design+"/review",**outlet,revision=edited["revision"],decision="approve",operator="主任")
    try:
        v.post(design+"/review",**outlet,revision=copy["revision"],decision="approve",operator="副主任")
    except RequestFailed as error:
        if not 400<=error.code<500:
            raise
    published = [r for r in v.all_items("forms/definitions",**outlet,state="published") if r["ref"]==copy["ref"]]
    v.equal("旧稿后到不能顶替新稿",[r["revision"] for r in published],[edited["revision"]],issue="CORE-321")
    proof = v.post("forms/preview",**outlet,definition=copy["ref"],revision=edited["revision"],
                   values={"range":"today","operator":operator})
    data = proof["sheets"][0]
    v.equal("两品类实销合计",data["totals"]["net"],receipt["net"])
    v.equal("整表按小票计一单",data["totals"]["tickets"],1)
    parts = [r["data"] for r in data["lines"] if r["kind"]=="group"]
    v.equal("日小计实销金额",[r["net"] for r in parts],[receipt["net"]])
    v.equal("日小计同样按小票去重",[r["tickets"] for r in parts],[1],issue="CORE-319")
