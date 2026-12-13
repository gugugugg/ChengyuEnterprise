"""跨地区经营、报表、偏好设置和交班后再营业。"""

from __future__ import annotations

import csv
from datetime import date, datetime, timedelta
from io import StringIO
from decimal import Decimal, ROUND_HALF_UP
from zoneinfo import ZoneInfo

from .accounts import balanced
from .commerce import office_ledger
from .scenarios import DEFAULT, FIRST, WEIGHED, Visit, case, line
from .supply import HUB


def displayed_total(text, heading):
    amount = next(row[len(heading):] for row in text.splitlines() if row.startswith(heading))
    number = Decimal(amount.split()[0].replace(",", "").strip("¥￥$"))
    return format(number.normalize(), "f")


def regional_sale(v, store, currency):
    day = v.get("status", store_id=store)["business_date"]
    v.start(store=store)
    product = v.get("products/" + FIRST, store_id=store)
    amount = product["price"]
    form = [line(FIRST, 2000)]
    offer = v.price(form, store=store)
    ticket = v.pay(form, store=store, method="card")
    detail = v.register(ticket["id"], store)
    v.equal(store + " 币种", detail["currency"], currency)
    v.equal(store + " 报价使用当前地区档案", offer["gross"], amount * 2)
    v.equal(store + " 支付与门店报价一致", detail["net"], offer["net"])
    slip = v.get(f"orders/{ticket['id']}/receipt", store_id=store)
    divisor = Decimal(1 if currency == "JPY" else 100)
    total = format((Decimal(ticket["net"]) / divisor).normalize(), "f")
    issue = "JUDGE-012" if currency == "JPY" else ""
    v.equal(store + " 小票合计按当地币种展示", displayed_total(slip["text"], "合计"), total,
            issue=issue, detail=slip["text"])
    paper = v.post("devices/print", store_id=store, order_id=ticket["id"], copies=1)
    v.equal(store + " 柜台补打与实际收款面额相同", displayed_total(paper["text"], "合计"), total,
            issue=issue, detail=paper["text"])
    v.equal(store + " 交易及时归入当地营业日", detail["business_date"], day)
    balanced(v, ticket["id"], store + " 异地销售", store=store)
    refund = v.refund(ticket, form, store=store, method="original")
    v.equal(store + " 退款币种", refund["currency"], currency)
    v.equal(store + " 撤销全单净额为零", refund["amount"], ticket["net"])
    note = v.get(f"refunds/{refund['id']}/slip", store_id=store)
    v.equal(store + " 退款凭证保留原付款面额", displayed_total(note["text"], "退款合计"),
            total, detail=note["text"])
    balanced(v, refund["id"], store + " 当日退款", store=store)
    preview = v.get("finance/preview", store_id=store, period="day", date=day)
    v.equal(store + " 结账预览中实收减退款等于净额", preview["sales"] - preview["refunds"], preview["net"])
    v.finish(store=store)


@case("market-day", "国内、日本和美国门店按当地日历处理业务", 7, "regions")
def regional_day(v: Visit):
    baseline = v.get("status")
    stores = {x["id"]: x for x in baseline["stores"]}
    zone_date = datetime.fromisoformat(baseline["local_time"])
    for location in ("CN01", "JP01", "US01"):
        state = v.get("status", store_id=location)
        v.equal(location + " 营业日", state["business_date"],
                zone_date.astimezone(ZoneInfo(stores[location]["zone"])).date().isoformat())
        v.equal(location + " 工作台实际门店", state["store_id"], location)
    regional_sale(v, "JP01", "JPY")
    regional_sale(v, "US01", "USD")


