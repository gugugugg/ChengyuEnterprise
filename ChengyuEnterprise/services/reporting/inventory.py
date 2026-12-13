"""仓储营业报表。金额随仓库本位币，库存与已预留、冻结的数量分别列示。"""

from collections import Counter, defaultdict
from datetime import timedelta

from infrastructure.runtime import BusinessError
from infrastructure.transport import get
from resources.exchange import TENDER, catalogue_value
from services.stock.layout import site_of
from services.stock.book import as_money
from . import period


BASIS = {
    'category':('i.category','i.category'),
    'supplier':("coalesce(i.supplier,'无')","coalesce(v.name,'未分配')"),
    'sku':('b.sku','i.name'),
    'brand':('i.brand','i.brand'),
    'section':('z.section','z.section'),
    'temperature':('z.temperature','z.temperature'),
    'bin':('b.bin','b.bin'),
    'buyer':('d.buyer','d.buyer'),
    'origin':("coalesce(i.origin,'未登记')","coalesce(i.origin,'未登记')")
}
INCOMING = {
    'receipt':'采购入库','return':'顾客退回','transfer_in':'调拨入库','transfer_back':'退回调拨',
    'cycle_gain':'盘盈','recovered':'找回','opening':'开账','return_vendor_in':'补发'
}
OUTGOING = {
    'sale':'门店销售','online':'线上交付','transfer_out':'调拨出库','vendor_return':'采购退回',
    'write_off':'报损','cycle_loss':'盘亏','scrap':'销毁','sample':'样品领用'
}
MONEY = ('value','retail','reserved_value','blocked_value','available_value')
QUANTITY = ('qty_milli','reserved_milli','blocked_milli','available_milli','shortage_milli')
COUNTS = ('products','low_stock','empty','negative','inactive')
COLUMNS = (*COUNTS,*QUANTITY,*MONEY)


def currency(ctx, warehouse):
    return TENDER[ctx.site.depots[warehouse]['region']]


def restrictions(data):
    clauses = []
    values = []
    for field,expr in (
        ('sku','b.sku'),('category','i.category'),('supplier','i.supplier'),('bin','b.bin'),
        ('section','z.section'),('buyer','d.buyer'),('temperature','z.temperature'),
        ('brand','i.brand'),('origin','i.origin')
    ):
        if data.get(field):
            clauses.append(expr+'=?')
            values.append(data[field])
    if data.get('q'):
        clauses.append('(b.sku LIKE ? OR i.name LIKE ? OR i.barcode LIKE ?)')
        values.extend(['%'+data['q']+'%']*3)
    if data.get('active')=='1':
        clauses.append('i.active=1')
    if data.get('active')=='0':
        clauses.append('i.active=0')
    if data.get('balance')=='empty':
        clauses.append('b.on_hand_milli=0')
    if data.get('balance')=='positive':
        clauses.append('b.on_hand_milli>0')
    if data.get('balance')=='low':
        clauses.append('b.on_hand_milli-b.reserved_milli-b.blocked_milli<=b.reorder_milli')
    if data.get('balance')=='blocked':
        clauses.append('b.blocked_milli>0')
    return (' AND '+' AND '.join(clauses) if clauses else ''),values


def contents(ctx, warehouse, data, group):
    if group not in BASIS:
        raise BusinessError('请选择商品或仓储维度')
    code,title = BASIS[group]
    additional,values = restrictions(data)
    return ctx.db.execute(
        f"""SELECT {code} AS code,{title} AS title,b.sku,b.on_hand_milli,b.reserved_milli,
                b.blocked_milli,b.cost,b.reorder_milli,b.bin,b.last_counted,b.modified_at,
                i.price,i.active,i.category,i.name,i.shelf_days,i.supplier,i.unit,z.temperature
            FROM wh.balance b JOIN item i ON i.sku=b.sku
            JOIN wh.bay z ON z.warehouse_id=b.warehouse_id AND z.code=b.bin
            LEFT JOIN vendor v ON v.id=i.supplier
            LEFT JOIN department d ON d.name=i.category
            WHERE b.warehouse_id=?{additional} ORDER BY code,b.sku""",
        (warehouse,*values))


def numbers(record, tender):
    qty = record['on_hand_milli']
    reserved = record['reserved_milli']
    blocked = record['blocked_milli']
    available = qty-reserved-blocked
    cost = record['cost']
    price = catalogue_value(record['price'],tender)
    shortage = max(0,record['reorder_milli']-available)
    return {
        'products':1,'qty_milli':qty,'reserved_milli':reserved,
        'available_milli':available,'blocked_milli':blocked,
        'shortage_milli':shortage,'empty':int(not qty),'negative':int(qty<0),
        'low_stock':int(available<=record['reorder_milli']),'inactive':int(not record['active']),
        'value':as_money(cost,qty),'retail':as_money(price,qty),
        'reserved_value':as_money(cost,reserved),'blocked_value':as_money(cost,blocked),
        'available_value':as_money(cost,available)
    }


