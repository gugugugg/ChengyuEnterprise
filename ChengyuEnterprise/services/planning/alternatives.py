"""可替代商品和地区调剂。采购谈判与仓库调剂都以已核定的基本单位换算。"""

from collections import Counter, defaultdict
from math import ceil
import json

from infrastructure.runtime import BusinessError, encode
from infrastructure.transport import get, post
from services.reporting.period import date_of
from services.stock.layout import site_of
from services.stock import book
from . import demand, rules, reviews


REASONS = {
    'short':'缺货代供','brand':'同等级更换','case':'整件规格','season':'季节替换',
    'recipe':'加工用料','renew':'换代商品'
}


def rule(ctx, key):
    return ctx.one('SELECT * FROM substitution WHERE id=?',(key,),missing='替代关系不存在')


def article(ctx, sku):
    return ctx.one('SELECT * FROM item WHERE sku=?',(sku,),missing='该货号未登记')


@post('/planning/substitutes')
def create(ctx):
    original,new = ctx.fields('original','replacement')
    before = article(ctx,original)
    after = article(ctx,new)
    if not after['active'] or original==new:
        raise BusinessError('替代货号须为另一种在售商品')
    factor = int(ctx.data.get('multiply',1))
    basis = int(ctx.data.get('divide',1))
    if min(factor,basis)<1:
        raise BusinessError('请填写有效的换算比例')
    if before['unit']!=after['unit'] and 'divide' not in ctx.data:
        raise BusinessError('跨单位换算请给出替代比')
    warehouse = None if ctx.data.get('group') else site_of(ctx)
    key = ctx.serial('SB')
    start = date_of(ctx.data.get('starts') or ctx.today)
    until = date_of(ctx.data['ends']) if ctx.data.get('ends') else None
    kind = ctx.data.get('kind','short')
    if kind not in REASONS:
        raise BusinessError('请选用登记的替代类型')
    ctx.db.execute(
        """INSERT INTO substitution(id,warehouse_id,original,replacement,multiply,divide,allowed,
               kind,starts,ends,priority,reason,author,status,updated)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,'active',?)""",
        (key,warehouse,original,new,factor,basis,ctx.data.get('allowed','purchase'),kind,
         start.isoformat(),until and until.isoformat(),int(ctx.data.get('priority',0)),
         ctx.data.get('reason'),rules.user(ctx),ctx.now))
    return rule(ctx,key)


@post('/planning/substitutes/<key>/suspend')
def suspend(ctx, key):
    previous = rule(ctx,key)
    status = 'active' if ctx.data.get('enable') else 'suspended'
    ctx.db.execute(
        'UPDATE substitution SET status=?,updated=?,reason=? WHERE id=?',
        (status,ctx.now,ctx.data.get('reason') or previous['reason'],key))
    return rule(ctx,key)


@get('/planning/substitutes')
def index(ctx):
    query = """SELECT r.*,a.name AS original_name,b.name AS replacement_name,
               a.unit AS original_unit,b.unit AS replacement_unit
               FROM substitution r JOIN item a ON a.sku=r.original JOIN item b ON b.sku=r.replacement
               WHERE (r.warehouse_id=? OR r.warehouse_id IS NULL)"""
    values = [site_of(ctx)]
    for k in ('original','replacement','allowed','kind','status'):
        if ctx.data.get(k):
            query += ' AND r.'+k+'=?'
            values.append(ctx.data[k])
    return ctx.page(query,values,order='r.priority DESC,r.starts DESC,r.id DESC')


def choices(ctx, warehouse, original, on, source):
    return ctx.rows(
        """SELECT r.*,p.name,p.category,p.unit,p.size,p.supplier,p.weighted,p.sale_pack,
                  p.origin,p.shelf_days,b.on_hand_milli,b.reserved_milli,b.blocked_milli,b.cost
             FROM substitution r JOIN item p ON p.sku=r.replacement
               JOIN wh.balance b ON b.sku=p.sku AND b.warehouse_id=?
            WHERE r.original=? AND r.status='active' AND p.active
              AND (r.warehouse_id=? OR r.warehouse_id IS NULL)
              AND r.starts<=? AND (r.ends IS NULL OR r.ends>=?) AND r.allowed IN (?,'both')
            ORDER BY r.priority DESC,r.warehouse_id DESC,r.starts DESC,r.id DESC""",
        (warehouse,original,warehouse,on,on,source))