@case("yen-change", "顾客用千元日钞支付，核对实收、找零和交班现金", 7, "regions")
def yen_change(v: Visit):
    store = "JP02"
    initial = v.start(store)
    sale = v.pay([line(FIRST, 2000)], store=store, payments=[{"method": "cash", "amount": 1000}])
    voucher = v.get(f"orders/{sale['id']}/receipt", store_id=store)
    text = voucher["text"]
    v.equal("日元找零按实收减应收", sale["change"], 1000 - sale["net"])
    v.equal("顾客联的应收、实付及找零均按日元原值列印",
            [displayed_total(text, key) for key in ("合计", "现金", "找零")],
            [str(sale["net"]), "1000", str(sale["change"])], issue="JUDGE-012", detail=text)
    closed = v.finish(store)
    v.equal("交班点钞只增加一笔实际营业款", closed["expected_cash"] - initial["opening"], sale["net"])


@case("cross-store", "同币种跨店退回，复核两家门店的履历与钱箱", 7, "regions")
def cross_store(v: Visit):
    v.start(store=DEFAULT)
    source = v.pay([line(FIRST, 2000)], method="cash")
    src = v.finish()
    other = "CN02"
    target = v.start(store=other)
    refund = v.refund(source, [line(FIRST)], store=other, method="cash")
    final = v.finish(store=other)
    v.equal("服务门店保留原门店来源", refund["sale_store"], DEFAULT)
    v.equal("服务门店独立承担退款", refund["store_id"], other)
    v.equal("原班次没有一次额外退款", v.get(f"shifts/{src['id']}/summary",
                                     store_id=DEFAULT)["refunds"], 0)
    v.equal("服务门店钱箱扣除实退", final["expected_cash"], target["opening"] - refund["amount"])
    v.equal("原单累计退回金额", v.register(source["id"])["refunded"], refund["amount"])


@case("currency-service", "外币小票尝试在境内办理售后", 7, "regions")
def cross_currency(v: Visit):
    v.start(store="US02")
    sale = v.pay([line()], store="US02", method="card")
    v.finish(store="US02")
    v.start()
    v.rejects("异币种退款交还原营业地", f"orders/{sale['id']}/refund", store_id=DEFAULT,
              lines=[line()], reason="核对门店", method="cash")
    v.equal("不扣境内营业款", v.get("shift", store_id=DEFAULT)["refunds"], 0)
    v.finish()
    v.start(store="US02")
    v.equal("原地可继续退货", v.refund(sale, [line()], store="US02", method="original")["amount"],
            sale["net"])
    v.finish(store="US02")


@case("regional-pickup", "海外门店自提称重品，柜台、集团、仓库按本地营业日入账", 7, "regions")
def regional_pickup(v: Visit):
    for store in ("JP01", "US01"):
        region = v.get("status", store_id=store)
        shop, day = region["store"], region["business_date"]
        depot, currency = shop["warehouse_id"], shop["currency"]
        ordered = [line(FIRST, 2000), line(WEIGHED, 875)]
        quote = v.price(ordered, store=store)
        prior = v.stock(WEIGHED, depot)
        v.post("online/register-upload", store_id=store)
        count, sales_before = office_ledger(v, store, "sale", day)
        order = v.post("web-orders", store_id=store, delivery="pickup", recipient="刘善", phone="15500001887",
                       lines=ordered)
        key = order["id"]
        v.equal(store + " 到店自提采用所在地价格和币别",
                [order["warehouse_id"], order["currency"], order["net"]], [depot, currency, quote["net"]])
        for stage in ("pay", "pick", "ship", "complete"):
            data = {"method": "card"} if stage == "pay" else {}
            v.post(f"web-orders/{key}/{stage}", store_id=store, **data)
        match = v.get("online/compare/" + key, store_id=store)
        v.equal(store + " 集团、门店和仓库的交付数量相符", match["differences"], [])
        ticket = v.register(match["invoice"], store=store)
        v.equal(store + " 当地原销售记录与线上自提一致",
                [ticket["business_date"], ticket["currency"], ticket["net"]], [day, currency, quote["net"]])
        v.post("online/register-upload", store_id=store)
        entries, sales_after = office_ledger(v, store, "sale", day)
        v.equal(store + " 总部收银簿按本地日入一笔，不进行二次换算",
                [entries - count, sales_after - sales_before], [1, quote["net"]])
        after = v.stock(WEIGHED, depot)
        v.equal(store + " 凭单扣减本地库存并释放预留",
                [prior["on_hand_milli"] - after["on_hand_milli"],
                 after["reserved_milli"] - prior["reserved_milli"]], [875, 0])
        balanced(v, key, store + " 线上交付", store=store)


