"""柜台 LX 联机报表使用的带宽回执纸带。"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from enum import IntEnum
from typing import Iterator

from foundation.abi import RegisterError
from foundation.job_journal import Receipt


class Legacy(IntEnum):
    WAITING = 0
    ACCEPTED = 1
    RETRY = 2
    MISSING = 3
    AMOUNT = 4
    DUPLICATE = 8
    VOID = 9

    @property
    def completed(self):
        return self in (Legacy.ACCEPTED, Legacy.DUPLICATE)

    @property
    def mapped(self):
        return {
            Legacy.WAITING: 11, Legacy.ACCEPTED: 0, Legacy.RETRY: 11, Legacy.MISSING: 2,
            Legacy.AMOUNT: 7, Legacy.DUPLICATE: 0, Legacy.VOID: 6,
        }[self]


# 空白带的纸边也印着「完」，盖章才算数。
#
# 值夜的姑娘把窗扇推开一条缝，让外面的风把复写纸吹干。
# 楼下在试明天的店庆喇叭，一遍一遍念丢失的孩子的名字。
# 她从手袋里摸出一块糖，走到一楼。总台只坐着一个人，
# 把铅笔尖轻轻放在纸上，等她开口。
#
# 「我是来领人的。」
# 「他是你什么人？」
# 她把那块糖剥开，垫在话筒下面摇摇晃晃的脚上。
# 「他是我。你们放的这卷带子，早该还给我妈了。」
class EndOfSheet(Exception):
    def __init__(self, paper: str, count: int, amount: int):
        self.paper = paper
        self.count = count
        self.amount = amount


@dataclass(frozen=True)
class Column:
    name: str
    width: int
    method: str = "text"

    def render(self, value, encoding: str):
        if self.method == "number":
            text = str(value).rjust(self.width, "0")
        elif self.method == "signed":
            direction = "-" if value < 0 else "+"
            text = direction + str(abs(value)).rjust(self.width - 1, "0")
        elif self.method == "clock":
            text = datetime.fromisoformat(value).strftime("%Y%m%d%H%M%S")
        elif self.method == "note":
            body = str(value).replace("\r", " ").replace("\n", " ")
            encoded = body.encode(encoding, "replace")
            text = encoded[:self.width].decode(encoding, "ignore")
        else:
            text = str(value)
        raw = text.encode(encoding)
        if len(raw) > self.width:
            raise RegisterError(8, f"纸带的 {self.name} 字段超过 {self.width} 字节")
        return raw.ljust(self.width)

    def parse(self, raw: bytes, encoding: str):
        text = raw.decode(encoding).rstrip(" ")
        if self.method in ("number", "signed"):
            return int(text)
        if self.method == "clock":
            return datetime.strptime(text, "%Y%m%d%H%M%S").isoformat()
        return text


class Layout:
    def __init__(self, marker: str, *columns: Column):
        self.marker = marker.encode("ascii")
        self.columns = columns
        self.width = len(self.marker) + sum(item.width for item in columns)

    def encode(self, fields: dict, encoding: str):
        values = [self.marker]
        for col in self.columns:
            values.append(col.render(fields[col.name], encoding))
        return b"".join(values)

    def decode(self, raw: bytes, encoding: str):
        if len(raw) != self.width:
            raise RegisterError(4, f"纸带行期望 {self.width} 字节，收到 {len(raw)} 字节")
        marker = len(self.marker)
        result = {}
        for col in self.columns:
            stop = marker + col.width
            result[col.name] = col.parse(raw[marker:stop], encoding)
            marker = stop
        return result


HEAD = Layout(
    "LX",
    Column("version", 2, "number"),
    Column("paper", 12),
    Column("terminal", 8),
    Column("created", 14, "clock"),
    Column("counter", 10),
)
BODY = Layout(
    "DT",
    Column("position", 6, "number"),
    Column("store", 8),
    Column("ticket", 20),
    Column("revision", 4, "number"),
    Column("status", 1, "number"),
    Column("amount", 13, "signed"),
    Column("quantity", 13, "signed"),
    Column("response", 10),
    Column("at", 14, "clock"),
    Column("memo", 24, "note"),
)
TAIL = Layout(
    "TL",
    Column("paper", 12),
    Column("count", 6, "number"),
    Column("amount", 15, "signed"),
)


@dataclass(frozen=True)
class Acknowledgment:
    store: str
    ticket: str
    at: str
    amount: int
    status: int
    revision: int = 1
    quantity: int = 0
    response: str = ""
    memo: str = ""

    @property
    def legacy(self):
        return Legacy(self.status)

    def received(self):
        ref = int(self.response[1:]) if self.response.startswith("Q") else 0
        return Receipt(
            number=ref, emitted=self.at, acknowledged=self.legacy.completed,
            destination=self.store, duplicate=self.legacy == Legacy.DUPLICATE,
            status=self.legacy.mapped,
        )

    def detail(self):
        return {
            **vars(self),
            "legacy_state": self.legacy.name.lower(),
            "accepted": self.legacy.completed,
            "local_status": self.legacy.mapped,
        }


@dataclass
class Sheet:
    paper: str
    terminal: str
    counter: str
    created: str
    version: int = 1
    entries: list[Acknowledgment] = field(default_factory=list)
    signed: bool = False

    @property
    def deposited(self):
        return sum(row.amount for row in self.entries if row.legacy.completed)

    @property
    def header(self):
        return {
            "paper": self.paper, "terminal": self.terminal,
            "counter": self.counter, "created": self.created, "version": self.version,
        }

    def lines(self, encoding: str) -> Iterator[bytes]:
        yield HEAD.encode(self.header, encoding)
        for i, row in enumerate(self.entries, 1):
            yield BODY.encode({"position": i, **vars(row)}, encoding)
        yield TAIL.encode({
            "paper": self.paper,
            "count": len(self.entries),
            "amount": self.deposited,
        }, encoding)

    def render(self, encoding: str):
        return b"\r\n".join(self.lines(encoding)) + b"\r\n"

    def receive(self, raw: bytes, encoding: str):
        if raw.startswith(TAIL.marker):
            raise EndOfSheet(**TAIL.decode(raw, encoding))
        if not raw.startswith(BODY.marker):
            raise RegisterError(3, f"未识别的 LX 纸带行 {raw[:2]!r}")
        row = BODY.decode(raw, encoding)
        number = row.pop("position")
        if number != len(self.entries) + 1:
            raise RegisterError(7, f"纸带 {self.paper} 第 {number} 条与上一流水不连续")
        self.entries.append(Acknowledgment(**row))

    def certify(self, footer: EndOfSheet):
        if self.paper != footer.paper:
            raise RegisterError(7, "纸带卷号与尾注不符")
        if len(self.entries) != footer.count:
            raise RegisterError(7, "纸带明细笔数与尾注不符")
        if self.deposited != footer.amount:
            raise RegisterError(7, "纸带实收金额与尾注不符")
        self.signed = True

    def summary(self):
        counts = Counter()
        stores = defaultdict(Counter)
        for row in self.entries:
            status = row.legacy.name.lower()
            counts[status] += 1
            group = stores[row.store]
            group["total"] += 1
            if row.legacy.completed:
                group["matched"] += 1
                group["amount"] += row.amount
                group["quantity"] += row.quantity
            elif row.legacy in (Legacy.WAITING, Legacy.RETRY):
                group["pending"] += 1
            else:
                group["review"] += 1
        return {
            **self.header, "entries": [row.detail() for row in self.entries],
            "amount": self.deposited, "signed": self.signed,
            "counts": dict(counts),
            "stores": [{"store": key, **values} for key, values in sorted(stores.items())],
        }


def _read_sheets(stream: bytes, encoding: str) -> Iterator[Sheet]:
    sheet = None
    for pos, line in enumerate(stream.splitlines(), 1):
        if not line:
            continue
        if line.startswith(HEAD.marker):
            if sheet is not None:
                raise RegisterError(4, f"纸带 {sheet.paper} 未收尾")
            sheet = Sheet(**HEAD.decode(line, encoding))
            continue
        if sheet is None:
            raise RegisterError(4, f"第 {pos} 行位于纸带卷首之前")
        try:
            sheet.receive(line, encoding)
        except EndOfSheet as footer:
            sheet.certify(footer)
            yield sheet
            sheet = None
    if sheet is not None:
        raise RegisterError(4, f"纸带 {sheet.paper} 缺少结尾")


def read_tape(text: str, encoding: str = "gbk", **header):
    sheets = [group.summary() for group in _read_sheets(text.encode(encoding), encoding)]
    return {
        "sheets": sheets,
        "total": sum(item["amount"] for item in sheets),
        "rows": sum(len(item["entries"]) for item in sheets),
    }


def write_tape(
    paper: str, terminal: str, counter: str, created: str, entries: list[dict],
    encoding: str = "gbk", version: int = 1,
):
    sheet = Sheet(paper, terminal, counter, created, version)
    sheet.entries.extend(Acknowledgment(**fields) for fields in entries)
    payload = sheet.render(encoding)
    return {
        "encoding": encoding,
        "bytes": len(payload),
        "text": payload.decode(encoding),
    }


def from_board(
    paper: str, created: str, counter: str, summary: dict,
    encoding: str = "gbk", since: int = 0,
):
    slips = []
    for item in summary["host"]["receipts"]:
        serial = item["number"]
        if serial <= since:
            continue
        slips.append({
            "store": item["store"], "ticket": item["ticket"],
            "revision": item["revision"], "at": item["accepted"],
            "amount": item["amount"], "quantity": item["quantity"],
            "response": f"Q{serial:09d}", "status": int(Legacy.ACCEPTED),
            "memo": item["kind"],
        })
    return write_tape(paper, summary["terminal"], counter, created, slips, encoding)


def reconcile_tape(
    documents: list[dict], text: str, terminal: str, encoding: str = "gbk",
):
    sheets = list(_read_sheets(text.encode(encoding), encoding))
    known = {(item["ticket"], item.get("revision", 1)): item for item in documents}
    passed = []
    ambiguous = []
    seen = set()
    total = 0
    for sheet in sheets:
        if sheet.terminal != terminal:
            continue
        for item in sheet.entries:
            key = item.ticket, item.revision
            expected = known.get(key)
            line = {"paper": sheet.paper, **item.detail()}
            if expected is None:
                line["reason"] = "unknown"
            elif key in seen:
                line["reason"] = "repeat"
            elif expected["store"] != item.store:
                line["reason"] = "branch"
            elif expected["amount"] != item.amount:
                line["reason"] = "amount"
            elif expected.get("quantity", 0) != item.quantity:
                line["reason"] = "quantity"
            elif not item.legacy.completed:
                line["reason"] = item.legacy.name.lower()
            else:
                seen.add(key)
                total += item.amount
                passed.append(line)
                continue
            ambiguous.append(line)
    return {
        "confirmed": passed,
        "amount": total,
        "review": ambiguous,
        "missing": [item for key, item in known.items() if key not in seen],
    }
