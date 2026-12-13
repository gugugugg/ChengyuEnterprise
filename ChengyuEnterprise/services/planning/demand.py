"""商品部次日计划。从销售流水恢复需求，批次计算与单行重算共用本表。"""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import timedelta
from functools import cached_property

from foundation.abi import RegisterError
from foundation.forecast import stock_sheet
from infrastructure.runtime import BusinessError
from infrastructure.transport import get, post
from services.reporting.inventory import currency
from services.reporting.period import Interval, DAY, date_of, percentages
from services.stock.book import as_money
from services.stock.layout import site_of
from . import rules


def items(ctx, warehouse, data):
    sql = """SELECT i.sku,i.unit,i.weighted,i.name,i.supplier,i.category,i.sale_pack,i.shelf_days,
                i.brand,i.barcode,i.active,i.created_on,i.size,i.price,i.tax_bp,b.on_hand_milli,b.blocked_milli,
                b.reserved_milli,b.reorder_milli,b.bin,b.cost,v.name AS supplier_name,v.lead_days,
                v.status AS vendor_state,v.currency AS vendor_currency,v.minimum_order,v.freight_threshold
             FROM wh.balance b JOIN item i ON b.sku=i.sku LEFT JOIN vendor v ON v.id=i.supplier
             WHERE b.warehouse_id=?"""
    args = [warehouse]
    for option in ('sku','category','supplier','brand'):
        if data.get(option):
            sql += ' AND i.'+option+'=?'
            args.append(data[option])
    if data.get('skus'):
        codes = data['skus'].split(',') if isinstance(data['skus'],str) else data['skus']
        sql += ' AND i.sku IN ('+','.join('?' for _ in codes)+')'
        args.extend(codes)
    if not data.get('include_inactive'):
        sql += ' AND i.active'
    if data.get('scope')=='short':
        sql += ' AND b.on_hand_milli-b.reserved_milli-b.blocked_milli<b.reorder_milli'
    if data.get('q'):
        sql += ' AND (i.sku LIKE ? OR i.name LIKE ? OR i.barcode LIKE ?)'
        args.extend(['%'+data['q']+'%']*3)
    if data.get('bin'):
        sql += ' AND b.bin=?'
        args.append(data['bin'])
    return ctx.rows(sql+' ORDER BY i.sku',args)


def sale_units(ctx, warehouse, first, until, selected=None):
    source = """SELECT sku,substr(created_at,1,10) AS duty,SUM(-delta_milli) AS sold
                FROM wh.movement WHERE warehouse_id=? AND created_at>=? AND created_at<?
                AND kind IN ('sale','online')"""
    args = [warehouse,first,until]
    if selected and len(selected)<100:
        source += ' AND sku IN ('+','.join('?' for _ in selected)+')'
        args.extend(selected)
    days = defaultdict(Counter)
    for row in ctx.db.execute(source+' GROUP BY sku,duty',args):
        days[row['sku']][row['duty']] = row['sold']
    return days


def incoming(ctx, warehouse):
    orders = defaultdict(list)
    for r in ctx.db.execute(
        """SELECT p.id AS ref,l.sku,p.supplier_id AS sender,coalesce(l.expected,p.expected) AS expected,
                 l.qty_milli-l.received_milli AS quantity,p.created_at AS issued
           FROM purchase p JOIN purchase_line l ON l.purchase_id=p.id
           WHERE p.warehouse_id=? AND p.status IN ('ordered','partial')
                 AND l.qty_milli>l.received_milli""",(warehouse,)):
        orders[r['sku']].append({'source':'purchase',**dict(r)})
    for r in ctx.db.execute(
        """SELECT t.id AS ref,l.sku,t.warehouse_id AS sender,t.created_at AS issued,
                l.qty_milli-l.received_milli-l.rejected_milli AS quantity
           FROM wh.transfer t JOIN wh.transfer_item l ON t.id=l.transfer_id
           WHERE t.to_warehouse_id=? AND t.status='transit'
             AND l.qty_milli>l.received_milli+l.rejected_milli""",(warehouse,)):
        expected = date_of(r['issued'][:10])+DAY
        orders[r['sku']].append({'source':'transfer',**dict(r),'expected':expected.isoformat()})
    return orders