def scaled(units, candidate, pack):
    requested = (units*candidate['multiply']+candidate['divide']-1)//candidate['divide']
    if not candidate['weighted']:
        requested = ceil(requested/1000)*1000
    if pack:
        group = candidate['sale_pack']*1000
        requested = (requested+group-1)//group*group
    return requested


def options(ctx, row, head, data):
    original = row['sku']
    count = int(data.get('qty_milli',row['planned_milli']))
    source = data.get('source','purchase')
    warehouse = data.get('from_warehouse') or head['warehouse_id']
    results = []
    for entry in choices(ctx,warehouse,original,head['as_of'],source):
        sku = entry['replacement']
        qty = scaled(count,entry,data.get('case_order',False))
        value = book.as_money(entry['cost'],qty)
        ready = entry['on_hand_milli']-entry['blocked_milli']-entry['reserved_milli']
        equivalent = qty*entry['divide']//entry['multiply']
        results.append({
            **entry,'qty_milli':qty,'equivalent_milli':equivalent,'cost_total':value,
            'difference':value-book.as_money(row['price'],count),'original_milli':count,
            'area':warehouse,'available_milli':ready,'can_ship':ready>=qty,
            'reason_name':REASONS[entry['kind']],'source':source
        })
    return results


@get('/planning/reviews/<key>/lines/<position>/options')
def list_options(ctx, key, position):
    head = reviews.document(ctx,key)
    line = reviews.one(ctx,key,position)
    return {'plan':key,'sku':line['sku'],'name':line['name'],'rows':options(ctx,line,head,ctx.data)}


def add_row(ctx, plan, sku, action):
    settings = json.loads(plan['options'])
    for field in ('skus','sku','supplier','category','q','brand','bin','scope'):
        settings.pop(field,None)
    model = demand.Demand(ctx,{**settings,'sku':sku})
    basis = model.estimate(sku)
    index = ctx.value('SELECT max(position) FROM supply_plan_row WHERE plan_id=?',(plan['id'],))+1
    reviews.register(ctx,plan['id'],index,basis)
    reviews.revise(ctx,plan,{'position':index,**action})
    return index


def reduce(ctx, head, line, qty, reason):
    if qty>line['planned_milli'] or qty<=0:
        raise BusinessError('本次调整量应在已选购数量内')
    reviews.revise(ctx,head,{
        'position':line['position'],'planned_milli':line['planned_milli']-qty,'explanation':reason
    })


@post('/planning/reviews/<key>/lines/<position>/replace')
def replace(ctx, key, position):
    head = reviews.active(ctx,key,'draft')
    line = reviews.one(ctx,key,position)
    ref, = ctx.fields('rule')
    candidates = options(ctx,line,head,ctx.data)
    selected = next((r for r in candidates if r['id']==ref),None)
    if not selected:
        raise BusinessError('未找到适用的替代货号')
    warehouse = ctx.data.get('from_warehouse')
    quantity = selected['original_milli']
    reason = ctx.data.get('reason') or selected['reason_name']
    reduce(ctx,head,line,quantity,reason)
    index = add_row(ctx,head,selected['replacement'],{
        'planned_milli':selected['qty_milli'],'expected':line['expected'],
        'source':selected['source'],'from_warehouse':warehouse,'explanation':reason
    })
    ctx.db.execute('UPDATE supply_plan SET revision=revision+1,updated=? WHERE id=?',(ctx.now,key))
    reviews.amend(ctx,key,'replace',old={'sku':line['sku'],'quantity':quantity},
                  new={'rule':ref,'position':index,'quantity':selected['qty_milli']},
                  position=int(position),note=reason)
    return reviews.detail(ctx,key)


