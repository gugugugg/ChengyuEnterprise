"""陈列会签单。按购物关联确定调架候选，记录门店意见并跟踪调架表现。"""

from collections import Counter, defaultdict
from datetime import date
import json

from foundation import merchandising
from infrastructure.runtime import BusinessError, encode
from infrastructure.transport import get, post
from services.reporting import period
from . import baskets, floor


def layout(ctx, when):
    by_article = defaultdict(list)
    capacity = Counter()
    displays = []
    fixtures = ctx.rows('SELECT * FROM floor_fixture WHERE store_id=? AND active=1',(ctx.store_id,))
    racks = {r['code']:r for r in fixtures}
    for code,meta in racks.items():
        capacity[code] = meta['capacity']
    for original in floor.positions(ctx,when):
        code = original['fixture']
        if code not in racks:
            continue
        by_article[original['sku']].append(original)
        capacity[code] -= original['face']
    for sku,rows in by_article.items():
        department = rows[0]['category']
        displays.append({
            'code':sku,'shelves':[r['fixture'] for r in rows],'department':department,
            'preferred':[key for key,record in racks.items() if record['family']==department],
            'moved':len(rows)>1,'fixed':any(r['pinned'] for r in rows)
        })
    return by_article,capacity,displays,racks


def find_space(points, original, anchors, space, amount, racks, family, extras):
    suggested = []
    for target,value in space.items():
        if value<amount or target in original:
            continue
        zone = racks[target]
        if zone['family'] and zone['family']!=family and not extras:
            continue
        best = points.nearest(target,anchors)
        if not best:
            continue
        suggested.append((best.distance,zone['family']!=family,target))
    return min(suggested,default=None)


def pairing(ctx, data):
    period_sample = period.selection(ctx,data)
    when = data.get('effective') or ctx.today
    options = dict(data,branches=[ctx.store_id],top=0,group='sku')
    sample = baskets.links(ctx,period_sample,options)
    stock,spaces,displays,racks = layout(ctx,when)
    edges = floor.links(ctx)
    travel = floor.FloorMap(edges)
    minimum = int(data.get('separation',3))
    limit = int(data.get('slots',8))
    matches = merchandising.adjacency(
        sample,displays,edges,minimum_distance=minimum,same_department=baskets.switches(data,'same'),
        selected=baskets.codes(data.get('base')))
    names = {sku:rows[0]['name'] for sku,rows in stock.items()}
    assigned = set()
    offers = []
    others = Counter()
    for row in matches['proposals']:
        sku = row['move']
        if sku in assigned:
            others['already_planned'] += 1
            continue
        if len(offers)>=limit:
            others['reserve'] += 1
            continue
        placement = stock[sku][0]
        amount = int(data.get('face',placement['face']))
        depth = int(data.get('depth',placement['depth']))
        nearby = find_space(
            travel,row['from'],row['near'],spaces,amount,racks,placement['category'],
            baskets.switches(data,'cross_display'))
        if not nearby or nearby[0]>=row['distance']:
            others['no_improvement'] += 1
            continue
        steps,_,destination = nearby
        spaces[destination] -= amount
        assigned.add(sku)
        related = row['related'] if sku==row['base'] else row['base']
        offers.append({
            'sku':sku,'name':names[sku],'original':placement['fixture'],'destination':destination,
            'face':amount,'depth':depth,'priority':len(offers)+1,
            'pair':related,'pair_name':names[related],'expected':row['margin'],
            'reason':'联购 %d 笔，从 %d 步缩至 %d 步'%(row['purchases'],row['distance'],steps),
            'purchases':row['purchases'],'distance':row['distance'],'proposed_steps':steps
        })
    others['unmapped'] = len(matches['missing'])
    return {
        'date':when,'store_id':ctx.store_id,'sample':sample['sample'],'window':period_sample.fields,
        'candidates':len(matches['proposals']),'deferred':dict(others),'items':offers,
        'currency':ctx.store['currency'],'missing':matches['missing'][:10]
    }


@get('/floor/association')
def recommend(ctx):
    return pairing(ctx,ctx.data)


