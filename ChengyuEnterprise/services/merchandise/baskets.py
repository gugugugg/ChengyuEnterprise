"""关联购买、商品贡献和客群差异。"""

from collections import defaultdict, Counter

from foundation import merchandising, sales_cube
from infrastructure.runtime import BusinessError
from infrastructure.transport import get, post
from services.reporting import facts, period
from services.roster.calendar import branches


FIELDS = ('sku','category','department','brand','supplier','buyer','origin')
SORTS = ('together','support_bp','confidence_bp','lift_bp','related_margin','related_total','basket_total')
ABC = ('net','margin','quantity','tickets','member_sales','unit_price')


def codes(source):
    if not source:
        return []
    if isinstance(source,str):
        return [s.strip() for s in source.split(',') if s.strip()]
    return list(source)


def switches(data, key, default=False):
    return data.get(key,default) not in ('0','false',False,'no',None)


def branches_in(ctx, data):
    stores = branches(ctx,data)
    currencies = {ctx.site.stores[k]['currency'] for k in stores}
    if len(currencies)!=1:
        raise BusinessError('关联购买按同一结算币种进行，请选同币门店')
    return stores,currencies.pop()


def selected(ctx, span, data, stores):
    options = {}
    for field in ('member_id','source','operator'):
        if data.get(field):
            options[field] = data[field]
    for row in facts.rows(ctx,span,stores,options):
        if data.get('only_members') and not row['member']:
            continue
        if data.get('weekdays') and str(row['weekday']) not in codes(data['weekdays']):
            continue
        if data.get('hour') and row['hour']!=int(data['hour']):
            continue
        yield row


def links(ctx, span, data):
    selected_shops,tender = branches_in(ctx,data)
    field = data.get('group','sku')
    if field not in FIELDS:
        raise BusinessError('请选择关联商品或品牌等品类字段')
    by = data.get('sort','together')
    if by not in SORTS:
        raise BusinessError('请指定关联笔数、出现比例、提升度或关联金额')
    query = selected(ctx,span,data,selected_shops)
    result = merchandising.basket_links(
        query,dimension=field,minimum=int(data.get('minimum',1)),
        include_gifts=switches(data,'gifts'),deduct_returns=switches(data,'deduct',True),
        confidence_bp=int(data.get('confidence_bp',0)),lift_bp=int(data.get('lift_bp',0)),
        order=by,base=codes(data.get('base')),limit=int(data.get('top',5)))
    result.update(branches=selected_shops,currency=tender,**span.fields)
    return result


def names(ctx, field, sample):
    if field=='sku':
        return dict(ctx.db.execute('SELECT sku,name FROM item'))
    if field=='supplier':
        return dict(ctx.db.execute('SELECT id,name FROM vendor'))
    return {r['article']:r['article'] for r in sample['articles']}


def enrich(ctx, sample):
    labels = names(ctx,sample['dimension'],sample)
    for record in sample['articles']:
        record['name'] = labels.get(record['article'],record['article'])
    for row in sample['pairs']:
        row.update(base_name=labels.get(row['base']),related_name=labels.get(row['related']))
    return sample


def sliced(rows, data):
    n = int(data.get('page',1))
    length = int(data.get('limit',60))
    return {'total':len(rows),'page':n,'limit':length,'items':rows[(n-1)*length:n*length]}


@get('/reports/baskets')
def index(ctx):
    frequency = period.selection(ctx)
    sample = enrich(ctx,links(ctx,frequency,ctx.data))
    pairs = sample.pop('pairs')
    goods = sample.pop('articles')
    sample['leaders'] = sorted(goods,key=lambda r:-r['visits'])[:int(ctx.data.get('featured',12))]
    return {**sample,**sliced(pairs,ctx.data)}