def ratios(row):
    row['realizable'] = row['retail']-row['value']
    row['margin_bp'] = period.percentages(row['realizable'],row['retail'])
    row['availability_bp'] = period.percentages(row['available_milli'],row['qty_milli'])
    row['unavailable'] = row['reserved_value']+row['blocked_value']
    return row


def balance(ctx, data):
    group = data.get('group','category')
    warehouse = site_of(ctx,data.get('warehouse_id'))
    tender = currency(ctx,warehouse)
    amounts = defaultdict(Counter)
    labels = {}
    details = {}
    for r in contents(ctx,warehouse,data,group):
        key = r['code'] or '—'
        labels[key] = r['title'] or '—'
        amounts[key].update(numbers(r,tender))
        if group=='sku':
            details[key] = {k:r[k] for k in ('category','bin','unit','cost','reorder_milli','last_counted','supplier')}
    totals = ratios({k:sum(x[k] for x in amounts.values()) for k in COLUMNS})
    rows = []
    for key,values in amounts.items():
        row = {'code':key,'name':labels[key],group:key,**details.get(key,{}),**values}
        row['share_bp'] = period.percentages(row['value'],totals['value'])
        rows.append(ratios(row))
    sort = data.get('sort','value')
    if sort not in (*COLUMNS,'share_bp','margin_bp','availability_bp','code','name'):
        raise BusinessError('请选择报表中的排序字段')
    rows.sort(key=lambda r:r[sort] or 0, reverse=data.get('order','desc')=='desc')
    return {
        'warehouse_id':warehouse,'group':group,'currency':tender,'date':ctx.today,'size':len(rows),
        'rows':rows[:int(data['top'])] if data.get('top') else rows,'totals':totals
    }


@get('/reports/inventory')
def inventory(ctx):
    return balance(ctx,ctx.data)


@get('/reports/inventory/warehouses')
def hub(ctx):
    locations = []
    for key,depot in ctx.site.depots.items():
        record = balance(ctx,{**ctx.data,'warehouse_id':key})
        locations.append({**depot,'currency':record['currency'],**record['totals']})
    return locations


def expiry_band(days, edges):
    if days is None:
        return '常温长效'
    if days < 0:
        return '过期'
    if not days:
        return '今日到期'
    last = 0
    for edge in edges:
        if days <= edge:
            return '%d–%d天'%(last+1,edge)
        last = edge
    return '超过%d天'%last


@get('/reports/inventory/expiry')
def expiration(ctx):
    warehouse = site_of(ctx)
    on = period.date_of(ctx.data.get('as_of') or ctx.today)
    bands = sorted(int(n) for n in ctx.data.get('bands','3,7,15,30,60,90').split(','))
    sql = """SELECT l.id,l.warehouse_id,l.sku,l.batch,l.status,l.qty_milli,l.bin,l.expires,l.receipt,
                    l.made,l.received_at,l.supplier_id,l.cost,i.name,i.unit,i.category
             FROM wh.lot l JOIN item i ON i.sku=l.sku
             WHERE l.warehouse_id=? AND l.qty_milli>0"""
    args = [warehouse]
    for name,expr in (('sku','l.sku'),('supplier','l.supplier_id'),('category','i.category'),
                      ('status','l.status'),('bin','l.bin')):
        if ctx.data.get(name):
            sql += ' AND '+expr+'=?'
            args.append(ctx.data[name])
    if ctx.data.get('due'):
        sql += ' AND l.expires<=?'
        args.append((on+timedelta(days=int(ctx.data['due']))).isoformat())
    group = ctx.data.get('group','category')
    if group not in ('sku','category','status','supplier_id','bin','batch'):
        raise BusinessError('请选择库存分类')
    rows = []
    buckets = defaultdict(Counter)
    groups = defaultdict(Counter)
    for record in ctx.db.execute(sql+' ORDER BY l.expires IS NULL,l.expires,l.sku',args):
        days = (period.date_of(record['expires'])-on).days if record['expires'] else None
        band = expiry_band(days,bands)
        if ctx.data.get('band') and ctx.data['band']!=band:
            continue
        amount = as_money(record['cost'],record['qty_milli'])
        quantity = record['qty_milli']
        summary = {'batches':1,'value':amount,'qty_milli':quantity}
        buckets[band].update(summary)
        total = groups[record[group]]
        total[band] += amount
        total['value'] += amount
        total['qty_milli'] += quantity
        total['batches'] += 1
        if days is not None and days<=bands[0]:
            total['urgent'] += amount
        if ctx.data.get('detail') and (not ctx.data.get('top') or len(rows)<int(ctx.data['top'])):
            rows.append({**dict(record),'days':days,'band':band,'value':amount})
    return {
        'currency':currency(ctx,warehouse),'warehouse_id':warehouse,'date':on.isoformat(),
        'bands':[{'name':name,**values} for name,values in buckets.items()],
        'groups':[{'name':name,**values} for name,values in groups.items()],
        'rows':rows,'value':sum(r['value'] for r in buckets.values())
    }
