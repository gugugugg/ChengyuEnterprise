"""进销存台账、库存卡和日均库存。时间切面以保管仓当地营业日为准。"""

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from zoneinfo import ZoneInfo

from infrastructure.runtime import BusinessError
from infrastructure.transport import get
from services.stock.book import as_money, get_stock
from services.stock.layout import site_of
from . import inventory, period


IN = {'opening':'期初移交','receive':'采购','return':'顾客退回','transfer_in':'调入',
      'transfer_back':'调拨退回','gain':'盘盈'}
OUT = {'sale':'门店销售','online':'线上销售','vendor_return':'采购退出',
       'transfer_out':'调出','loss':'报损','waste':'退货报损','dispose':'销毁','pick':'领出',
       'loss_count':'盘亏'}
TITLES = {**IN,**OUT,'other_in':'其他收货','other_out':'其他发出','count':'盘点调整'}


def direction(kind, delta):
    if kind=='count':
        return 'gain' if delta>0 else 'loss_count'
    if kind in TITLES:
        return kind
    return 'other_in' if delta>0 else 'other_out'


def unit_cost(cost, milli):
    return (cost*abs(milli)+500)//1000


def stock_captions(data, alias='i'):
    where = []
    terms = []
    for name in ('sku','category','supplier','brand','unit','origin'):
        if data.get(name):
            where.append(alias+'.'+name+'=?')
            terms.append(data[name])
    return (' AND '+' AND '.join(where) if where else ''), terms


def flow_rows(ctx, warehouse, span, data):
    conditions,terms = stock_captions(data)
    sql = """SELECT m.id,m.sku,m.kind,m.delta_milli,m.balance_milli,m.cost,
                    m.ref,m.operator,m.created_at,m.reason,m.batch,i.name,i.category,
                    i.unit,i.supplier,i.brand
             FROM wh.movement m JOIN item i ON i.sku=m.sku
             WHERE m.warehouse_id=? AND m.created_at>=? AND m.created_at<?"""
    params = [warehouse,span.start,(span.last+period.DAY).isoformat(),*terms]
    if data.get('operation'):
        conditions += ' AND m.kind=?'
        params.append(data['operation'])
    if data.get('operator'):
        conditions += ' AND m.operator=?'
        params.append(data['operator'])
    return ctx.db.execute(sql+conditions+' ORDER BY m.created_at,m.rowid',params)


def stock_lines(ctx, warehouse, span, data):
    first = span.start
    after = (span.last+period.DAY).isoformat()
    clauses,params = stock_captions(data)
    marker = ' AND m.sku=?' if data.get('sku') else ''
    item_filter = [data['sku']] if marker else []
    return ctx.db.execute(
        f"""WITH changes AS (
             SELECT m.sku,
               SUM(delta_milli) AS all_units,
               SUM(CASE WHEN created_at>=? THEN delta_milli ELSE 0 END) AS later,
               SUM(CASE WHEN created_at<? THEN
                        (julianday(?)-julianday(substr(created_at,1,10)))*delta_milli ELSE 0 END)
                        AS stock_days,
               MAX(CASE WHEN created_at<? AND kind IN ('sale','online') THEN created_at END) AS last_sale,
               MAX(CASE WHEN created_at<? AND kind='receive' THEN created_at END) AS last_purchase
             FROM wh.movement m WHERE m.warehouse_id=? AND created_at>=? {marker} GROUP BY m.sku)
            SELECT b.sku,b.bin,b.cost,b.reorder_milli,b.on_hand_milli,b.reserved_milli,b.blocked_milli,
                   i.category,i.supplier,i.name,i.unit,i.active,i.brand,i.origin,i.weighted,i.price,
                   b.on_hand_milli-COALESCE(changes.all_units,0) AS initial,
                   b.on_hand_milli-COALESCE(changes.later,0) AS final,
                   COALESCE(changes.stock_days,0) AS stock_days,
                   changes.last_sale,changes.last_purchase
            FROM wh.balance b JOIN item i ON i.sku=b.sku LEFT JOIN changes ON changes.sku=b.sku
            WHERE b.warehouse_id=? {clauses} ORDER BY b.sku""",
        (after,after,after,after,after,warehouse,first,*item_filter,warehouse,*params))


def group_key(row, group):
    if group=='all':
        return 'ALL','全仓'
    if group not in ('sku','category','supplier','brand','origin','unit','bin'):
        raise BusinessError('请按仓储商品属性分组')
    key = row[group] or '其他'
    return key,row['name'] if group=='sku' else key