@get('/reports/baskets/articles')
def catalog(ctx):
    sample = enrich(ctx,links(ctx,period.selection(ctx),ctx.data))
    field = ctx.data.get('order','visits')
    if field not in ('visits','shared','alone','margin','net','attached','incidence_bp','penetration_bp','basket_average'):
        raise BusinessError('请选择购买笔数、金额、同时购入或渗透率')
    rows = sorted(sample['articles'],key=lambda r:-(r[field] or 0))
    return {'sample':sample['sample'],'currency':sample['currency'],**sliced(rows,ctx.data)}


@get('/reports/baskets/receipts')
def baskets(ctx):
    data = ctx.data
    window = period.selection(ctx)
    shops,tender = branches_in(ctx,data)
    base, = ctx.fields('base')
    both = data.get('related')
    field = data.get('group','sku')
    if field not in FIELDS:
        raise BusinessError('未登记的商品字段')
    purchased = defaultdict(list)
    for row in selected(ctx,window,data,shops):
        if row['action']=='sale':
            purchased[row['ticket']].append(row)
    receipts = []
    for ticket,rows in purchased.items():
        included = {row[field] for row in rows}
        if base not in included or both and both not in included:
            continue
        first = rows[0]
        customer = first['member']
        receipts.append({
            'ticket':ticket,'store':first['store'],'member':customer,'day':first['day'],'at':first['at'],
            'total':sum(r['net'] for r in rows),'margin':sum(r['margin'] for r in rows),
            'distinct':len(included),'quantity':sum(r['quantity'] for r in rows),
            'lines':[{k:r[k] for k in ('line','sku','name','unit','quantity','net','margin')} for r in rows]
        })
    receipts.sort(key=lambda r:r['at'],reverse=True)
    return {'currency':tender,**window.fields,**sliced(receipts,data)}


@get('/reports/baskets/comparison')
def comparison(ctx):
    now = period.selection(ctx)
    old = period.reference(ctx,now)
    left = links(ctx,old,{**ctx.data,'top':0})
    right = links(ctx,now,{**ctx.data,'top':0})
    prior = {(r['base'],r['related']):r for r in left['pairs']}
    current = {(r['base'],r['related']):r for r in right['pairs']}
    changes = []
    for code,peer in sorted(set(prior)|set(current)):
        before = prior.get((code,peer),{})
        after = current.get((code,peer),{})
        matched = after.get('together',0)
        baseline = before.get('together',0)
        changes.append({
            'base':code,'related':peer,'current':matched,'previous':baseline,'delta':matched-baseline,
            'confidence_change':after.get('confidence_bp',0)-before.get('confidence_bp',0),
            'lift_change':after.get('lift_bp',0)-before.get('lift_bp',0),
            'margin_change':after.get('related_margin',0)-before.get('related_margin',0),
            'stage':'stable' if before and after else 'new' if after else 'lost'
        })
    changes.sort(key=lambda row:-abs(row['delta']))
    return {
        'from':now.start,'to':now.end,'comparison':old.fields,'current':right['sample'],
        'previous':left['sample'],'currency':right['currency'],**sliced(changes,ctx.data)
    }


def sale_groups(ctx, span, shops, metric):
    raw = facts.rows(ctx,span,shops,ctx.data)
    for line in raw:
        yield {'code':line[metric],**line}


@get('/reports/margin')
def bridge(ctx):
    metric = ctx.data.get('group','sku')
    if metric not in (*FIELDS,'store'):
        raise BusinessError('按货号、类别、品牌、买手或供应商比较')
    current = period.selection(ctx)
    previous = period.reference(ctx,current)
    shops,tender = branches_in(ctx,ctx.data)
    values = merchandising.margin_walk(
        sale_groups(ctx,previous,shops,metric),sale_groups(ctx,current,shops,metric))
    table = values.pop('products')
    labels = {}
    if metric=='sku':
        labels = dict(ctx.db.execute('SELECT sku,name FROM item'))
    for row in table:
        row['name'] = labels.get(row['code'],row['code'])
    if ctx.data.get('cause'):
        table = [r for r in table if r['main']==ctx.data['cause']]
    return {
        **current.fields,'comparison':previous.fields,'currency':tender,'group':metric,
        **values,**sliced(table,ctx.data)
    }