def add(ctx, key, line, n):
    code = line['sku']
    dest = line['destination']
    rack = floor.fixture(ctx,dest)
    entry = floor.positions(ctx,ctx.today,sku=code,code=line.get('original'))
    if not entry:
        raise BusinessError('未查到 '+code+' 的原始货位')
    current = entry[0]
    ctx.db.execute(
        """INSERT INTO display_change(proposal,position,sku,pair,original,destination,reason,face,
               depth,expected,priority,active,notes)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (key,n,code,line.get('pair'),current['fixture'],rack['code'],line.get('reason','楼层调整'),
         int(line.get('face',current['face'])),int(line.get('depth',current['depth'])),
         int(line.get('expected',0)),int(line.get('priority',n)),int(line.get('active',True)),
         line.get('notes')))


def header(ctx, key):
    doc = ctx.one('SELECT * FROM floor_event WHERE id=? AND store_id=?',(key,ctx.store_id),
                  missing='找不到本店调架单')
    for field in ('conditions','summary','comparison'):
        if doc[field]:
            doc[field] = json.loads(doc[field])
    return doc


def changes(ctx, key):
    return ctx.rows(
        """SELECT d.*,p.name,p.category,n.name AS pair_name,f.name AS proposed_name
           FROM display_change d JOIN item p ON p.sku=d.sku LEFT JOIN item n ON n.sku=d.pair
           JOIN floor_fixture f ON f.store_id=? AND f.code=d.destination
           WHERE d.proposal=? ORDER BY priority,position""",(ctx.store_id,key))


def review(ctx, data, rows):
    by_sku,capacity,_,racks = layout(ctx,data['effective'])
    messages = []
    occupied = set()
    for row in rows:
        if not row['active']:
            continue
        sku = row['sku']
        requested = row['destination']
        location = row['original']
        item = next((r for r in by_sku[sku] if r['fixture']==location),None)
        def record(message):
            messages.append({'position':row['position'],'sku':sku,'message':message})
        if not item:
            record('原货位未陈列该商品')
            continue
        if requested not in racks:
            record('目的货架已停用')
            continue
        if item['pinned'] and not data['conditions'].get('release'):
            record('请联系品类经理解除固定陈列')
        if sku in occupied:
            record('同一商品有重复调整')
        if requested==location:
            record('调架前后货架相同')
        occupied.add(sku)
        if not data['conditions'].get('extra'):
            capacity[location] += item['face']
        capacity[requested] -= row['face']
        if capacity[requested]<0:
            record('目的货架缺少 %d 个排面'%-capacity[requested])
    return {'issues':messages,'accepted':len(occupied),'free':dict(capacity)}


@get('/floor/proposals/<key>')
def detail(ctx, key):
    doc = header(ctx,key)
    items = changes(ctx,key)
    result = {**doc,'items':items}
    if doc['stage'] in ('draft','submitted'):
        result.update(review(ctx,doc,items))
    return result


@get('/floor/proposals')
def directory(ctx):
    query = 'SELECT * FROM floor_event WHERE store_id=?'
    args = [ctx.store_id]
    if ctx.data.get('stage'):
        query += ' AND stage=?'
        args.append(ctx.data['stage'])
    return ctx.page(query,args,order='created DESC,id DESC')


@post('/floor/proposals')
def create(ctx):
    period_sample = period.selection(ctx)
    data = ctx.data
    day = data.get('effective',ctx.today)
    if data.get('lines'):
        summary = {}
        lines = data['lines']
    else:
        result = pairing(ctx,data)
        lines = result.pop('items')
        summary = result
    if not lines:
        raise BusinessError('没有符合条件的陈列调整')
    key = ctx.serial('TP')
    ctx.db.execute(
        """INSERT INTO floor_event(id,store_id,title,stage,effective,sample_start,sample_end,
             author,created,conditions,summary) VALUES(?,?,?,'draft',?,?,?,?,?,?,?)""",
        (key,ctx.store_id,data.get('title','品类调架 '+day),day,*period_sample.values,
         floor.user(ctx),ctx.now,encode({k:v for k,v in data.items() if k!='lines'}),encode(summary)))
    for i,line in enumerate(lines,1):
        add(ctx,key,line,i)
    return detail(ctx,key)


@post('/floor/proposals/<key>/edit')
def edit(ctx, key):
    doc = header(ctx,key)
    if doc['stage']!='draft':
        raise BusinessError('请退回商品部后再调整')
    if ctx.data.get('effective'):
        ctx.db.execute('UPDATE floor_event SET effective=? WHERE id=?',(ctx.data['effective'],key))
    for edit in ctx.data.get('lines',[]):
        n = edit.get('position')
        if not n:
            next_id = ctx.value('SELECT max(position)+1 FROM display_change WHERE proposal=?',(key,),default=1)
            add(ctx,key,edit,next_id)
            continue
        row = ctx.one('SELECT * FROM display_change WHERE proposal=? AND position=?',(key,n),
                      missing='未找到需调整的行')
        row.update({k:edit[k] for k in ('destination','notes','reason') if k in edit})
        floor.fixture(ctx,row['destination'])
        for field in ('priority','active','face','depth'):
            if field in edit:
                row[field] = int(edit[field])
        ctx.db.execute(
            """UPDATE display_change SET destination=:destination,face=:face,depth=:depth,
               priority=:priority,active=:active,notes=:notes,reason=:reason
               WHERE proposal=:proposal AND position=:position""",row)
    return detail(ctx,key)


@post('/floor/proposals/<key>/submit')
def submit(ctx, key):
    doc = detail(ctx,key)
    if doc['stage']!='draft' or doc['issues'] or not doc['accepted']:
        raise BusinessError('请完成陈列单复核后重新提交')
    ctx.db.execute("UPDATE floor_event SET stage='submitted' WHERE id=?",(key,))
    return detail(ctx,key)


@post('/floor/proposals/<key>/return')
def reject(ctx, key):
    doc = header(ctx,key)
    if doc['stage']!='submitted':
        raise BusinessError('没有待复核意见')
    note, = ctx.fields('comment')
    ctx.db.execute("UPDATE floor_event SET stage='draft',comments=? WHERE id=?",(note,key))
    return detail(ctx,key)


def apply(ctx, data, row):
    start = data['effective']
    conditions = data['conditions']
    if not conditions.get('extra'):
        for item in floor.positions(ctx,start,sku=row['sku']):
            floor.remove(ctx,item['id'],start)
    form = {'face':row['face'],'depth':row['depth'],'through':conditions.get('through')}
    new = floor.put(ctx,row['sku'],row['destination'],start,form,data['title'],data['id'])
    ctx.db.execute(
        'UPDATE display_change SET result=? WHERE proposal=? AND position=?',
        (new['id'],data['id'],row['position']))


@post('/floor/proposals/<key>/approve')
def sign(ctx, key):
    doc = detail(ctx,key)
    if doc['stage']!='submitted' or doc['issues']:
        raise BusinessError('请重新核实货位与排面')
    for row in doc['items']:
        if row['active']:
            apply(ctx,doc,row)
    ctx.db.execute(
        """UPDATE floor_event SET stage='confirmed',decided=?,signer=?,comments=? WHERE id=?""",
        (ctx.now,floor.user(ctx),ctx.data.get('comment'),key))
    return detail(ctx,key)

def measure(ctx, change_rows, window, options):
    goods = list({row['sku'] for row in change_rows})
    filters = {k:v for k,v in options.items()
               if k in ('member_id','weekdays','source','operator_filter','hour','only_members','gifts','deduct')}
    filters.update(group='sku',branches=[ctx.store_id],base=goods,top=0)
    analysis = baskets.links(ctx,window,filters)
    categories = {r['article']:r for r in analysis['articles']}
    couples = {(r['base'],r['related']):r for r in analysis['pairs']}
    values = {}
    for item in change_rows:
        sku = item['sku']
        article = categories.get(sku,{})
        peer = couples.get((sku,item['pair']),{})
        values[item['position']] = {
            'visits':article.get('visits',0),'profit':article.get('margin',0),'sales':article.get('net',0),
            'exposure':article.get('penetration_bp',0),'pairs':peer.get('together',0),
            'correlation':peer.get('lift_bp'),'conversion':peer.get('confidence_bp'),
            'pair_amount':peer.get('basket_total',0),'paired_margin':peer.get('related_margin',0)
        }
    return {'sample':analysis['sample'],'interval':window.fields,'observations':values}


def comparison(ctx, doc):
    items = [row for row in changes(ctx,doc['id']) if row['active']]
    start = period.date_of(doc['effective'])
    end = period.date_of(ctx.data.get('to') or ctx.today)
    through = doc['conditions'].get('through')
    if through:
        end = min(period.date_of(through),end)
    current = period.Interval(start,end)
    previous = current.prior(ctx.data.get('comparison','previous'))
    before = measure(ctx,items,previous,doc['conditions'])
    after = measure(ctx,items,current,doc['conditions'])
    output = []
    for row in items:
        a = before['observations'][row['position']]
        b = after['observations'][row['position']]
        delta = {name:b[name]-a[name] for name in a if a[name] is not None and b[name] is not None}
        output.append({
            'position':row['position'],'sku':row['sku'],'name':row['name'],'pair':row['pair'],
            'source':row['original'],'destination':row['destination'],'before':a,'after':b,
            'difference':delta,'change_bp':period.percentages(delta['sales'],a['sales']),
            'revenue_per_face':period.ratio(b['sales'],row['face']),
            'comment':row['notes']
        })
    before.pop('observations')
    after.pop('observations')
    return {
        'proposal':doc['id'],'currency':ctx.store['currency'],'before':before,'after':after,'items':output,
        'improved':sum(1 for r in output if r['difference']['profit']>0),
        'margin_difference':sum(r['difference']['profit'] for r in output)
    }


@get('/floor/proposals/<key>/impact')
def follow(ctx, key):
    doc = header(ctx,key)
    if doc['stage']=='completed' and not baskets.switches(ctx.data,'refresh'):
        return doc['comparison']
    if doc['stage'] not in ('confirmed','completed') or doc['effective']>ctx.today:
        raise BusinessError('陈列单尚未生效')
    return comparison(ctx,doc)


@post('/floor/proposals/<key>/complete')
def finish(ctx, key):
    evaluation = follow(ctx,key)
    summary, = ctx.fields('summary')
    evaluation.update(summary=summary,at=ctx.now,supervisor=floor.user(ctx))
    ctx.db.execute(
        "UPDATE floor_event SET stage='completed',comparison=? WHERE id=?",(encode(evaluation),key))
    return evaluation