@dataclass
class Changes:
    name: str
    quantities: Counter = field(default_factory=Counter)
    costs: Counter = field(default_factory=Counter)
    events: Counter = field(default_factory=Counter)
    tags: dict = field(default_factory=dict)

    def census(self, row, days):
        n = self.quantities
        n['products'] += 1
        n['opening_units'] += row['initial']
        n['ending_units'] += row['final']
        n['daily_units'] += row['initial']*days+int(row['stock_days'])
        self.costs['initial'] += as_money(row['cost'],row['initial'])
        self.costs['final'] += as_money(row['cost'],row['final'])
        average = round(row['initial']+row['stock_days']/days)
        self.costs['daily'] += as_money(row['cost'],average)
        for tag in ('last_sale','last_purchase'):
            if row[tag] and self.tags.get(tag,'')<row[tag]:
                self.tags[tag] = row[tag]
        if n['products']==1:
            self.tags.update(category=row['category'],unit=row['unit'],bin=row['bin'],supplier=row['supplier'])
        elif n['products']==2:
            for tag in ('category','unit','bin','supplier'):
                self.tags.pop(tag,None)

    def receive(self, verb, qty, value, changes):
        self.quantities[verb] += qty
        self.costs[verb] += value
        self.events[verb] += changes


def metrics(key, group, span):
    q,c,n = group.quantities,group.costs,group.events
    incoming = sum(q[t] for t in (*IN,'other_in'))
    outgoing = sum(q[t] for t in (*OUT,'other_out'))
    credits = sum(c[t] for t in (*IN,'other_in'))
    expenses = sum(c[t] for t in (*OUT,'other_out'))
    sold = q['sale']+q['online']-q['return']
    cost = c['sale']+c['online']-c['return']
    mean = round(q['daily_units']/span.days)
    waste = c['loss']+c['dispose']+c['waste']+c['loss_count']
    return {
        'code':key,'name':group.name,**group.tags,'products':q['products'],
        'opening_milli':q['opening_units'],'closing_milli':q['ending_units'],
        'opening':c['initial'],'closing':c['final'],'received':credits,'issued':expenses,
        'in_milli':incoming,'out_milli':outgoing,'sale_milli':sold,'sale_cost':cost,
        'transfer_milli':q['transfer_in']-q['transfer_out']+q['transfer_back'],
        'purchase_milli':q['receive']-q['vendor_return'],'average_milli':mean,'average':c['daily'],
        'reconcile_milli':q['opening_units']+incoming-outgoing-q['ending_units'],
        'reprice':c['final']-c['initial']-credits+expenses,
        'turns_bp':period.percentages(cost,c['daily']),
        'turn_days':period.ratio(span.days*c['daily'],cost),
        'cover_days':period.ratio(span.days*q['ending_units'],sold),
        'shrinkage':waste,'shrinkage_bp':period.percentages(waste,c['initial']+credits),
        'documents':sum(n.values()),'operations':[
            {'kind':kind,'name':TITLES[kind],'qty_milli':q[kind],'amount':c[kind],'entries':count}
            for kind,count in sorted(n.items())]
    }


def summed(ctx,warehouse,span,filters):
    clauses,terms = stock_captions(filters)
    return ctx.db.execute(
        f"""SELECT m.sku,m.kind,(delta_milli<0) AS outbound,SUM(abs(delta_milli)) AS qty,
             SUM((m.cost*abs(delta_milli)+500)/1000) AS value,COUNT(*) AS changes
           FROM wh.movement m JOIN item i ON i.sku=m.sku WHERE m.warehouse_id=?
           AND m.created_at>=? AND m.created_at<? {clauses}
           GROUP BY m.sku,m.kind,outbound""",
        (warehouse,span.start,(span.last+period.DAY).isoformat(),*terms))


def waterfall(ctx, warehouse, span, filters, dimension):
    lines = {}
    categories = {}
    overall = Changes('全部')
    for record in stock_lines(ctx,warehouse,span,filters):
        key,label = group_key(record,dimension)
        cell = lines.setdefault(key,Changes(label))
        categories[record['sku']] = cell
        cell.census(record,span.days)
        overall.census(record,span.days)
    for row in summed(ctx,warehouse,span,filters):
        if row['sku'] not in categories:
            continue
        group = categories[row['sku']]
        kind = direction(row['kind'],-1 if row['outbound'] else 1)
        for cell in (overall,group):
            cell.receive(kind,row['qty'],row['value'],row['changes'])
    return [metrics(label,cell,span) for label,cell in lines.items()],metrics('ALL',overall,span)