@case("fx-statement", "复核日元和美元结算换算并锁定确认值", 7, "regions")
def settlements(v: Visit):
    periods = {}
    rows = [("JP03", "JPY", "0.048210"), ("US03", "USD", "7.136400")]
    for store, currency, rate in rows:
        day = v.get("status", store_id=store)["business_date"]
        posted = v.post("fx/rates", store_id=store, currency=currency, date=day, rate=rate,
                        stream="report", source="集团结算处")
        v.start(store=store)
        ticket = v.pay([line(FIRST, 3000)], method="card", store=store)
        v.finish(store=store)
        v.post("sync/run", store_id=store)
        monthly = v.get("finance/preview", store_id=store, period="month", date=day)
        draft = v.post("settlements", store_id=store, month=day[:7])
        v.equal(store + " 结算净额与门店月度预览一致", draft["net"], monthly["net"])
        factor = Decimal(100 if currency == "JPY" else 1)
        cny = int((Decimal(draft["net"]) * Decimal(str(draft["exchange_rate"])) * factor)
                  .quantize(Decimal(1), rounding=ROUND_HALF_UP))
        v.equal(currency + " 结算单币种", draft["currency"], ticket["currency"])
        v.equal(store + " 结算按报送用途选择已发布牌价",
                [draft["rate_id"], draft["exchange_rate"]], [posted["id"], posted["rate"]])
        v.equal(store + " 本期逐日、分渠道与汇总金额无差异", draft["differences"], [])
        v.equal(currency + " 结算按人民币分记帐", draft["cny_net"], cny)
        path = "settlements/" + draft["id"]
        signed = v.post(path + "/confirm", store_id=store)
        periods.setdefault(signed["month"], {})[store] = signed
        first_copy = v.get(path + "/print", store_id=store)["text"]
        register = v.all_items(path + "/register", store_id=store, day=day)
        recorded = next(row for row in register if row["id"] == ticket["id"])
        v.equal(store + " 可按原销售单查回本地日和原币金额", [recorded["day"], recorded["net"]],
                [day, ticket["net"]])
        v.equal(store + " 结算已确认", signed["status"], "confirmed")
        v.equal(store + " 确认金额与底稿一致", signed["cny_net"], draft["cny_net"])
        first = date.fromisoformat(day).replace(day=1)
        next_month = (first + timedelta(days=32)).replace(day=1)
        updated = format(Decimal(rate) + Decimal("0.000900"), ".6f")
        v.post("fx/rates", store_id=store, currency=currency, date=next_month.isoformat(), rate=updated,
               stream="report", source="次月集团结算处")
        saved = v.get("settlements", store_id=store, month=day[:7])["items"]
        period = next(item for item in saved if item["id"] == signed["id"])
        fields = ("month", "currency", "net", "exchange_rate", "cny_net", "status")
        v.equal(store + " 录入次月汇率后已确认的本期结算保持原值",
                {k: period[k] for k in fields}, {k: signed[k] for k in fields})
        v.post("fx/rates", store_id=store, currency=currency, date=day, rate=updated, stream="report",
               source="财务校对", reason="补收当日修订牌价")
        changes = v.get(path + "/compare", store_id=store)
        v.truth(store + " 新旧口径对照能看出牌价变化",
                any(c.get("field") == "exchange_rate" for c in changes["changes"]))
        latest = v.get(path, store_id=store)
        v.equal(store + " 修改本期牌价不改变已确认单的结算口径",
                {k: latest[k] for k in fields}, {k: signed[k] for k in fields})
        v.equal(store + " 重印结算单仍使用签发当时数据", v.get(path + "/print", store_id=store)["text"],
                first_copy)
        reference = v.get("fx/rates/" + posted["id"], store_id=store)
        v.truth(store + " 被替代的牌价仍可追到已经签发的月结单",
                any(row["id"] == signed["id"] for row in reference["documents"]))
    for month, branches in periods.items():
        summary = v.post("group/preview", store_id=DEFAULT, month=month, branches=list(branches))
        v.equal(month + " 集团接收已确认的提报门店，不含其他分店",
                sorted(row["store_id"] for row in summary["outlets"]), sorted(branches))
        v.equal(month + " 合并预览按原签发值汇总，不按修订牌价重估",
                summary["net"], sum(row["cny_net"] for row in branches.values()))
        progress = v.get("group/progress", store_id=DEFAULT, month=month)
        signed_values = {row["id"]: row["cny_net"] for row in progress["outlets"] if row["id"] in branches}
        v.equal(month + " 进度表逐店金额与报送单相符", signed_values,
                {shop: row["cny_net"] for shop, row in branches.items()})


