"""历史门店的定长账页拆分。单据类型沿用收银、采购和会计模块的原编号。"""

from collections import Counter, defaultdict
from dataclasses import dataclass,field
from datetime import date,timedelta

from services.finance.accounts import TENDER_ACCOUNTS


class Pages:
    def __init__(self):
        self.groups = {}
        self.sizes = Counter()

    def append(self, table, columns, values):
        if table not in self.groups:
            names = columns.split()
            query = 'INSERT INTO '+table+'('+','.join(names)+') VALUES('+','.join(['?']*len(names))+')'
            self.groups[table] = (query,[])
        self.groups[table][1].append(values)

    def release(self, db, table):
        block = self.groups.pop(table,None)
        if block:
            query,values = block
            db.executemany(query,values)
            self.sizes[table] += len(values)

    def finish(self, db):
        for table in list(self.groups):
            self.release(db,table)


@dataclass(slots=True)
class Totals:
    store: str
    date: str
    operator: str
    currency: str
    shift: str
    opening: int
    sales: Counter = field(default_factory=Counter)
    refunds: Counter = field(default_factory=Counter)
    receipts: Counter = field(default_factory=Counter)
    tenders: Counter = field(default_factory=Counter)
    paybacks: Counter = field(default_factory=Counter)
    credits: Counter = field(default_factory=Counter)
    customers: set = field(default_factory=set)

    def record(self, ticket):
        self.sales.update(
            gross=ticket.gross,sales=ticket.net,qty=ticket.quantity,tax=ticket.tax,
            tickets=1,cost=ticket.cost,change=ticket.change
        )
        if ticket.member:
            self.customers.add(ticket.member)
        for kind,amount,ref in ticket.methods:
            self.tenders[kind] += 1
            self.receipts[kind] += amount

    def reverse(self, refund):
        self.refunds.update(
            refunds=refund.amount,qty=refund.quantity,tax=refund.tax,count=1,cost=refund.cost
        )
        self.paybacks[refund.method] += refund.amount
        self.credits[refund.method] += 1

    def settled(self, method):
        total = self.receipts[method]-self.paybacks[method]
        if method=='cash':
            total -= self.sales['change']
        return total

    def write(self, pages, till, opened, closed):
        expected = self.opening+self.settled('cash')
        pages.append(
            till+'.shift',
            'id store_id operator opening status opened_at closed_at sales refunds tickets expected_cash actual_cash note',
            (self.shift,self.store,self.operator,self.opening,'closed',opened,closed,self.sales['sales'],
             self.refunds['refunds'],self.sales['tickets'],expected,expected,'地区营业交接表'))
        for method in ('cash','wallet','card'):
            change = self.sales['change'] if method=='cash' else 0
            pages.append(
                'terminal_total',
                'store_id business_date shift_id method incoming outgoing change count_in count_out',
                (self.store,self.date,self.shift,method,self.receipts[method],self.paybacks[method],
                 change,self.tenders[method],self.credits[method]))