@get('/reports/inventory/flow')
def summary(ctx):
    warehouse = site_of(ctx)
    span = period.selection(ctx)
    group = ctx.data.get('group','category')
    lines,total = waterfall(ctx,warehouse,span,ctx.data,group)
    if ctx.data.get('status')=='unsold':
        lines = [r for r in lines if not r['sale_milli'] and r['closing_milli']>0]
    if ctx.data.get('status')=='short':
        lines = [r for r in lines if r['sale_milli']>0 and r['cover_days']<int(ctx.data.get('coverage',7))]
    if ctx.data.get('status')=='exception':
        lines = [r for r in lines if r['reconcile_milli'] or r['reprice']]
    sort = ctx.data.get('sort','sale_cost')
    if sort not in total or sort in ('operations','name'):
        sort = 'sale_cost'
    lines.sort(key=lambda r:r[sort] or 0,reverse=ctx.data.get('order','desc')=='desc')
    return {
        **span.fields,'warehouse_id':warehouse,'currency':inventory.currency(ctx,warehouse),
        'group':group,'rows':lines[:int(ctx.data['top'])] if ctx.data.get('top') else lines,
        'size':len(lines),'totals':total
    }

def resolve_links(ctx, movement):
    kind = movement['kind']
    doc = movement['ref']
    if kind in ('sale','online'):
        return ctx.one(
            """SELECT id AS ref,store_id,net AS amount,source,currency,status,created_at
               FROM ticket WHERE id=?""",(doc,))
    if kind=='receive':
        return ctx.one(
            """SELECT g.id AS ref,g.purchase_id,g.operator,g.created_at,g.accepted_cost AS amount,
               p.currency,p.supplier_id,p.supplier_name FROM goods_note g JOIN purchase p
               ON p.id=g.purchase_id WHERE g.id=?""",(doc,))
    if kind=='return':
        return ctx.one(
            """SELECT id AS ref,order_id,store_id,amount,currency,status,created_at
               FROM refund WHERE id=?""",(doc,))
    if kind.startswith('transfer_'):
        return ctx.one(
            """SELECT id AS ref,warehouse_id,to_warehouse_id,created_at,received_at,status
               FROM wh.transfer WHERE id=?""",(doc,))
    if kind=='vendor_return':
        return ctx.one('SELECT * FROM vendor_claim WHERE id=?',(doc,))
    return None


@get('/reports/inventory/card')
def card(ctx):
    sku, = ctx.fields('sku')
    source = site_of(ctx)
    window = period.selection(ctx)
    stock = get_stock(ctx,source,sku)
    census = next(stock_lines(ctx,source,window,{'sku':sku}))
    running = census['initial']
    day_rows = defaultdict(Counter)
    changes = []
    actual = running
    for r in flow_rows(ctx,source,window,{'sku':sku}):
        delta = r['delta_milli']
        running += delta
        actual = r['balance_milli']
        kind = direction(r['kind'],delta)
        amount = unit_cost(r['cost'],delta)
        changes.append({
            'id':r['id'],'at':r['created_at'],'title':TITLES[kind],'kind':kind,
            'qty_milli':delta,'value':amount if delta>0 else -amount,'unit_cost':r['cost'],
            'book_milli':running,'after_milli':actual,'gap_milli':running-actual,
            'reference':r['ref'],'batch':r['batch'],'operator':r['operator'],'reason':r['reason']
        })
        if ctx.data.get('trace')=='1':
            changes[-1]['source'] = resolve_links(ctx,r)
            changes[-1]['parts'] = ctx.rows(
                """SELECT t.*,l.receipt,l.supplier_id FROM wh.trace t LEFT JOIN wh.lot l
                   ON t.lot_id=l.id WHERE t.movement_id=? ORDER BY t.position""",(r['id'],))
        day = day_rows[r['created_at'][:10]]
        day['in'] += max(0,delta)
        day['out'] += max(0,-delta)
        day['turnover'] += amount if delta>0 else -amount
        day['changes'] += 1
    trend = []
    daily = census['initial']
    for day in window:
        dates = day.isoformat()
        values = day_rows[dates]
        opening = daily
        daily += values['in']-values['out']
        trend.append({
            'date':dates,'opening':opening,'closing':daily,'gain':values['in'],'usage':values['out'],
            'change':values['turnover'],'entries':values['changes']
        })
    return {
        'warehouse_id':source,'currency':inventory.currency(ctx,source),'sku':sku,'name':stock['name'],
        'unit':stock['unit'],**window.fields,'opening_milli':census['initial'],'closing_milli':running,
        'current_milli':stock['on_hand_milli'],'expected_milli':census['final'],
        'entries':changes,'daily':trend,'differences':sum(1 for row in changes if row['gap_milli'])
    }