@case("late-credit", "美国店确认月结后收到同日客退，核对已签附件和实时差异", 7, "regions")
def late_credit(v: Visit):
    store = "US02"
    day = v.get("status", store_id=store)["business_date"]
    v.start(store)
    sale = v.pay([line(FIRST, 3000)], store=store, method="card")
    v.finish(store)
    v.post("sync/run", store_id=store)
    draft = v.post("settlements", store_id=store, month=day[:7])
    path = "settlements/" + draft["id"]
    approved = v.post(path + "/confirm", store_id=store)
    extract = v.all_items(path + "/register", store_id=store)
    v.equal("确认时销售和退款附件合计等于本店月结净额",
            sum(row["net"] for row in extract), approved["net"])
    v.start(store)
    reversal = v.refund(sale, [line(FIRST)], store=store, method="original")
    v.finish(store)
    v.post("sync/run", store_id=store)
    live = v.post("settlements/preview", store_id=store, month=day[:7])
    v.equal("实时月结预览反映补登的退货", live["net"], approved["net"] - reversal["amount"])
    diff = v.get(path + "/compare", store_id=store)
    v.truth("历史和当前净额差异能追到新退款", any(
        row.get("field") == "net" and row["original"] - row["live"] == reversal["amount"]
        for row in diff["changes"]))
    snapshot = v.get(path, store_id=store)
    v.equal("已确认单头维持签发时净额", snapshot["net"], approved["net"])
    register = v.all_items(path + "/register", store_id=store)
    v.equal("已确认单据附件合计仍与签发值一致",
            sum(row["net"] for row in register), snapshot["net"], issue="JUDGE-013")
    v.equal("补登退款不覆盖原核准单据范围", sorted(row["id"] for row in register),
            sorted(row["id"] for row in extract), issue="JUDGE-013")


