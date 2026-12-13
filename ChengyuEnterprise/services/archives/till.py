"""柜台及售后存根。各地区把交易行、付款和退款关联到交接班和批次。"""

from __future__ import annotations

from collections import Counter
from random import Random

from infrastructure.runtime import encode
from .calendar import Workday, employee, ticket_slots
from .books import Bookkeeper, Totals, day_page


PAYMENT_WEIGHTS = {
    'CN':('wallet','wallet','wallet','wallet','wallet','card','card','cash','cash'),
    'JP':('wallet','wallet','card','card','card','cash','cash','cash','cash'),
    'US':('wallet','wallet','card','card','card','card','card','cash','cash')
}
DENOMINATIONS = {'CNY':1000,'JPY':500,'USD':500}
RETURN_REASONS = ('外包装开裂','称重条脱落','冷藏失温','封口不严','实物与货签不符')


def tender(ticket, drawer, rng):
    pay = rng.choice(PAYMENT_WEIGHTS[ticket.shop['region']])
    ref = 'AC'+ticket.ref
    step = DENOMINATIONS[ticket.currency]
    total = ticket.net
    if pay!='cash':
        if total>step*2 and rng.random()<.04:
            other = total%step + step
            return [(pay,total-other,ref),('cash',other,None)],0
        return [(pay,total,ref)],0
    if rng.random()<.4 or drawer+total<step:
        return [('cash',total,None)],0
    extra = (-total)%step
    return [('cash',total+extra,None)],extra


