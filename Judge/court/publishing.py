"""卖场交接、中心归档、柜台试用与点收。"""

from .scenarios import Visit, case, line


def open_book(v, store, label, numbers, size=500):
    book = v.post("register/booklets", store_id=store, family="item", title=label,
                  criteria={"numbers": numbers}, part_rows=size)
    return "register/booklets/" + book["id"]


def register_book(v, store, path):
    result = v.post(path + "/deliver", store_id=store)
    if result["central"]["pending"]:
        v.post(path + "/assent", store_id=store, memo="营业部复核")
    return v.post(path + "/issue", store_id=store, memo="与样张一致")


@case("edition-rollout", "交错递送资料卷，回收分店旧号并分柜试价", 9, "publishing")
def issue_counter(v: Visit):
    store = "CN06"
    sku = "P000001"
    selection = [sku, "P000002", "P000003"]
    where = {"store_id": store}
    desk = {**where, "desk": "dairy", "family": "item"}
    before = v.get("products/" + sku, **where)["price"]
    proposed = before + 135
    old = v.post("register/formats/jf-goods/export", criteria={"numbers": selection}, **where)
    preview = v.post("register/formats/jf-goods/inspect", data=old["data"], **where)
    v.equal("旧表换读三件", [row["record"]["sku"] for row in preview["items"]], selection)
    first = open_book(v, store, "冷藏陈列区", selection, 2)
    partial = v.post(first + "/deliver", parts=[2], **where)
    v.equal("第二卷单独收件", partial["central"]["received"], 1)
    v.equal("待收余卷", partial["status"], "delivering")
    completed = register_book(v, store, first)
    v.equal("两卷收讫", [r["received"] for r in completed["parts"]], [2, 1])
    second = open_book(v, store, "货架牌补印", [sku])
    v.post(second + "/correct", **where, line=1, fields={"price": proposed}, memo="冷柜试价")
    v.post(second + "/deliver", **where)
    change = v.get(second + "/review/1", **where)
    v.equal("原价和新价", change["changes"]["price"], {"old": before, "new": proposed})
    v.post(second + "/review/1", action="amend", memo="仅更正试价", **where)
    v.post(second + "/issue", memo="会签", **where)
    slip = v.post("register/booklets", profile="jf-goods", data=old["data"], file_name="冷藏部.csv", **where)
    register_book(v, store, "register/booklets/" + slip["id"])
    current = v.get("register/resolve", family="item", code=sku, **where)
    card = v.get("register/objects/" + str(current["object_id"]), **where)
    v.equal("归并旧号后保留两处来源", sorted(r["source"] for r in card["identities"]), ["chain", "jf-goods"])
    v.equal("归并未冲掉最近试价", card["body"]["price"], proposed)
    v.equal("修订过一次", card["revision"], 2)
    v.post("editions/desks", title="冷柜", **desk)
    package = v.post("editions/packs", part_size=2, **desk)
    path = "editions/packs/" + package["id"]
    v.post(path + "/receive", parts=[1], **where)
    inbox = v.post(path + "/receive", **where)
    v.equal("接完余卷", inbox["remaining"], 0)
    installed = v.post(path + "/install", hold_receipt=True, **where)
    v.equal("已装订但待签回", len(v.get("editions/status", **desk)["receipts"]), 1)
    v.post("editions/receipts/" + installed["receipt"] + "/send", **where)
    status = v.get("editions/status", **desk)
    v.equal("签回后两边所列资料一致", status["last_release"], status["central"]["confirmed_no"])
    v.equal("在柜主档数", status["stock"]["objects"], len(selection))
    route = v.post("pilots", name="冷藏试用", desk="dairy", services=[{"family": "item"}],
                   rules=[{"kind": "number", "values": [sku]}], **where)
    path = "pilots/" + route["id"]
    basket = [line(sku)]
    v.start(store)
    v.post(path + "/phase", state="shadow", reason="试价前先对照", **where)
    original = v.pay(basket, store=store)
    v.equal("并行期实际按原价", original["gross"], before)
    v.post(path + "/phase", state="pilot", reason="柜长签发", **where)
    issued = v.pay(basket, store=store)
    v.equal("试用期实际用新价", issued["gross"], proposed)
    v.finish(store)
    traffic = v.get(path + "/activity", **where)
    v.equal("多次取号只成交两次", traffic["tickets"], 2)
    v.equal("按小票勾稽试价", traffic["net"], original["net"] + issued["net"])
    inquiry = v.post(path + "/surveys", **where, scope="installed")
    survey = "surveys/" + inquiry["id"]
    gap = v.get(survey + "/questions", local_no=sku, field="price", **where)["items"][0]
    v.equal("点收到调价项目", [gap["source"], gap["proposal"]], [before, proposed])
    for action in ("assigned", "reissue"):
        result = v.post(survey + "/remedy", positions=[gap["position"]], action=action,
                        responsible="品类部", memo="按原价补交", **where)
    count = v.get(survey + "/questions", local_no=sku, **where)["total"]
    progress = v.get(survey + "/progress", **where)
    row = next(r for r in progress["items"] if r["local_no"] == sku)
    v.equal("先转办再补交共两次", row["actions"], 2)
    v.equal("跟踪时同一事项不因送办次数增加", row["questions"], count, issue="CORE-355")
    extra = v.get("register/booklets/" + result["references"][0], **where)
    v.equal("补交簿保留点收依据", extra["label"], inquiry["id"])
    v.post(path + "/phase", state="closed", reason="完成试价", **where)
    v.equal("结束后复原", v.price(basket, store=store)["gross"], before)
