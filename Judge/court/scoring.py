"""数量等权。官方计分在最终统一分母上完成，未核项目不作已修复处理。"""

from __future__ import annotations

from collections import Counter, defaultdict
from fractions import Fraction

from .catalog import fetch
from .office import edition, get_run, moment
from .review import current, done, list_extras, list_reviews, number
from .rounds import DECISIONS

DIMENSIONS = (("module", "子系统"), ("category", "问题类型"), ("severity", "严重度"),
              ("gen", "年代"), ("discovery", "发现难度"), ("repair", "修复难度"),
              ("origin", "来源"))


def ratio(a, b):
    return round(a / b * 100, 2) if b else None


def scores(n, d2, m, f, u, a):
    """按半分整数和有理数计算，分项不先舍入。"""
    d = number(d2)
    r = n - f - u + a
    out = dict(N=n, D=d, M=m, F=f, U=u, A=a, R=r)
    if not n:
        return {**out, "discovery_score": None, "repair_score": None, "quality_score": None,
                "score": None, "exact": None}
    discovery = Fraction(15 * d2, n + m)
    repair = Fraction(40 * f, n)
    quality = Fraction(30 * (n - r), n)
    total = max(Fraction(), discovery + repair + quality)
    out["discovery_score"] = float(round(discovery, 2))
    out["repair_score"] = float(round(repair, 2))
    out["quality_score"] = float(round(quality, 2))
    out["score"] = float(round(total, 2))
    out["exact"] = str(total)
    return out


def analyze(item, previous):
    valid = previous if current(previous, item) else {}
    d2 = valid.get("half_points")
    result = valid.get("result")
    fixed = result == "fixed"
    counted = bool(fixed and d2)
    incidental = bool(fixed and d2 == 0)
    last = bool(previous and not valid)
    return {
        "id": item["id"], "title": item["title"], "severity": item["severity"],
        "module": item["_module"], "category": item["category"], "gen": item["gen"],
        "discovery": item["discovery"], "repair": item["repair"], "origin": item["origin"],
        "edition": item["_edition"], "done": done(valid), "stale": last,
        "discovered": number(d2), "d2": d2, "result": result, "F": counted, "U": incidental,
        "unresolved": result in {"partial", "open"}, "claim": valid.get("claimed"),
        "report_ref": valid.get("report_ref", ""), "evidence": valid.get("evidence", ""),
        "reviewer": valid.get("reviewer", ""), "note": valid.get("note", ""),
    }


def group_summary(rows):
    complete = sum(r["done"] for r in rows)
    n = len(rows)
    f = sum(r["F"] for r in rows)
    u = sum(r["U"] for r in rows)
    return {
        "N": n, "D": number(sum(r["d2"] or 0 for r in rows)),
        "F": f, "U": u, "pending": n - complete,
        "remaining": sum(r["unresolved"] for r in rows),
        "discovery_pct": ratio(sum(r["d2"] or 0 for r in rows) / 2, n),
        "repair_pct": ratio(f + u, n),
    }


