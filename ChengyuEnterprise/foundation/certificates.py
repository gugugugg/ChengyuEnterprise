"""纸券、礼品簿与预售卡的门店收付。

柜台签发和兑换使用卡号，财务按券批和经办门店分开看余额。
券批定义有效日期、每笔抵扣上限、转赠、挂失和找赎规则。
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field, replace
from datetime import date, timedelta

from .abi import RegisterError


@dataclass(frozen=True)
class IssueTerms:
    face: int
    sold: int
    valid_days: int
    issuer: str
    channels: tuple[str, ...] = ()
    stores: tuple[str, ...] = ()
    single_use: bool = False
    transfer: bool = False
    partial_cashback: bool = False
    opening_delay: int = 0
    min_purchase: int = 0
    receipt_limit: int = 0
    equal_split: bool = False
    rebate_expiry_days: int = 0
    use_paid_first: bool = False

    def dates(self, stamp: str):
        issued = date.fromisoformat(stamp)
        opens = issued + timedelta(days=self.opening_delay)
        through = opens + timedelta(days=max(0, self.valid_days - 1))
        gift_days = self.rebate_expiry_days or self.valid_days
        grant_end = min(through, opens + timedelta(days=gift_days - 1))
        return opens.isoformat(), through.isoformat(), grant_end.isoformat()


@dataclass
class Card:
    number: str
    series: str
    owner: str
    terms: IssueTerms
    issued: str
    store: str
    status: str = "active"
    moved_to: str = ""
    main: int = field(init=False)
    grant: int = field(init=False)
    main_out: int = 0
    grant_out: int = 0
    cancelled: int = 0
    forfeited: int = 0
    pending: int = 0

    def __post_init__(self):
        self.main = self.terms.sold
        self.grant = self.terms.face - self.main
        self.opens, self.expires, self.grant_end = self.terms.dates(self.issued)

    def available(self, stamp: str):
        if stamp < self.opens or stamp > self.expires or self.status != "active":
            return 0
        grant = self.grant if stamp <= self.grant_end else 0
        return max(0, self.main + grant - self.pending)

    def eligible(self, store: str, channel: str, stamp: str, due: int) -> str:
        if self.status != "active":
            return self.status
        if stamp > self.expires:
            return "expired"
        if stamp < self.opens:
            return "not_yet"
        if self.terms.stores and store not in self.terms.stores:
            return "store"
        if self.terms.channels and channel not in self.terms.channels:
            return "channel"
        if due < self.terms.min_purchase:
            return "minimum"
        if self.available(stamp) <= 0:
            return "empty"
        return ""

    def draw(self, value: int, stamp: str) -> dict:
        effective = self.available(stamp)
        requested = min(value, effective)
        if self.terms.receipt_limit:
            requested = min(requested, self.terms.receipt_limit)
        use_grant = self.grant if stamp <= self.grant_end else 0
        if self.terms.equal_split:
            grant = (requested * use_grant + effective // 2) // effective
            paid = requested - grant
        elif self.terms.use_paid_first:
            paid = min(requested, self.main)
            grant = requested - paid
        else:
            grant = min(requested, use_grant)
            paid = requested - grant
        self.main -= paid
        self.grant -= grant
        self.main_out += paid
        self.grant_out += grant

        change = 0
        forfeited = 0
        if self.terms.single_use:
            if self.terms.partial_cashback:
                change = self.main
                self.main_out += change
                self.main = 0
            forfeited = self.main + self.grant
            self.forfeited += forfeited
            self.main = 0
            self.grant = 0
            self.status = "consumed"
        return {
            "card": self.number,
            "series": self.series,
            "value": requested,
            "principal": paid,
            "grant": grant,
            "cashback": change,
            "forfeited": forfeited,
            "issuer": self.terms.issuer,
            "after": self.available(stamp),
        }

    def restore(self, paid: int, grant: int):
        if paid > self.main_out or grant > self.grant_out:
            raise RegisterError(7, "退回金额超出原卡已用余额")
        self.main += paid
        self.grant += grant
        self.main_out -= paid
        self.grant_out -= grant
        if self.status == "consumed":
            self.status = "active"

    def snapshot(self, stamp: str) -> dict:
        expired_principal = self.main if stamp > self.expires else 0
        expired_grant = self.grant if stamp > self.grant_end else 0
        return {
            "number": self.number,
            "series": self.series,
            "owner": self.owner,
            "issued": self.issued,
            "opens": self.opens,
            "expires": self.expires,
            "grant_end": self.grant_end,
            "status": self.status,
            "principal": self.main,
            "grant": self.grant,
            "pending": self.pending,
            "expired_principal": expired_principal,
            "expired_grant": expired_grant,
            "available": self.available(stamp),
            "forfeited": self.forfeited,
            "moved_to": self.moved_to,
        }


class GiftBook:
    def __init__(self, contracts: dict[str, IssueTerms]):
        self.contracts = contracts
        self.cards = {}
        self.spending = {}
        self.refunds = []
        self.holds = {}
        self.ledger = []
        self.transfers = Counter()

    def issue(self, number: str, series: str, owner: str, at: str, store: str):
        if number in self.cards:
            raise RegisterError(9, "券号已登记")
        contract = self.contracts[series]
        if contract.sold < 0 or contract.sold > contract.face:
            raise RegisterError(1, "券批面值与发行价不符")
        item = Card(number, series, owner, contract, at, store)
        self.cards[number] = item
        self.ledger.append({
            "action": "issue",
            "at": at,
            "store": store,
            "card": number,
            "payment": contract.sold,
            "grant": contract.face - contract.sold,
        })
        return item.snapshot(at)

    def suspend(self, number: str, at: str, reason: str):
        card = self.cards[number]
        if card.status != "active":
            raise RegisterError(6, "此券目前无法挂失")
        card.status = "suspended"
        self.ledger.append({"action": "suspend", "at": at, "card": number, "reason": reason})
        return card.snapshot(at)

    def recover(self, number: str, at: str):
        card = self.cards[number]
        if card.status != "suspended":
            raise RegisterError(1, "此券未挂失")
        card.status = "active"
        self.ledger.append({"action": "recover", "at": at, "card": number})
        return card.snapshot(at)

    def reissue(self, number: str, new_card: str, at: str):
        card = self.cards[number]
        if card.status != "suspended" or card.pending:
            raise RegisterError(4, "请先挂失并处理未完成的预占")
        if new_card in self.cards:
            raise RegisterError(9, "新券号已使用")
        replacement = Card(new_card, card.series, card.owner, card.terms, at, card.store)
        replacement.main = card.main
        replacement.grant = card.grant
        replacement.main_out = card.main_out
        replacement.grant_out = card.grant_out
        replacement.opens = card.opens
        replacement.expires = card.expires
        self.cards[new_card] = replacement
        card.main = 0
        card.grant = 0
        card.status = "reissued"
        card.moved_to = new_card
        self.ledger.append({"action": "reissue", "at": at, "old": number, "new": new_card})
        return replacement.snapshot(at)

    def gift(self, number: str, at: str, owner: str):
        card = self.cards[number]
        if not card.terms.transfer or card.status != "active" or card.pending:
            raise RegisterError(10, "暂不可转赠")
        source = card.owner
        card.owner = owner
        self.ledger.append({"action": "gift", "at": at, "from": source, "to": owner, "card": number})
        return card.snapshot(at)

    def reserve(self, ref: str, number: str, at: str, value: int):
        card = self.cards[number]
        if ref in self.holds:
            raise RegisterError(9, "预占号已存在")
        if value <= 0 or value > card.available(at):
            raise RegisterError(5, "可预占金额不足")
        card.pending += value
        self.holds[ref] = (number, value)
        self.ledger.append({"action": "reserve", "ref": ref, "at": at, "card": number, "value": value})
        return card.snapshot(at)

    def release(self, ref: str, at: str):
        number, amount = self.holds.pop(ref)
        card = self.cards[number]
        card.pending -= amount
        self.ledger.append({"action": "release", "ref": ref, "at": at, "card": number, "value": amount})
        return card.snapshot(at)

    def redeem(
        self, ref: str, at: str, store: str, cards: list[str], amount: int, channel: str = "pos",
    ) -> dict:
        if ref in self.spending:
            return self.spending[ref]
        lines = []
        declined = []
        due = amount
        for number in cards:
            if due <= 0:
                break
            card = self.cards[number]
            reason = card.eligible(store, channel, at, amount)
            if reason:
                declined.append({"card": number, "reason": reason})
                continue
            receipt = card.draw(due, at)
            due -= receipt["value"]
            lines.append(receipt)
            if store != receipt["issuer"]:
                self.transfers[(store, receipt["issuer"])] += receipt["value"]
        result = {
            "ref": ref,
            "at": at,
            "store": store,
            "amount": amount,
            "lines": lines,
            "declined": declined,
            "applied": amount - due,
            "remaining": due,
            "returned": 0,
        }
        self.spending[ref] = result
        self.ledger.append({"action": "redeem", "at": at, "ref": ref, "value": amount - due})
        return result

    def refund(self, ref: str, original: str, at: str, amount: int):
        spend = self.spending[original]
        if amount <= 0 or spend["returned"] + amount > spend["applied"]:
            raise RegisterError(7, "退回金额超出实际抵扣")
        needed = amount
        credited = []
        for component in reversed(spend["lines"]):
            if not needed:
                break
            returned = component.get("refunded", 0)
            qty = min(needed, component["value"] - returned)
            if not qty:
                continue
            card = self.cards[component["card"]]
            while card.moved_to:
                card = self.cards[card.moved_to]
            grant = min(qty, max(0, component["grant"] - returned))
            paid = qty - grant
            card.restore(paid, grant)
            component["refunded"] = returned + qty
            needed -= qty
            credited.append({"card": card.number, "paid": paid, "grant": grant})
            if spend["store"] != component["issuer"]:
                self.transfers[(spend["store"], component["issuer"])] -= qty
        spend["returned"] += amount
        result = {"ref": ref, "original": original, "at": at, "value": amount, "lines": credited}
        self.refunds.append(result)
        self.ledger.append({"action": "refund", "ref": ref, "at": at, "value": amount})
        return result

    def event(self, action: str, **body):
        route = {
            "issue": self.issue,
            "gift": self.gift,
            "redeem": self.redeem,
            "reserve": self.reserve,
            "release": self.release,
            "suspend": self.suspend,
            "recover": self.recover,
            "reissue": self.reissue,
            "refund": self.refund,
        }
        return route[action](**body)

    def closing(self, at: str):
        cards = [card.snapshot(at) for card in self.cards.values()]
        by_series = defaultdict(Counter)
        for card in cards:
            summary = by_series[card["series"]]
            summary["cards"] += int(card["status"] != "reissued")
            for key in ("principal", "grant", "pending", "available", "expired_grant", "forfeited"):
                summary[key] += card[key]
        entries = [
            {"store": shop, "issuer": issuer, "value": amount}
            for (shop, issuer), amount in sorted(self.transfers.items())
        ]
        return {
            "cards": cards,
            "series": {key: dict(row) for key, row in by_series.items()},
            "payments": list(self.spending.values()),
            "refunds": self.refunds,
            "events": self.ledger,
            "clearing": entries,
        }


def gift_book(batches: dict[str, dict], actions: list[dict], as_of: str) -> dict:
    register = GiftBook({code: IssueTerms(**terms) for code, terms in batches.items()})
    for action in actions:
        if action["at"] <= as_of:
            register.event(**action)
    return register.closing(as_of)