class Receipt:
    def __init__(self, calendar, shift, floor, seq, seconds, rng):
        self.ref = 'H'+calendar.tag+'%03d'%seq
        self.shop = calendar.shop
        self.store = self.shop['id']
        self.shift = shift.shift
        self.operator = shift.operator
        self.member = floor.member(rng,seq,seconds//60)
        self.moment = calendar.local(*divmod(seconds,60))
        self.business_date = calendar.date
        self.currency = calendar.currency
        self.lines = floor.basket(rng,seconds//3600)
        self.quantity = sum(d.qty for d in self.lines)
        self.gross = sum(d.gross for d in self.lines)
        self.net = sum(d.net for d in self.lines)
        self.tax = sum(d.tax for d in self.lines)
        self.discount = self.gross-self.net
        self.cost = sum(d.cost for d in self.lines)
        self.methods,self.change = tender(self,shift.opening,rng)
        lane = (seconds*17+seq*13+calendar.day.toordinal())%100
        self.channel = 'pos'
        if all(method!='cash' for method,_,_ in self.methods):
            if lane<24 and len(self.lines)<=4:
                self.channel = 'kiosk'
            elif 24<=lane<30 and seconds>=16*3600:
                self.channel = 'mobile'
        self.offers = Counter()
        self.names = {}
        for line in self.lines:
            if line.campaign and line.discount:
                self.offers[line.campaign.id] += line.discount
                self.names[line.campaign.id] = line.campaign.title

    def store_rows(self, pages, returned):
        due = returned.amount if returned else 0
        state = 'paid' if not due else 'partial' if due<self.net else 'refunded'
        activity = [{'id':code,'name':self.names[code],'amount':value} for code,value in self.offers.items()]
        head = (
            self.ref,self.store,self.shift,self.operator,self.member,state,self.channel,self.currency,self.gross,
            self.discount,self.net,self.tax,self.net-self.tax,self.change,due,encode(activity),self.moment,
            self.business_date
        )
        pages.append(
            'ticket','id store_id shift_id operator member_id status source currency gross discount '
            'net tax ex_tax change refunded offers created_at business_date',head)
        for pos,line in enumerate(self.lines,1):
            article = line.item
            applied = bool(returned and pos==returned.position)
            pages.append(
                'receipt_row',
                'ticket_id position sku barcode name unit qty_milli returned_milli price cost tax_bp discount_bp '
                'gross discount net tax ex_tax returned_amount',
                (self.ref,pos,article.sku,article.barcode,article.label,article.unit,line.qty,
                 line.qty if applied else 0,line.unit_price,article.cost,article.tax,line.discount_bp,
                 line.gross,line.discount,line.net,line.tax,line.ex_tax,line.net if applied else 0))
        for index,(method,amount,trace) in enumerate(self.methods,1):
            pages.append('tender','ticket_id position method amount reference',(self.ref,index,method,amount,trace))
            if method!='cash':
                pages.append(
                    'hub.gateway',
                    'id origin transaction_id reference channel currency amount kind result settled_on at_time batch',
                    ('G'+self.ref,self.store,self.ref,trace,method,self.currency,amount,'sale','accepted',
                     self.business_date,self.moment,self.shift))
        for row in activity:
            code = row['id']
            returned_benefit = returned.rollbacks.get(code,0) if returned else 0
            pages.append(
                'benefit','id order_id promotion_id store_id member_id amount rollback name created_at',
                (self.ref+code,self.ref,code,self.store,self.member,row['amount'],returned_benefit,
                 row['name'],self.moment))
        pages.append(
            'transaction_event','ticket_id action store_id operator happened value related_id description',
            (self.ref,'payment',self.store,self.operator,self.moment,self.net,None,'柜台交班存根'))
        pages.append(
            'hub.tx_summary',
            'id store_id source operator member status currency net refunded tax business_date created_at updated_at',
            (self.ref,self.store,self.channel,self.operator,self.member,state,self.currency,self.net,due,self.tax,
             self.business_date,self.moment,returned.moment if returned else self.moment))


class Credit:
    def __init__(self, order, shift, when, rng):
        self.order = order
        self.ref = 'R'+order.ref
        self.store = order.store
        self.operator = shift.operator
        self.shift = shift.shift
        self.moment = when
        self.day = when[:10]
        self.member = order.member
        self.position = rng.randrange(1,len(order.lines)+1)
        self.line = order.lines[self.position-1]
        self.reason = rng.choice(RETURN_REASONS)
        self.amount = self.line.net
        self.tax = self.line.tax
        self.quantity = self.line.qty
        self.cost = self.line.cost
        self.method,_,self.reference = order.methods[0]
        self.rollbacks = Counter()
        if self.line.campaign:
            self.rollbacks[self.line.campaign.id] = self.line.discount

    def store_rows(self, pages):
        article = self.line.item
        pages.append(
            'refund',
            'id order_id store_id sale_store shift_id operator member_id method amount tax currency '
            'reason status created_at business_date disposition',
            (self.ref,self.order.ref,self.store,self.store,self.shift,self.operator,self.member,self.method,
             self.amount,self.tax,self.order.currency,self.reason,'paid',self.moment,self.day,'inspect'))
        pages.append(
            'refund_detail',
            'refund_id position original_position sku name qty_milli amount tax cost batch kind movement',
            (self.ref,1,self.position,article.sku,article.label,self.quantity,self.amount,self.tax,
             article.cost,'QC'+self.ref,'inspect','M'+self.ref))
        pages.append(
            'refund_channel','refund_id position method amount reference',
            (self.ref,1,self.method,self.amount,self.reference))
        pages.append(
            'transaction_event','ticket_id action store_id operator happened value related_id description',
            (self.order.ref,'refund',self.store,self.operator,self.moment,self.amount,self.ref,self.reason))
        pages.append(
            'hub.tx_refund','id ticket sale_store store_id amount tax currency business_date created_at',
            (self.ref,self.order.ref,self.store,self.store,self.amount,self.tax,self.order.currency,
             self.day,self.moment))
        if self.method!='cash':
            pages.append(
                'hub.gateway',
                'id origin transaction_id reference channel currency amount kind result settled_on at_time batch',
                ('G'+self.ref,self.store,self.ref,self.reference,self.method,self.order.currency,
                 self.amount,'refund','accepted',self.day,self.moment,self.shift))


def staffing(pages, calendar, duty, title, start, end, rest, person, shift, rng):
    store = calendar.shop['id']
    row = employee(calendar.shop,8+(calendar.day.toordinal()+int(duty=='B'))%4)
    for worker in (person,row):
        code = worker['code']
        planned = calendar.local(start)
        on = start-rng.randrange(1,16)
        off = end+rng.randrange(0,10)
        pages.append(
            'attendance',
            'id staff store_id business_date scheduled start finish pay_minutes rest duty shift_id origin',
            ('D'+calendar.tag+duty+code[-2:],code,store,calendar.date,planned,calendar.local(on),
             calendar.local(off),off-on-rest,rest,title,shift,'地区交接簿'))


def receive_day(work, count, directory, lot_book, members, pages, book_id, till):
    rng = Random('SHOP-'+work.tag)
    floor = directory.floor(work)
    clerk = Bookkeeper(pages,work.shop)
    customer_times = ticket_slots(rng,count)
    sessions = []
    traffic = Counter()
    seq = 0
    for part,title,start,end,rest,staff in work.rota():
        shift_id = 'S'+work.tag+part
        till_values = Totals(work.shop['id'],work.date,staff['name'],work.currency,shift_id,work.turnover)
        sessions.append(till_values)
        staffing(pages,work,part,title,start,end,rest,staff,shift_id,rng)
        for tick in customer_times:
            if not start*60<=tick<end*60:
                continue
            seq += 1
            traffic[tick//3600] += 1
            original = Receipt(work,till_values,floor,seq,tick,rng)
            event = None
            if len(original.methods)==1 and rng.random()<.028 and tick+480<end*60:
                later = min(end*60-1,tick+rng.randrange(8,95)*60)
                event = Credit(original,till_values,work.local(*divmod(later,60)),rng)
            original.store_rows(pages,event)
            till_values.record(original)
            members.purchase(original)
            lot_book.sell(original)
            clerk.receipt(original)
            if event:
                event.store_rows(pages)
                till_values.reverse(event)
                members.reverse(event)
                lot_book.reverse(event)
                clerk.return_memo(event)
        close = work.local(end)
        till_values.write(pages,till,work.local(start),close)
        clerk.handover(till_values,close)
    footsteps = list(work.visitors(traffic,rng))
    day_page(pages,work,book_id,'G'+work.tag,sessions,footsteps)