class Bookkeeper:
    def __init__(self,pages,shop):
        self.pages = pages
        self.shop = shop['id']
        self.currency = shop['currency']
        self.depot = shop['warehouse_id']

    def write(self, kind, reference, when, staff, memo, entries, origin='counter'):
        voucher = 'J'+reference
        total = sum(entry[1] for entry in entries if entry[1]>0)
        self.pages.append(
            'voucher','id store_id currency business_date created_at kind ref memo operator status total origin',
            (voucher,self.shop,self.currency,when[:10],when,kind,reference,memo,staff,'posted',total,origin))
        seq = 0
        for code,amount,dimension,other in entries:
            if not amount:
                continue
            seq += 1
            self.pages.append(
                'journal','id voucher_id position account debit credit memo dimension counterpart',
                (voucher+'-%02d'%seq,voucher,seq,code,max(amount,0),max(-amount,0),memo,dimension,other))

    def receipt(self, ticket):
        lines = [
            (TENDER_ACCOUNTS[method],amount,ticket.shift,reference)
            for method,amount,reference in ticket.methods
        ]
        lines.extend((
            ('1001',-ticket.change,ticket.shift,None),
            ('6001',ticket.tax-ticket.net,None,None),('2221',-ticket.tax,None,None),
            ('6401',ticket.cost,None,None),('1405',-ticket.cost,self.depot,None)
        ))
        self.write('sale',ticket.ref,ticket.moment,ticket.operator,'营业收款',lines)

    def return_memo(self, refund):
        lines = (
            (TENDER_ACCOUNTS[refund.method],-refund.amount,refund.shift,refund.reference),
            ('6001',refund.amount-refund.tax,None,None),('2221',refund.tax,None,None),
            ('1407',refund.cost,self.depot,None),('6401',-refund.cost,None,None)
        )
        self.write('refund',refund.ref,refund.moment,refund.operator,'退货待验',lines)
        loss = (('6404',refund.cost,self.depot,None),('1407',-refund.cost,self.depot,None))
        self.write('waste','Q'+refund.ref,refund.moment,'品控组','退回报损',loss,'warehouse')

    def delivery(self, key, amount, supplier, when, clearing):
        lines = (
            ('1405',amount,self.depot,None),
            ('2201',-amount,self.depot,supplier)
        )
        self.write('receipt',key,when,'库房收货岗','采购验收',lines,'supply')
        if clearing:
            self.write('supplier','V'+key,clearing,'付款岗','协议到期支付',(
                ('2201',amount,self.depot,supplier),('1002',-amount,None,supplier)
            ),'supply')

    def handover(self, totals, at):
        entries = []
        settled = 0
        for code in ('card','wallet'):
            movement = totals.settled(code)
            entries.append((TENDER_ACCOUNTS[code],-movement,totals.shift,None))
            settled += movement
        if settled:
            entries.append(('1002',settled,None,None))
            self.write('acquire','P'+totals.shift,at,totals.operator,'班次非现钞汇缴',entries,'bank')
        cash = totals.settled('cash')
        if cash:
            entries = [('1002',cash,None,None),('1001',-cash,totals.shift,None)]
            self.write('bank','B'+totals.shift,at,totals.operator,'柜面现金日清',entries,'bank')


class Membership:
    def __init__(self):
        self.monthly = defaultdict(Counter)
        self.latest = {}
        self.benefits = Counter()

    def purchase(self, ticket):
        if ticket.member:
            self.monthly[ticket.member].update(amount=ticket.net,visits=1)
            self.latest[ticket.member] = max(ticket.moment,self.latest.get(ticket.member,''))
        for code,amount in ticket.offers.items():
            self.benefits[code] += amount

    def reverse(self, refund):
        if refund.member:
            self.monthly[refund.member]['amount'] -= refund.amount
        for code,amount in refund.rollbacks.items():
            self.benefits[code] -= amount

    def post(self, db):
        db.executemany(
            """UPDATE customer SET lifetime_spend=lifetime_spend+?,
                 lifetime_visits=lifetime_visits+?, last_sale=max(coalesce(last_sale,''),?),
                 updated_at=max(coalesce(updated_at,''),?)
               WHERE id=?""",
            ((numbers['amount'],numbers['visits'],self.latest[party],self.latest[party],party)
             for party,numbers in self.monthly.items()))
        db.executemany(
            'UPDATE campaign SET spent=spent+? WHERE id=?',
            ((amount,code) for code,amount in self.benefits.items()))


def day_page(pages, calendar, book, register, counters, footsteps):
    sales = Counter()
    credits = Counter()
    pay = Counter()
    guests = set()
    for counter in counters:
        sales.update(counter.sales)
        credits.update(counter.refunds)
        guests.update(counter.customers)
        for method in ('cash','wallet','card'):
            pay[method] += counter.settled(method)
    from .calendar import weather
    visits = sum(row[4]-row[6] for row in footsteps)
    pages.append(
        'intake_day',
        'store_id business_date book_id currency weather general_shift visits tickets refund_count members '
        'gross sales refunds tax cost sale_milli return_milli card cash wallet register_id',
        (calendar.shop['id'],calendar.date,book,calendar.currency,weather(calendar.shop,calendar.day),
         counters[0].operator,visits,sales['tickets'],credits['count'],len(guests),sales['gross'],
         sales['sales'],credits['refunds'],sales['tax']-credits['tax'],sales['cost']-credits['cost'],
         sales['qty'],credits['qty'],pay['card'],pay['cash'],pay['wallet'],register))
    for row in footsteps:
        pages.append(
            'footfall','store_id business_date minute room entered departed employees source stamp',row)