@get('/reports/inventory/bridge')
def bridge(ctx):
    sku, = ctx.fields('sku')
    window = period.selection(ctx)
    locations = []
    moves = defaultdict(list)
    for warehouse,depot in ctx.site.depots.items():
        info = next(stock_lines(ctx,warehouse,window,{'sku':sku}),None)
        if not info:
            continue
        turnover = Counter()
        for row in flow_rows(ctx,warehouse,window,{'sku':sku}):
            kind = direction(row['kind'],row['delta_milli'])
            turnover[kind] += row['delta_milli']
            if kind.startswith('transfer_'):
                moves[row['ref']].append({
                    'id':row['id'],'at':row['created_at'],'kind':kind,
                    'warehouse_id':warehouse,'qty_milli':row['delta_milli'],'batch':row['batch']
                })
        locations.append({
            'warehouse_id':warehouse,'name':depot['name'],'start':info['initial'],'end':info['final'],
            'net':sum(turnover.values()),'rows':dict(turnover),
            'transfer':sum(v for k,v in turnover.items() if k.startswith('transfer_'))
        })
    transit = []
    for key,events in moves.items():
        entry = ctx.one('SELECT * FROM wh.transfer WHERE id=?',(key,))
        transit.append({'id':key,'origin':entry['warehouse_id'],'destination':entry['to_warehouse_id'],
                        'status':entry['status'],'events':events,'in_transit':-sum(e['qty_milli'] for e in events)})
    return {
        **window.fields,'sku':sku,'warehouses':locations,'transfers':transit,
        'in_transit_milli':sum(row['in_transit'] for row in transit),
        'change':sum(row['net'] for row in locations)
    }


@get('/reports/inventory/disposal')
def losses(ctx):
    warehouse = site_of(ctx)
    window = period.selection(ctx)
    group = ctx.data.get('group','category')
    if group not in ('sku','category','supplier','operator','reason','batch','kind'):
        raise BusinessError('请选择损耗的分析维度')
    buckets = defaultdict(Counter)
    units = Counter()
    for row in flow_rows(ctx,warehouse,window,ctx.data):
        kind = direction(row['kind'],row['delta_milli'])
        if kind not in ('loss','waste','dispose','loss_count','gain'):
            continue
        code = row[group] or '未归类'
        qty = -row['delta_milli']
        amount = as_money(row['cost'],qty)
        values = buckets[code]
        for dest in (units,values):
            dest['changes'] += 1
            dest['loss_milli'] += max(0,qty)
            dest['recovered_milli'] += max(0,-qty)
            dest['value'] += amount
            dest[kind] += amount
    result = [{'code':k,**r,'share_bp':period.percentages(r['value'],units['value'])}
              for k,r in buckets.items()]
    result.sort(key=lambda r:r['value'],reverse=True)
    return {**window.fields,'group':group,'currency':inventory.currency(ctx,warehouse),
            'warehouse_id':warehouse,'rows':result,'totals':dict(units)}


@get('/reports/inventory/aging')
def aging(ctx):
    warehouse = site_of(ctx)
    day = period.date_of(ctx.data.get('as_of') or ctx.today)
    cuts = sorted({int(value) for value in ctx.data.get('bands','7,15,30,60,90,180').split(',')})
    query = """SELECT l.sku,l.batch,l.received_at,l.qty_milli,l.cost,l.status,l.bin,l.expires,
                      i.category,i.supplier,i.name
               FROM wh.lot l JOIN item i ON i.sku=l.sku
               WHERE l.warehouse_id=? AND l.qty_milli>0 AND l.received_at<?"""
    extra,args = stock_captions(ctx.data)
    groups = defaultdict(Counter)
    details = defaultdict(Counter)
    for row in ctx.db.execute(query+extra,(warehouse,(day+period.DAY).isoformat(),*args)):
        elapsed = (day-period.date_of(row['received_at'][:10])).days
        limit = next((n for n in cuts if elapsed<=n),None)
        label = str(limit) if limit is not None else str(cuts[-1])+'+'
        qty = row['qty_milli']
        amount = as_money(row['cost'],qty)
        age = groups[label]
        age.update(value=amount,qty_milli=qty,batches=1,exposure_days=amount*elapsed)
        if row['status']!='available':
            age['blocked'] += amount
        values = details[row['category']]
        values['value'] += amount
        values[label] += amount
        values['age_weight'] += amount*elapsed
    result = []
    for label in [str(n) for n in cuts]+[str(cuts[-1])+'+']:
        line = groups[label]
        result.append({'upper':label,'value':line['value'],'qty_milli':line['qty_milli'],
                       'batches':line['batches'],'blocked':line['blocked'],
                       'average_days':period.ratio(line['exposure_days'],line['value'])})
    rows = []
    for name,values in sorted(details.items()):
        rows.append({'category':name,**values,'average_days':period.ratio(values['age_weight'],values['value'])})
    return {
        'warehouse_id':warehouse,'as_of':day.isoformat(),'currency':inventory.currency(ctx,warehouse),
        'bands':result,'rows':rows,'total':sum(r['value'] for r in result)
    }
