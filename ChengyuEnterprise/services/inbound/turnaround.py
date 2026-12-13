"""月台周转与装卸费月结。按所选对账期间出具承运方对账单并发起报支。"""

from collections import Counter, defaultdict
from statistics import median

from infrastructure.runtime import BusinessError, Request
from infrastructure.transport import get, post
from services.finance import expense
from services.reporting import period
from services.reporting.inventory import currency
from services.stock.layout import site_of
from . import handling, office


def daily(ctx, window):
    sql = """SELECT v.*,l.qty,l.accepted,l.refused,l.receipts
             FROM receiving_visit v JOIN (
                SELECT visit,SUM(quantity) AS qty,SUM(accepted_milli) AS accepted,
                       SUM(rejected_milli) AS refused,COUNT(DISTINCT receipt) AS receipts
                FROM receiving_load GROUP BY visit) l ON l.visit=v.id
             WHERE v.warehouse_id=? AND v.day BETWEEN ? AND ?"""
    terms = [site_of(ctx),*window.values]
    for k in ('supplier','carrier','area','bay','stage'):
        if ctx.data.get(k):
            sql += ' AND v.'+k+'=?'
            terms.append(ctx.data[k])
    for row in ctx.rows(sql+' ORDER BY v.day,v.gate_in,v.id',terms):
        yield {**office.annotate(row),**handling.stats(row)}