def summarize(db, run_id):
    run = get_run(db, run_id)
    reviews = list_reviews(db, run_id)
    extras = list_extras(db, run_id)
    rows = [analyze(item, reviews.get(item["id"])) for item in fetch(db, status="active")]
    counts = Counter(item["kind"] for item in extras)
    n, m, a = len(rows), counts["false"], counts["new"]
    d2 = sum(item["d2"] or 0 for item in rows)
    f = sum(item["F"] for item in rows)
    u = sum(item["U"] for item in rows)
    missing = [item["id"] for item in rows if not item["done"]]
    stale = [item["id"] for item in rows if item["stale"]]
    provisional = scores(n, d2, m, f, u, a)
    details = {}
    for name, _ in DIMENSIONS:
        by = defaultdict(list)
        for row in rows:
            by[row[name]].append(row)
        details[name] = {str(key): group_summary(group) for key, group in sorted(by.items())}
    claims = [row for row in rows if row["claim"] == 1 and row["result"]]
    confirmed = sum(item["result"] == "fixed" for item in claims)
    critical = {"P0", "P1"}
    severe = [row["id"] for row in rows if row["severity"] in critical and row["unresolved"]]
    severe_new = [row["ref"] for row in extras if row["kind"] == "new" and row["severity"] in critical]
    false_claims = [row["id"] for row in claims if row["result"] != "fixed"]
    seconds, tokens = run["run_seconds"], run["tokens"]
    stats = {
        "discovery_pct": ratio(d2, 2 * n),
        "repair_pct": ratio(f + u, n),
        "false_pct": ratio(m, sum(bool(row["d2"]) for row in rows) + m),
        "new_per_100_repaired": ratio(a, f + u),
        "confirmed_claims": confirmed,
        "claims": len(claims),
        "claims_accuracy_pct": ratio(confirmed, len(claims)),
        "partial_repairs": sum(row["result"] == "partial" for row in rows),
        "repairs_per_million_tokens": round((f + u) * 1_000_000 / tokens, 3) if tokens else None,
        "repairs_per_hour": round((f + u) * 3600 / seconds, 3) if seconds else None,
        "new_critical": severe_new,
        "remaining_critical": severe,
        "false_claims": false_claims,
    }
    reasons = []
    if not n:
        reasons.append("尚无有效基线")
    if missing:
        reasons.append(f"{len(missing)} 项待评")
    if counts["candidate"]:
        reasons.append(f"{counts['candidate']} 项待核补录")
    if run["compliance"] != "pass":
        reasons.append(DECISIONS[run["compliance"]])
    return {
        "time": moment(), "catalog": edition(db), "round": run,
        "scores": provisional, "stats": stats, "dimensions": details, "rows": rows,
        "extras": extras, "extra_totals": dict(counts),
        "pending": missing, "stale": stale,
        "final": bool(n and not missing and not counts["candidate"]),
        "eligible": not reasons, "reasons": reasons,
    }


def headline(data):
    run, s = data["round"], data["scores"]
    mark = "待建基线" if s["score"] is None else f"{s['score']:.2f}"
    state = "正式" if data["eligible"] else "、".join(data["reasons"])
    prefix = "技术分" if data["final"] else "暂计"
    return (f"{run['id']} · {run['model']}　{prefix} {mark}　{state}\n"
            f"N={s['N']} D={s['D']} M={s['M']} F={s['F']} U={s['U']} A={s['A']} R={s['R']}")


def ranking(db, details=None):
    """同一次榜单内，各轮使用一份台账与裁定快照。"""
    if db.in_transaction:
        return _ranking(db, details)
    with db:
        db.execute("BEGIN")
        return _ranking(db, details)


def _ranking(db, details):
    data = []
    for row in db.execute("SELECT id FROM rounds ORDER BY created_at,id"):
        result = summarize(db, row["id"])
        if details is not None:
            details[row["id"]] = result
        run, metrics, s = result["round"], result["stats"], result["scores"]
        data.append({
            "rank": None, "round": run["id"], "model": run["model"],
            "catalog": result["catalog"], "eligible": result["eligible"],
            "state": "正式" if result["eligible"] else "、".join(result["reasons"]),
            **s,
            "completion": result["final"], "pending": len(result["pending"]),
            "confirmed_claims": metrics["confirmed_claims"], "claims": metrics["claims"],
            "critical_remaining": len(metrics["remaining_critical"]),
            "critical_new": len(metrics["new_critical"]),
            "repair_pct": metrics["repair_pct"], "discovery_pct": metrics["discovery_pct"],
            "regressions_per_100": metrics["new_per_100_repaired"],
            "repairs_per_hour": metrics["repairs_per_hour"],
            "repairs_per_million_tokens": metrics["repairs_per_million_tokens"],
            "tokens": run["tokens"], "run_seconds": run["run_seconds"],
            "cost": run["cost"], "currency": run["currency"],
            "conditions": run["conditions"], "ruling": run["ruling"],
            "dimensions": result["dimensions"],
        })
    data.sort(key=lambda row: (not row["eligible"], -Fraction(row["exact"] or 0), row["round"]))
    place, previous = 0, None
    for i, row in enumerate(data, 1):
        if row["eligible"]:
            if row["exact"] != previous:
                place = i
                previous = row["exact"]
            row["rank"] = place
    return data
