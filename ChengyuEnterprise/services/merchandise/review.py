"""品类月评单，含店长意见、调整清单、下架生效及再上柜。"""

from collections import Counter, defaultdict
import json

from infrastructure.runtime import BusinessError, Request, encode
from infrastructure.transport import get, post
from services.retail import catalog
from services.planning import rules
from services.reporting import period
from . import assortment, baskets, floor, displays


def notes(ctx, key):
    data = ctx.one('SELECT * FROM range_review WHERE id=? AND store_id=?',(key,ctx.store_id),
                   missing='本店未查到品类评审单')
    data['scoring'] = json.loads(data['scoring'])
    data['filters'] = json.loads(data['filters'])
    return data


def extract(row):
    result = dict(row)
    result['data'] = json.loads(result['data'])
    result['action_name'] = assortment.ACTIONS[result['choice']]
    result['result'] = json.loads(result['result']) if result['result'] else None
    return result


def decisions(ctx, key):
    return [extract(row) for row in ctx.db.execute(
        'SELECT * FROM range_decision WHERE review=? ORDER BY position',(key,))]


def examine(ctx, key, state=None):
    form = notes(ctx,key)
    if state and form['state']!=state:
        raise BusinessError('当前评审单状态不能执行此操作')
    return form


def display_rows(ctx, key, rows, current):
    totals = Counter()
    suggested = Counter()
    changed = {}
    alerts = []
    for row in rows:
        code = row['sku']
        action = row['choice']
        totals[action] += 1
        suggested[row['suggested']] += 1
        if row['suggested']!=row['choice']:
            changed[code] = row['remarks']
        if action=='remove' and row['data']['locked']:
            alerts.append({'sku':code,'text':'固定陈列需联系楼层签收'})
        if action=='remove' and row['data']['available_milli']>0:
            alerts.append({'sku':code,'text':'门店可售余量需要另行处理'})
        if action in ('introduce','expand','reduce') and not row['remarks']:
            alerts.append({'sku':code,'text':'待确认陈列建议'})
    preview = rows
    if current.get('choice'):
        preview = [r for r in preview if r['choice']==current['choice']]
    if current.get('sku'):
        preview = [r for r in preview if r['sku']==current['sku']]
    return {
        'id':key,'statistics':dict(totals),'recommendations':dict(suggested),
        'revisions':changed,'alerts':alerts,'entries':len(rows),**baskets.sliced(preview,current)
    }


@get('/range/reviews/<key>')
def detail(ctx, key):
    doc = notes(ctx,key)
    return {**doc,**display_rows(ctx,key,decisions(ctx,key),ctx.data)}


@get('/range/reviews')
def index(ctx):
    sql = 'SELECT * FROM range_review WHERE store_id=?'
    args = [ctx.store_id]
    if ctx.data.get('department'):
        sql += ' AND department=?'
        args.append(ctx.data['department'])
    if ctx.data.get('state'):
        sql += ' AND state=?'
        args.append(ctx.data['state'])
    return ctx.page(sql,args,order='created DESC,id DESC')