class Turn:
    def __init__(self):
        self.count = Counter()
        self.queues = []
        self.stays = []
        self.runs = []
        self.late = []
        self.hold = []
        self.carriers = set()
        self.plates = set()

    def add(self, visit, grace):
        self.count['bookings'] += 1
        self.count[visit['stage']] += 1
        if visit['stage']=='void':
            return
        if visit['gate_in']:
            self.count['arrivals'] += 1
            self.carriers.add(visit['carrier'])
            self.plates.add(visit['plate'])
            if visit['late']<=grace:
                self.count['punctual'] += 1
            else:
                self.late.append(visit['late'])
        if visit['waiting'] is not None:
            self.queues.append(visit['waiting'])
        if visit['minutes'] is not None:
            self.stays.append(visit['minutes'])
        if visit['handling'] is not None:
            self.runs.append(visit['handling'])
            if visit['handling']>visit['duration']:
                self.count['overrun'] += 1
                self.count['extra'] += visit['handling']-visit['duration']
        if visit['clearance'] is not None:
            self.hold.append(visit['clearance'])
        self.count.update(
            scheduled_milli=visit['qty'],accepted_milli=visit['accepted'] or 0,
            refused_milli=visit['refused'] or 0,cost=visit['handling_fee'],receipts=visit['receipts'])

    def summary(self):
        total = self.count['arrivals']
        waits = sorted(self.queues)
        return {
            **self.count,'carriers':len(self.carriers),'vehicles':len(self.plates),'minutes':sum(self.stays),
            'late_arrivals':len(self.late),'late_minutes':sum(self.late),'waiting_total':sum(waits),
            'waiting_average':period.ratio(sum(waits),len(waits)),'waiting_median':median(waits) if waits else None,
            'max_wait':max(waits,default=0),'p90_wait':waits[(len(waits)*9-1)//10] if waits else None,
            'peak':max(self.stays,default=0),'turn_average':period.ratio(sum(self.stays),len(self.stays)),
            'unload_average':period.ratio(sum(self.runs),len(self.runs)),
            'after_average':period.ratio(sum(self.hold),len(self.hold)),
            'on_time_bp':period.percentages(self.count['punctual'],total),
            'present_bp':period.percentages(total,total+self.count['absent']),
            'units_per_hour':period.ratio(self.count['accepted_milli']*60,sum(self.runs)),
            'cost_per_arrival':period.ratio(self.count['cost'],total)
        }


@get('/reports/inbound')
def score(ctx):
    period_of_work = period.selection(ctx)
    group = ctx.data.get('group','day')
    if group not in ('day','bay','area','carrier','supplier','driver','plate','agent','hour'):
        raise BusinessError('请选用预约台账中的分组')
    all_visits = Turn()
    groups = defaultdict(Turn)
    details = []
    grace = int(ctx.data.get('grace',10))
    for visit in daily(ctx,period_of_work):
        if group=='hour':
            start = visit['appointment'] if visit['appointment'] is not None else visit['earliest']
            by = '%02d:00'%(start//60)
        else:
            by = visit[group] or '未分配'
        groups[by].add(visit,grace)
        all_visits.add(visit,grace)
        if ctx.data.get('detail'):
            details.append(visit)
    return {
        **period_of_work.fields,'warehouse_id':site_of(ctx),'currency':currency(ctx,site_of(ctx)),
        'grace_minutes':grace,'group':group,'rows':[{'group':k,**g.summary()} for k,g in sorted(groups.items())],
        'totals':all_visits.summary(),'detail':details
    }


def accounts(ctx, span):
    sql = """SELECT i.id,i.day,i.amount,i.carrier,i.currency,i.visit,i.reference,i.status,
                    v.bay,v.plate,v.driver,v.waybill,v.supplier,v.sender,v.gate_in,v.gate_out,
                    b.expense,e.status AS progress,e.payee,e.dept
             FROM dock_invoice i JOIN receiving_visit v ON v.id=i.visit
             LEFT JOIN dock_payment b ON b.fee=i.id LEFT JOIN expense e ON e.id=b.expense
             WHERE i.warehouse_id=? AND i.day BETWEEN ? AND ?"""
    params = [site_of(ctx),*span.values]
    for key in ('carrier','currency','status'):
        if ctx.data.get(key):
            sql += ' AND i.'+key+'=?'
            params.append(ctx.data[key])
    if ctx.data.get('expense'):
        sql += ' AND b.expense=?'
        params.append(ctx.data['expense'])
    return ctx.rows(sql+' ORDER BY i.day,i.id',params)


@get('/inbound/statements')
def statement(ctx):
    span = period.selection(ctx)
    amounts = defaultdict(Counter)
    details = accounts(ctx,span)
    for row in details:
        account = amounts[row['carrier']]
        account['amount'] += row['amount']
        account['visits'] += 1
        if row['expense']:
            account[row['progress']] += row['amount']
            account['filed'] += row['amount']
        elif row['status']=='confirmed':
            account['due'] += row['amount']
        else:
            account['unconfirmed'] += row['amount']
    return {
        **span.fields,'currency':currency(ctx,site_of(ctx)),'items':details,
        'rows':[{'carrier':carrier,**c} for carrier,c in amounts.items()]
    }


@post('/inbound/statements/submit')
def post_charges(ctx):
    carrier, = ctx.fields('carrier')
    span = period.selection(ctx)
    rows = accounts(ctx,span)
    if ctx.data.get('charges'):
        selected = set(ctx.data['charges'])
        rows = [r for r in rows if r['id'] in selected]
    choose = [r for r in rows if not r['expense'] and r['status']=='confirmed']
    if not choose:
        raise BusinessError('账期内没有已对账未报支的收货费用')
    applicant = office.operator(ctx)
    data = {
        'applicant':applicant,'dept':ctx.data.get('dept','配送中心'),'payee':carrier,'kind':'company',
        'incurred':ctx.data.get('date') or span.end,
        'purpose':carrier+' '+span.start+' 至 '+span.end+' 装卸费',
        'lines':[{'type':'warehouse','ref':row['id'],'amount':row['amount'],
                  'detail':row['day']+' '+(row['plate'] or '')+' '+row['visit']} for row in choose]
    }
    result = expense.submit(Request(ctx.site,ctx.store_id,data,ctx.db))
    ctx.db.executemany(
        """INSERT INTO dock_payment(fee,expense,visit,carrier,bill_date,submitted,applicant,amount)
           VALUES(?,?,?,?,?,?,?,?)""",
        ((row['id'],result['id'],row['visit'],carrier,data['incurred'],ctx.now,applicant,row['amount'])
         for row in choose))
    return result