@case("expiry-desk", "按营业日核对双件装号，查柜面与中心的有效期", 9, "publishing")
def last_day(v: Visit):
    store = "CN05"
    where = {"store_id":store}
    sku = "P000002"
    date = v.get("status", **where)["business_date"]
    path = open_book(v, store, "短期包装", [sku])
    register_book(v, store, path)
    subject = v.get("register/resolve", family="item", code=sku, **where)
    alias = "TRY-288"
    v.post("register/objects/%s/aliases" % subject["object_id"], code=alias, channel="package",
           starts=date, ends=date, factor=2, **where)
    by_day = v.get("register/aliases", family="item", q=alias, as_of=date, **where)
    v.equal("限当日的包装号在清单中", by_day["total"], 1)
    scan = v.post("register/resolve", family="item", codes=[alias], as_of=date, **where)[alias]
    v.equal("中心当天查号", (scan or {}).get("local_no"), sku, issue="CORE-343")
    first = v.post("editions/update", desk="bakery", hold_receipt=True, **where)
    found = v.get("editions/lookup", desk="bakery", code=alias, as_of=date, **where)
    v.equal("柜面查号与包装数量", [found["local_no"], found["factor"]], [sku,2])
    path = open_book(v, store, "新增鲜奶", ["P000001"])
    register_book(v, store, path)
    following = v.post("editions/update", desk="bakery", **where)
    v.post("editions/receipts/%s/send" % first["receipt"], **where)
    current = v.get("editions/status", desk="bakery", **where)
    v.equal("补回单未拆掉新册", current["last_release"], following["position"])
    v.equal("补签旧件后仍以新册为准", current["central"]["confirmed_no"],
            following["position"], issue="CORE-351")


@case("foreign-sheets", "关西柜组从两台设备导出相同品项并读回", 9, "publishing")
def import_sheets(v: Visit):
    sku = "P000001"
    where = {"store_id":"JP03"}
    base = v.get("products/" + sku, **where)
    for profile, title in (("osaka","商品部"),("mall-price","专柜")):
        path = "register/formats/" + profile
        file = v.post(path + "/export", criteria={"numbers":[sku]}, **where)
        result = v.post(path + "/inspect", data=file["data"], **where)
        product = result["items"][0]["record"]
        v.equal(title+"原主货号", product["sku"], sku)
        v.equal(title+"回读件数", result["count"], 1)
        v.equal(title+"日元售价", product["price"], base["price"],
                issue="CORE-344" if profile=="mall-price" else "")