@post('/range/reviews')
def create(ctx):
    opts = ctx.data
    name, = ctx.fields('title')
    result = assortment.table(ctx,opts)
    active = assortment.sort_rows(result['results'],opts)
    if opts.get('actions'):
        requested = baskets.codes(opts['actions'])
        active = [r for r in active if r['suggestion'] in requested]
    if opts.get('top'):
        active = active[:int(opts['top'])]
    if not active:
        raise BusinessError('指定范围暂无商品')
    key = ctx.serial('PM')
    effective = opts.get('effective',ctx.today)
    ctx.db.execute(
        """INSERT INTO range_review(id,store_id,title,starts,ends,author,state,created,department,
           scoring,filters) VALUES(?,?,?,?,?,?,'draft',?,?,?,?)""",
        (key,ctx.store_id,name,result['from'],result['to'],floor.user(ctx),ctx.now,
         opts.get('category'),encode(result['policy']),encode(opts)))
    ctx.db.executemany(
        """INSERT INTO range_decision(review,position,sku,reason,score,margin,sales,tickets,suggested,
              choice,data,start_date) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
        ((key,n,r['sku'],r['description'],r['score'],r['margin'],r['net'],r['tickets'],
          r['suggestion'],r['suggestion'],encode(r),effective) for n,r in enumerate(active,1)))
    return detail(ctx,key)


@post('/range/reviews/<key>/decide')
def edit(ctx, key):
    examine(ctx,key,'draft')
    lines, = ctx.fields('lines')
    current = {r['sku']:r for r in decisions(ctx,key)}
    for row in lines:
        sku = row['sku']
        if sku not in current:
            raise BusinessError('所选商品未参加本轮月评')
        entry = current[sku]
        choice = row.get('choice',entry['choice'])
        if choice not in assortment.ACTIONS:
            raise BusinessError('请选择商品部登记的处理意见')
        when = period.date_of(row.get('effective') or entry['start_date'])
        remark = row.get('remarks',entry['remarks'])
        working = entry['data']
        for k in ('destination','face','depth','price','safety_days','minimum'):
            if k in row:
                working[k] = row[k]
        ctx.db.execute(
            """UPDATE range_decision SET choice=?,remarks=?,start_date=?,data=?
               WHERE review=? AND sku=?""",(choice,remark,when.isoformat(),encode(working),key,sku))
    return detail(ctx,key)


@post('/range/reviews/<key>/submit')
def submit(ctx, key):
    examine(ctx,key,'draft')
    ctx.db.execute("UPDATE range_review SET state='submitted',note=? WHERE id=?",
                   (ctx.data.get('note'),key))
    return detail(ctx,key)


@post('/range/reviews/<key>/approve')
def approve(ctx, key):
    document = examine(ctx,key,'submitted')
    sign = ctx.data.get('approve',True)
    state = 'approved' if sign else 'draft'
    ctx.db.execute(
        """UPDATE range_review SET state=?,note=?,approver=?,confirmed=? WHERE id=?""",
        (state,ctx.data.get('note',document['note']),floor.user(ctx),ctx.now,key))
    return detail(ctx,key)


def activate(ctx, doc, entry, active):
    sku = entry['sku']
    day = entry['start_date']
    reason = entry['remarks'] or entry['reason']
    ctx.db.execute(
        """INSERT OR REPLACE INTO local_range(store_id,sku,effective,active,origin,reason)
           VALUES(?,?,?,?,?,?)""",(ctx.store_id,sku,day,int(active),doc['id'],reason))
    closed = []
    if not active:
        for spot in floor.positions(ctx,day,sku=sku):
            floor.remove(ctx,spot['id'],day)
            closed.append(spot['fixture'])
    return {'state':'ready','listed':active,'effective':day,'closed':closed}


def promotion(ctx, doc, entry):
    item = entry['data']
    if 'price' not in item:
        return {'state':'pending','recipient':'价格岗','reference':entry['sku']}
    terms = {
        'price':int(item['price']),'sku':entry['sku'],'effective':entry['start_date'],
        'operator':floor.user(ctx),'reason':doc['title']
    }
    child = Request(ctx.site,ctx.store_id,terms,ctx.db)
    change = catalog.adjust_price(child,entry['sku'])
    return {'state':'ready','rate':change['id'],'price':change['price']}


def space(ctx, doc, data):
    entry = data['data']
    code = entry['sku']
    action = data['choice']
    when = data['start_date']
    places = floor.positions(ctx,when,sku=code)
    location = entry.get('destination') or (places[0]['fixture'] if places else None)
    if not location:
        return {'state':'pending','recipient':'楼面主管','reference':code}
    previous = next((r for r in places if r['fixture']==location),{})
    current = previous.get('face',0)
    increase = 2 if action!='reduce' else -1
    facing = int(entry.get('face') or max(1,current+increase))
    depth = int(entry.get('depth') or previous.get('depth',4))
    rack = floor.fixture(ctx,location)
    used = floor.load(floor.positions(ctx,when,code=location))['facing']
    if facing+used-current>rack['capacity']:
        return {'state':'pending','recipient':rack['lead'],'reference':code,'required':facing-current}
    if previous:
        floor.remove(ctx,previous['id'],when)
    result = floor.put(ctx,code,location,when,{'face':facing,'depth':depth},doc['title'],doc['id'])
    return {'state':'ready','fixture':location,'position':result['id'],'face':facing,'depth':depth}


def replenish(ctx, doc, row):
    terms = row['data']
    days = int(terms.get('safety_days') or 5)
    default = max(terms['pack']*1000,days*(terms.get('per_day') or 0))
    data = {
        'title':doc['title'],'sku':row['sku'],'warehouse_id':ctx.store['warehouse_id'],
        'starts':row['start_date'],'comment':row['remarks'],'minimum_milli':int(terms.get('minimum',default)),
        'operator':floor.user(ctx),'status':'draft'
    }
    policy = rules.publish(Request(ctx.site,ctx.store_id,data,ctx.db))
    return {'state':'pending','recipient':'商品计划岗','reference':policy['id']}


def process(ctx, doc, row):
    choice = row['choice']
    if choice in ('restore','remove'):
        return activate(ctx,doc,row,choice=='restore')
    if choice in ('expand','reduce','introduce'):
        return space(ctx,doc,row)
    if choice=='clear':
        return promotion(ctx,doc,row)
    if choice=='replenish':
        return replenish(ctx,doc,row)
    if choice=='terms':
        return {'state':'pending','recipient':'采购经理','reference':row['data']['supplier']}
    return {'state':'retained'}


@post('/range/reviews/<key>/apply')
def apply(ctx, key):
    form = examine(ctx,key,'approved')
    for row in decisions(ctx,key):
        result = process(ctx,form,row)
        ctx.db.execute(
            'UPDATE range_decision SET result=? WHERE review=? AND position=?',
            (encode(result),key,row['position']))
    ctx.db.execute("UPDATE range_review SET state='issued',executed=? WHERE id=?",(ctx.now,key))
    return detail(ctx,key)


@get('/range/reviews/<key>/pending')
def follow(ctx, key):
    doc = examine(ctx,key,'issued')
    groups = defaultdict(list)
    for line in decisions(ctx,key):
        result = line['result']
        if result['state']!='pending':
            continue
        groups[result['recipient']].append({
            'sku':line['sku'],'name':line['data']['name'],'reference':result.get('reference'),
            'choice':line['choice'],'remarks':line['remarks'],'day':line['start_date'],
            'required':result.get('required'),'position':line['position']
        })
    return {'id':key,'department':doc['department'],'groups':dict(groups),
            'pending':sum(len(rows) for rows in groups.values())}


@post('/range/reviews/<key>/finish')
def finish(ctx, key):
    examine(ctx,key,'issued')
    rows, = ctx.fields('lines')
    for line in rows:
        position = int(line['position'])
        record = ctx.one(
            'SELECT * FROM range_decision WHERE review=? AND position=?',(key,position),
            missing='月评单无此记录')
        content = json.loads(record['result'])
        content.update(state='ready',done=ctx.now,recipient=floor.user(ctx),receipt=line['receipt'])
        ctx.db.execute(
            'UPDATE range_decision SET result=? WHERE review=? AND position=?',(encode(content),key,position))
    pending = follow(ctx,key)
    if not pending['pending']:
        ctx.db.execute("UPDATE range_review SET state='closed' WHERE id=?",(key,))
    return detail(ctx,key)


@get('/range')
def active(ctx):
    on = ctx.data.get('date',ctx.today)
    sql = """SELECT r.*,i.name,i.unit,i.brand,i.category,i.price,v.title,v.approver,v.confirmed
             FROM local_range r JOIN item i ON r.sku=i.sku JOIN range_review v ON v.id=r.origin
             WHERE r.store_id=? AND r.effective<=? AND r.effective=(
             SELECT max(effective) FROM local_range s WHERE s.sku=r.sku AND s.store_id=r.store_id
             AND s.effective<=?)"""
    params = [ctx.store_id,on,on]
    for k in ('sku','active'):
        if k in ctx.data:
            sql += ' AND r.'+k+'=?'
            params.append(ctx.data[k])
    return ctx.page(sql,params,order='r.effective DESC,r.sku')


@get('/range/<sku>/history')
def history(ctx, sku):
    return ctx.rows(
        """SELECT r.*,v.title,v.approver,v.confirmed FROM local_range r JOIN range_review v ON v.id=r.origin
           WHERE r.sku=? AND r.store_id=? ORDER BY r.effective DESC""",(sku,ctx.store_id))
