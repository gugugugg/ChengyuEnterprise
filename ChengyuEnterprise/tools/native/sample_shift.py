"""值班经理的夜班轮候、交接和回执纸带。"""

from .samples import take


def _jobs(book, *keys):
    for index, job in enumerate(book.data("overnight")["jobs"], 1):
        yield take({"seq": index, **job}, *keys)


def task_order(book):
    rows = list(_jobs(book, "id", "kind", "store_id", "priority", "seq"))
    return {"rows": [{**item, "age": 45} for item in rows]}


def dispatch_batch(book):
    return {
        **book.data("task-order"),
        "lanes": [
            {"name": "全体", "capacity": 3},
            {"name": "青禾路", "store_id": "CN01", "capacity": 2},
        ],
    }


def job_run(book):
    from foundation.job_pool import Job
    jobs = list(_jobs(book, *Job.__annotations__))
    return {"jobs": jobs, "workers": 3}


def port_report(book):
    return {"traces": [book.run("port-log")]}


def plan_window(book):
    from foundation.work_calendar import Order
    orders = list(_jobs(book, *Order.__annotations__))
    return book.part("plan-window", "overnight", orders=orders)


def compare_staff(book):
    plan = book.data("plan-window")
    positions = plan.pop("stations")
    assistance = {"name": "临时柜", "skills": ["paper", "voucher-list"], "rate": 3500}
    return {
        **plan,
        "options": [
            {"name": "常规", "stations": positions},
            {"name": "增开一岗", "stations": [*positions, assistance]},
        ],
    }


def plan_sheet(book):
    return {"plan": book.run("plan-window"), "reference": "PS-1211", "branch": "CN01"}


def relay_day(book):
    return {
        "terminal": "J01",
        "events": [
            {"action": "listen", "at": "2026-12-11T21:30:01",
             "store": "CN01", "route": "sale", "destination": "A-联营销账"},
            {"action": "record", "at": "2026-12-11T21:31:15",
             "store": "CN01", "route": "sale", "kind": "sale",
             "ticket": "A104", "amount": 6076, "operator": "U006"},
            {"action": "transfer", "at": "2026-12-11T21:31:40", "ticket": "A104"},
            {"action": "collect", "at": "2026-12-11T21:33:20", "destination": "A-联营销账"},
        ],
    }


def relay_sheet(book):
    return {"summary": book.run("relay-day"), "reference": "JL-1211"}


def tape_board(book):
    shift = book.data("overnight")
    return {**take(shift, "paper", "counter"), "created": shift["ends"], "summary": book.run("relay-day")}


def tape_write(book):
    source = book.data("tape-board")
    document = source["summary"]
    rows = []
    for ticket in document["host"]["receipts"]:
        rows.append({
            **take(ticket, "store", "ticket", "revision", "amount", "quantity"),
            "at": ticket["accepted"], "response": "Q000000001",
            "status": 1, "memo": "联营收款",
        })
    return {
        **take(source, "paper", "counter", "created"),
        "terminal": document["terminal"], "entries": rows,
    }


def tape_read(book):
    return take(book.run("tape-write"), "text", "encoding")


def tape_check(book):
    records = book.data("tape-write")
    return {**book.data("tape-read"), "terminal": records["terminal"], "documents": records["entries"]}


def job_totals(book):
    return {"shifts": [book.run("overnight")["relay"]]}


def service_level(book):
    return {
        "plans": [book.run("plan-window")],
        "targets": [
            {"kind": "member-offer", "seconds": 120},
            {"kind": "voucher-list", "seconds": 90, "cost_per_late": 35},
        ],
    }


def machine_time(book):
    return {"plans": [book.run("plan-window")], "rounding": 10}


def station_load(book):
    return book.part("station-load", "overnight", plans=[book.run("plan-window")], interval=300)