@case("daily-register", "两天两种美元汇率，按日折算后复核每笔原单", 7, "regions", controlled=True)
def daily_register(v: Visit):
    store = "US01"
    status = v.get("status", store_id=store)
    zone = ZoneInfo(status["store"]["zone"])
    today = date.fromisoformat(status["business_date"])
    first = (today.replace(day=1) + timedelta(days=32)).replace(day=1)
    expected = {}
    for n, rate in enumerate(("7.000000", "7.250000")):
        day = first + timedelta(days=n)
        clock = datetime(day.year, day.month, day.day, 14, tzinfo=zone)
        v.restart(clock=clock.isoformat())
        v.post("fx/rates", store_id=store, currency="USD", date=day.isoformat(), stream="report",
               rate=rate, region="US", source="当日折算单")
        v.start(store)
        sale = v.pay([line(FIRST, 2000)], store=store, method="card")
        v.finish(store)
        v.post("sync/run", store_id=store)
        booked = int((Decimal(sale["net"]) * Decimal(rate)).quantize(Decimal(1), rounding=ROUND_HALF_UP))
        expected[sale["id"]] = booked
    month = first.strftime("%Y-%m")
    daily = v.post("settlements", store_id=store, month=month, method="daily")
    path = "settlements/" + daily["id"]
    signed = v.post(path + "/confirm", store_id=store)
    v.equal("逐日折算应保留两个营业日", len(signed["days"]), 2)
    v.equal("每日汇总按各自的报送牌价计算", [row["cny_net"] for row in signed["days"]], list(expected.values()))
    v.equal("逐日折算合计等于本月两天的折合金额之和", signed["cny_net"], sum(expected.values()))
    details = v.get(path + "/register", store_id=store)["items"]
    v.equal("清册的每笔折合金额与对应营业日一致", {r["id"]: r["base_net"] for r in details},
            expected, issue="JUDGE-014")
    v.equal("仅用银行卡收款时，唯一渠道的折合金额与单头一致",
            sum(item["cny_net"] for item in signed["channels"]), signed["cny_net"], issue="JUDGE-014")