class RegionalPool:
    """同地区库存扣除周转底线，再按需求日期和计划优先级安排调出。"""

    def __init__(self, ctx, area, replenish):
        self.ctx = ctx
        self.site = area
        self.retain = replenish
        self.balance = {}
        self.sources = ctx.data.get('sources') or [
            key for key,row in ctx.site.depots.items()
            if row['region']==ctx.site.depots[area]['region'] and key!=area
        ]

    def available(self, warehouse, sku):
        key = warehouse,sku
        if key not in self.balance:
            record = book.get_stock(self.ctx,warehouse,sku)
            hold = record['reorder_milli']*self.retain//10000
            self.balance[key] = {
                'sku':sku,'warehouse_id':warehouse,'name':self.ctx.site.depots[warehouse]['name'],
                'available_milli':record['available_milli'],'retained_milli':hold,
                'offer_milli':max(0,record['available_milli']-hold),
                'cost':record['cost'],'promised_milli':0
            }
        return self.balance[key]

    def offer(self, row):
        results = []
        for code in self.sources:
            if code==self.site:
                continue
            option = self.available(code,row['sku'])
            can_send = option['offer_milli']-option['promised_milli']
            if can_send>0:
                results.append(option)
        return sorted(results,key=lambda item:(item['cost'],-item['offer_milli']))

    def allocate(self, row, unit):
        requested = row['planned_milli']
        offers = []
        for entry in self.offer(row):
            free = entry['offer_milli']-entry['promised_milli']
            lot = row['pack_milli'] if unit=='case' else 1
            sent = min(requested,free)//lot*lot
            if not sent:
                continue
            entry['promised_milli'] += sent
            requested -= sent
            offers.append({
                'from_warehouse':entry['warehouse_id'],'warehouse_name':entry['name'],'qty_milli':sent,
                'value':book.as_money(entry['cost'],sent),'saving':book.as_money(row['price']-entry['cost'],sent)
            })
            if not requested:
                break
        return {
            'sku':row['sku'],'position':row['position'],'requested_milli':row['planned_milli'],
            'allocated_milli':row['planned_milli']-requested,'purchase_milli':requested,
            'name':row['name'],'unit':row['unit'],'due':row['expected'],'offers':offers
        }


def schedule(ctx, plan):
    preference = ctx.data.get('priority','due')
    pack = ctx.data.get('pack','piece')
    pool = RegionalPool(ctx,plan['warehouse_id'],int(ctx.data.get('retain_bp',10000)))
    rows = [line for line in plan['lines'] if line['selection']=='include' and line['source']=='purchase']
    selection = ctx.data.get('positions')
    if selection:
        rows = [line for line in rows if line['position'] in selection]
    if preference=='cash':
        rows.sort(key=lambda r:-r['amount'])
    elif preference=='stock':
        rows.sort(key=lambda r:r['coverage_days'])
    else:
        rows.sort(key=lambda r:(r['expected'],r['coverage_days']))
    result = [pool.allocate(r,pack) for r in rows]
    summaries = defaultdict(Counter)
    for entry in result:
        for fragment in entry['offers']:
            summaries[fragment['from_warehouse']].update(
                lines=1,units=fragment['qty_milli'],amount=fragment['value'],saved=fragment['saving'])
    return {
        'plan':plan['id'],'revision':plan['revision'],'warehouse_id':plan['warehouse_id'],
        'rows':result,'by_source':[{'warehouse_id':key,**values} for key,values in summaries.items()],
        'shelves':list(pool.balance.values()),'allocated_milli':sum(r['allocated_milli'] for r in result),
        'purchase_milli':sum(r['purchase_milli'] for r in result)
    }


@post('/planning/reviews/<key>/sharing')
def preview(ctx, key):
    return schedule(ctx,reviews.detail(ctx,key))


@post('/planning/reviews/<key>/distribute')
def distribute(ctx, key):
    plan = reviews.active(ctx,key,'draft')
    proposal = schedule(ctx,reviews.detail(ctx,key))
    reason = ctx.data.get('reason','地区仓调剂')
    for position in proposal['rows']:
        if not position['offers']:
            continue
        old = reviews.one(ctx,key,position['position'])
        reduce(ctx,plan,old,position['allocated_milli'],reason)
        new_lines = []
        for portion in position['offers']:
            new_lines.append(add_row(ctx,plan,position['sku'],{
                'planned_milli':portion['qty_milli'],'source':'transfer',
                'from_warehouse':portion['from_warehouse'],'explanation':reason,'expected':position['due']
            }))
        reviews.amend(ctx,key,'share',old=position['requested_milli'],
                      new={'purchase':position['purchase_milli'],'transfers':new_lines},
                      position=position['position'],note=reason)
    ctx.db.execute('UPDATE supply_plan SET revision=revision+1,updated=? WHERE id=?',(ctx.now,key))
    return reviews.detail(ctx,key)