def arrivals(orders, day, days):
    pending = 0
    delayed = 0
    first = None
    timing = Counter()
    for order in orders:
        due = date_of(order['expected'])
        delta = max(0,(due-day).days)
        if due<day:
            delayed += order['quantity']
        if delta<=days:
            timing[delta] += order['quantity']
            pending += order['quantity']
            first = delta if first is None else min(first,delta)
    return {
        'incoming':pending,'arrival_days':first or 0,'overdue':delayed,
        'schedule':[{'date':(day+offset*DAY).isoformat(),'qty_milli':qty}
                    for offset,qty in sorted(timing.items())]
    }


def article_key(row):
    return {key:row[key] for key in (
        'sku','name','unit','weighted','category','bin','cost','supplier','supplier_name',
        'on_hand_milli','blocked_milli','reserved_milli','reorder_milli','vendor_currency','shelf_days'
    )}


class Demand:
    def __init__(self, ctx, data):
        self.ctx = ctx
        self.data = data
        self.warehouse = site_of(ctx,data.get('warehouse_id'))
        self.money = currency(ctx,self.warehouse)
        self.date = date_of(data['as_of']) if data.get('as_of') else date_of(ctx.today)+DAY
        self.rows = {r['sku']:r for r in items(ctx,self.warehouse,data)}
        self.policies = rules.active(ctx,self.warehouse,self.date.isoformat())
        self.window = max([r.get('history_days') or 0 for r in self.policies]+[
            int(data.get('history_days',0)),rules.DEFAULT['history_days']
        ])
        self.notices = defaultdict(list)
        for row in rules.exceptions(ctx,self.warehouse,self.since,self.date.isoformat()):
            self.notices[row['date']].append(row)

    @property
    def since(self):
        return (self.date-self.window*DAY).isoformat()

    @cached_property
    def days(self):
        return sale_units(self.ctx,self.warehouse,self.since,self.date.isoformat(),list(self.rows))

    @cached_property
    def pending(self):
        return incoming(self.ctx,self.warehouse)

    @cached_property
    def obligations(self):
        return dict(self.ctx.db.execute(
            """SELECT sku,SUM(qty_milli-used_milli-released_milli)
               FROM wh.hold WHERE warehouse_id=? AND status='held' GROUP BY sku""",(self.warehouse,)))

    @cached_property
    def stores(self):
        return [r['id'] for r in self.ctx.site.stores.values() if r['warehouse_id']==self.warehouse]

    def rule(self, item):
        return rules.effective(self.policies,item,self.warehouse,self.date.isoformat(),self.data)

    def history(self, item, count):
        values = self.days[item['sku']]
        start = self.date-count*DAY
        history = []
        alterations = []
        for i in range(count):
            day = (start+i*DAY).isoformat()
            change = self.notices[day]
            if change:
                figure,notes = rules.trading_day(change,item,day,values[day])
                alterations.extend(notes)
                history.append(figure)
            else:
                history.append(values[day])
        return history,alterations

    def estimate(self, sku, detail=False):
        if sku not in self.rows:
            raise BusinessError('该货号未在当前仓库经营',404)
        item = self.rows[sku]
        policy,contents = self.rule(item)
        available = item['on_hand_milli']-item['reserved_milli']-item['blocked_milli']
        face = policy['face_milli']*(len(self.stores) if policy['use_store_count'] else 1)
        days = policy['review_days']+policy['lead_days']
        pending = arrivals(self.pending[sku],self.date,days)
        history,changes = self.history(item,policy['history_days'])
        definition = {
            'method':policy['method'],'lead_days':policy['lead_days'],'review_days':policy['review_days'],
            'pack_size':policy['pack_milli'],'order_min':policy['minimum_milli'],'face_stock':face,
            'life_limit':policy['maximum_milli'],'on_hand':available,'committed':self.obligations.get(sku,0),
            'season_bp':policy['season_bp'],'trend_bp':policy['trend_bp'],'safety_bp':policy['safety_bp'],
            'incoming':pending['incoming'],'arrival_days':pending['arrival_days']
        }
        try:
            modeled = stock_sheet(self.date.isoformat(),history,definition,detail=detail)
        except (RegisterError,ValueError) as problem:
            raise BusinessError(f"请检查 {sku} 的营业情况和订货参数。{problem}") from problem
        order = modeled['suggested']
        badges = []
        if pending['overdue']:
            badges.append('late')
        if modeled['cover_days']<policy['lead_days']:
            badges.append('urgent')
        if item['vendor_state']!='active':
            badges.append('supplier')
        if modeled['clipped']:
            badges.append('capped')
        if order>0 and modeled['days_used']==modeled['zero_days']:
            badges.append('initial')
        if item['shelf_days'] and item['shelf_days']<days:
            badges.append('short_life')
        result = {
            **article_key(item),'available_milli':available,'as_of':self.date.isoformat(),
            'warehouse_id':self.warehouse,'currency':self.money,
            'issued_milli':sum(self.days[sku].values()),'on_order_milli':pending['incoming'],
            'late_milli':pending['overdue'],'delivery':modeled['arrival'],'policy':policy,
            'advice_milli':order,'amount':as_money(item['cost'],order),'markers':badges,
            'due_days':modeled['cover_days'],'coverage_milli':modeled['expected'],
            'need_milli':modeled['target'],'closing_milli':modeled['planned_balance'],
            'difference_milli':modeled['gap'],'history_length':modeled['days_used']
        }
        if detail:
            result.update(source=contents,notices=changes,planning=modeled,parameters=definition,
                          supplies=self.pending[sku],schedule=pending['schedule'],stores=self.stores)
        return result

    def prepare(self, keep_all=False):
        choice = []
        for sku in self.rows:
            record = self.estimate(sku)
            if keep_all or record['advice_milli'] or record['late_milli']:
                choice.append(record)
        return choice