@case("budget-roundtrip", "十二家门店跨年预算导出、调班并重新提交", 7, "regions")
def budget_roundtrip(v: Visit):
    status = v.get("status", store_id=DEFAULT)
    year = date.fromisoformat(status["business_date"]).year
    shops = status["stores"]
    start = {"store_id": DEFAULT, "fiscal_year": year, "first_month": 4}
    draft = v.post("budgets", name="门店人力与营业目标", **start)
    path = "budgets/" + draft["scheme"]
    rate = {"CNY": "1.000000", "USD": "7.100000", "JPY": "0.047000"}
    receipt = {"CNY": 3250, "USD": 770, "JPY": 840}
    expected_net = 0
    entries = []
    for shop in shops:
        currency = shop["currency"]
        factor = Decimal(rate[currency]) * (100 if currency == "JPY" else 1)
        for offset in range(12):
            years, month = divmod(offset + 3, 12)
            period = f"{year + years}-{month + 1:02d}"
            count = 7300 if month in (0, 11) else 6400
            amount = count * receipt[currency]
            expected_net += int((Decimal(amount) * factor).quantize(Decimal(1), rounding=ROUND_HALF_UP))
            entries.append({"branch": shop["id"], "period": period, "exchange_rate": rate[currency],
                            "transactions": count, "net": amount, "margin": amount * 3 // 10,
                            "overhead": amount // 5, "visitors": count * 2, "minutes": count * 5})
    posted = v.post(path + "/rows", store_id=DEFAULT, rows=entries)
    v.equal("跨年预算从四月连续排到次年三月", [posted["start_month"], posted["end_month"]],
            [f"{year}-04", f"{year + 1}-03"])
    v.equal("每店每月各一条，外币金额按预算牌价折合到分",
            [posted["totals"][key] for key in ("shops", "periods", "net")],
            [len(shops), len(entries), expected_net])
    file = v.get(path + "/file", store_id=DEFAULT)
    table = list(csv.DictReader(StringIO(file["text"].lstrip("\ufeff"))))
    v.equal("整年导出跨过第一页仍覆盖所有店月",
            [len(table), len({(row["门店"], row["月份"]) for row in table})], [len(entries)] * 2)
    last = next(row for row in table if row["门店"] == "US03" and row["月份"] == posted["end_month"])
    last["排班分钟"] = str(int(last["排班分钟"]) + 300)
    output = StringIO()
    writer = csv.DictWriter(output, fieldnames=table[0])
    writer.writeheader()
    writer.writerows(table)
    revised = v.post("budgets", name="末月加班复核", **start)
    target = "budgets/" + revised["scheme"]
    updated = v.post(target + "/import", store_id=DEFAULT, text=output.getvalue())
    v.equal("只增加一个店月的排班不改变全年销售和费用", updated["totals"], posted["totals"])
    for doc, change in ((path, 0), (target, 300)):
        item = v.get(doc + "/rows", store_id=DEFAULT, branch="US03", period=posted["end_month"])
        v.equal("原稿排班保留" if doc == path else "导入末页的加班时间生效",
                [item["total"], item["items"][0]["minutes"]], [1, 6400 * 5 + change])


def sales(v, group, store=DEFAULT, period=None):
    today = period or v.get("status", store_id=store)["business_date"]
    return v.get("reports/sales", store_id=store, group=group, to=today, **{"from": today})


@case("rollups", "同一小票的销售与部分退货按多个维度核对", 8, "analysis")
def rollups(v: Visit):
    groups = ["day", "category", "sku", "operator", "method"]
    day = v.get("status")["business_date"]
    initial = {group: sales(v, group, period=day)["totals"] for group in groups}
    v.start()
    sold = v.pay([line(FIRST), line("P000008"), line("P000002")], method="card")
    back = v.refund(sold, [line("P000008")], method="original")
    v.finish()
    for group in groups:
        report = sales(v, group, period=day)
        totals = report["totals"]
        start = initial[group]
        v.equal(group + " 新增销售额", totals["sales"] - start["sales"], sold["net"])
        v.equal(group + " 新增退款额", totals["refunds"] - start["refunds"], back["amount"])
        v.equal(group + " 增量净额", totals["net"] - start["net"], sold["net"] - back["amount"])
        v.equal(group + " 明细净额合计核对总计", sum(x["net"] for x in report["rows"]), totals["net"])
        v.equal(group + " 总计只增加一张交易小票", totals["tickets"] - start["tickets"], 1)


@case("stock-statistics", "核对仓库库存报表的分类、可用和锁定数量", 8, "analysis")
def stock_statistics(v: Visit):
    report = v.get("reports/inventory", warehouse_id=HUB)
    v.equal("库存报表选中仓库", report["warehouse_id"], HUB)
    for field in ("on_hand_milli", "blocked_milli", "reserved_milli", "products"):
        key = "qty_milli" if field == "on_hand_milli" else field
        total = sum(row[key] for row in report["rows"])
        v.equal("分类小计与仓库概况核对 " + field, total, v.get("stock/overview", warehouse_id=HUB)[field])
    residual = sum(abs(x["qty_milli"] - x["reserved_milli"] - x["blocked_milli"] - x["available_milli"])
                   for x in report["rows"])
    v.equal("逐类可售与占用核对", residual, 0)


@case("receipt-settings", "更新门店小票设置，其他店保持自己的样式", 9, "preferences")
def receipt_settings(v: Visit):
    initial = v.get("settings", store_id=DEFAULT)
    sibling = v.get("settings", store_id="CN02")
    fields = {"receipt_title": "江湾百货顾客联", "footer": "凭本联至服务台办理售后",
              "show_tax": False, "low_stock": True, "auto_print": False}
    v.post("settings", store_id=DEFAULT, **fields)
    saved = v.get("settings", store_id=DEFAULT)
    unchanged = v.get("settings", store_id="CN02")
    for key, value in fields.items():
        v.equal("门店偏好 " + key, saved[key], value)
        v.equal("相邻门店不受影响 " + key, unchanged[key], sibling[key])
    v.post("settings", store_id=DEFAULT, **{k: initial[k] for k in fields})


@case("till-settings", "终端重启后恢复本店收银偏好", 9, "preferences", controlled=True)
def settings_restart(v: Visit):
    old = v.get("settings", store_id=DEFAULT)
    expected = {"auto_print": not old["auto_print"], "show_tax": not old["show_tax"]}
    v.post("settings", store_id=DEFAULT, **expected)
    v.restart()
    saved = v.get("settings", store_id=DEFAULT)
    for key, value in expected.items():
        v.equal("重启后读回 " + key, saved[key], value)
    v.post("settings", store_id=DEFAULT, **{k: old[k] for k in expected})