@get('/planning/demand/<sku>')
def read(ctx, sku):
    model = Demand(ctx,{**ctx.data,'sku':sku})
    return model.estimate(sku,True)


@post('/planning/simulate')
def simulate(ctx):
    sku, = ctx.fields('sku')
    cases = ctx.data.get('alternatives') or [{'method':name} for name in rules.METHODS]
    results = []
    for alternative in cases:
        model = Demand(ctx,{**ctx.data,**alternative})
        entry = model.estimate(sku,True)
        result = entry['planning']
        results.append({
            'name':alternative.get('name',rules.METHODS[result['method']]),
            'method':result['method'],'advice_milli':entry['advice_milli'],
            'amount':entry['amount'],'arrival':entry['delivery'],'curve':result['calendar'],
            'need_milli':entry['need_milli'],'gap':result['gap'],'cover_days':result['cover_days'],
            'safety':result['safety'],'above_minimum':result['excess'],'markers':entry['markers']
        })
    return {'sku':sku,'as_of':entry['as_of'],'currency':entry['currency'],'alternatives':results}

def advice(ctx, form):
    model = Demand(ctx,form)
    rows = model.prepare(form.get('show')=='all')
    marker = form.get('marker')
    if marker:
        rows = [r for r in rows if marker in r['markers']]
    totals = {
        'requested':len(model.rows),'listed':len(rows),'positive':sum(r['advice_milli']>0 for r in rows),
        'urgent':sum('urgent' in r['markers'] for r in rows),
        'value':sum(r['amount'] for r in rows),'quantity_milli':sum(r['advice_milli'] for r in rows),
        'late_milli':sum(r['late_milli'] for r in rows)
    }
    bids = defaultdict(Counter)
    for row in rows:
        values = bids[row['supplier']]
        values.update(value=row['amount'],qty_milli=row['advice_milli'],items=1)
    suppliers = []
    for supplier, amounts in bids.items():
        company = ctx.one('SELECT * FROM vendor WHERE id=?',(supplier,))
        if not company:
            continue
        order = amounts['value']
        suppliers.append({
            'id':supplier,'name':company['name'],**amounts,'minimum':company['minimum_order'],
            'remaining':max(0,company['minimum_order']-order),'exempt':order>=company['freight_threshold']
        })
    mode = form.get('sort')
    if mode=='cost':
        rows.sort(key=lambda r:(-r['amount'],r['sku']))
    elif mode=='sku':
        rows.sort(key=lambda r:r['sku'])
    else:
        rows.sort(key=lambda r:(r['due_days'],-r['difference_milli'],r['sku']))
    page = int(form.get('page',1))
    size = int(form.get('limit',40))
    return {
        'as_of':model.date.isoformat(),'warehouse_id':model.warehouse,'currency':model.money,
        'totals':totals,'suppliers':suppliers,'total':len(rows),'page':page,'limit':size,
        'items':rows[(page-1)*size:page*size]
    }


@get('/planning/demand')
def forecast(ctx):
    return advice(ctx,ctx.data)
