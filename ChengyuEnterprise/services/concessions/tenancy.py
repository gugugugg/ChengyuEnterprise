"""铺位面积、租区使用和柜号沿革。"""

from collections import Counter, defaultdict
import json

from infrastructure.runtime import BusinessError, encode
from infrastructure.transport import get, post
from services.reporting import period
from . import office


def unit(ctx, code):
    result = ctx.one('SELECT * FROM mall.mall_unit WHERE store_id=? AND code=?',
                     (ctx.store_id,code),missing='未登记本店铺位')
    result['facilities'] = json.loads(result['facilities'] or '[]')
    return result


def current(ctx, key):
    return ctx.one(
        '''SELECT l.*,t.name AS legal,t.alias,t.contact,u.zone,u.floor,u.kind,u.line_leader,
                  u.area AS total_area,u.location,u.name AS location_name
             FROM mall.counter_right l JOIN mall.tenant t ON t.id=l.tenant
             JOIN mall.mall_unit u ON u.code=l.unit AND u.store_id=l.store_id
             WHERE l.id=?''',(key,),missing='联营登记号不存在')


def valid(lease, day):
    return (lease['starts']<=day and (not lease['ends'] or day<=lease['ends'])
            and lease['status'] in ('operating','leaving','ended'))


def occupancy(ctx, code, begin=None, end=None, except_key=None):
    clauses = ["store_id=?","unit=?","status NOT IN ('withdrawn','applied')"]
    params = [ctx.store_id,code]
    if begin:
        clauses.append('(ends IS NULL OR ends>=?)')
        params.append(begin)
    if end:
        clauses.append('starts<=?')
        params.append(end)
    if except_key:
        clauses.append('id<>?')
        params.append(except_key)
    return ctx.rows('SELECT * FROM mall.counter_right WHERE '+' AND '.join(clauses)+
                    ' ORDER BY starts,id',params)


def space_time(items, first, last, total):
    changes = defaultdict(Counter)
    names = {}
    changes[first]
    for line in items:
        key = line['id']
        starts = max(line['starts'],first)
        ends = min(line['ends'] or last,last)
        names[key] = line['trade_name']
        changes[starts][key] += line['space']
        if ends<last:
            following = (period.date_of(ends)+period.DAY).isoformat()
            changes[following][key] -= line['space']
    dates = sorted(changes)
    occupants = Counter()
    periods = []
    for index,current_day in enumerate(dates):
        occupants.update(changes[current_day])
        next_day = dates[index+1] if index+1<len(dates) else None
        through = (period.date_of(next_day)-period.DAY).isoformat() if next_day else last
        floor_area = sum(occupants.values())
        days = (period.date_of(through)-period.date_of(current_day)).days+1
        periods.append({
            'from':current_day,'to':through,'days':days,'assigned':floor_area,'free':total-floor_area,
            'leased_area_days':floor_area*days,'waiting_area_days':(total-floor_area)*days,
            'tenants':[{'id':k,'title':names[k],'area':area} for k,area in occupants.items() if area]
        })
    return periods


def calendar(ctx, code, first, last, except_key=None):
    floor = unit(ctx,code)
    records = occupancy(ctx,code,first,last,except_key)
    segments = space_time(records,first,last,floor['area'])
    leased = sum(r['leased_area_days'] for r in segments)
    available = sum(r['waiting_area_days'] for r in segments)
    minimum = min(r['free'] for r in segments)
    return {
        'unit':floor,'first':first,'last':last,'leases':records,'segments':segments,
        'leased_area_days':leased,'free_area_days':available,
        'occupied_bp':period.percentages(leased,leased+available),'available':minimum
    }


@get('/mall/units')
def units(ctx):
    day = ctx.data.get('date') or ctx.today
    query = '''SELECT u.* FROM mall.mall_unit u WHERE store_id=? AND start_date<=?
               AND (end_date IS NULL OR end_date>=?)'''
    args = [ctx.store_id,day,day]
    for column in ('floor','zone','kind','line_leader'):
        if ctx.data.get(column):
            query += ' AND '+column+'=?'
            args.append(ctx.data[column])
    records = ctx.rows(query+' ORDER BY floor,zone,code',args)
    indexed = defaultdict(list)
    for lease in ctx.rows(
        'SELECT * FROM mall.counter_right WHERE store_id=? AND starts<=? ORDER BY starts,id',
        (ctx.store_id,day)):
        if valid(lease,day):
            indexed[lease['unit']].append(lease)
    floors = defaultdict(Counter)
    all_units = Counter()
    output = []
    for space in records:
        occupants = indexed[space['code']]
        used = sum(line['space'] for line in occupants)
        spare = space['area']-used
        status = 'vacant' if not used else 'shared' if spare>0 else 'full'
        tenants = [row['trade_name'] for row in occupants]
        card = {
            **space,'facilities':json.loads(space['facilities'] or '[]'),
            'leases':occupants,'occupied':used,'available':spare,'state':status,'brands':tenants,
            'utilization_bp':period.percentages(used,space['area'])
        }
        if ctx.data.get('state') and status!=ctx.data['state']:
            continue
        if ctx.data.get('q') and ctx.data['q'] not in '|'.join(
                [space['code'],space['zone'],space['name'],*tenants]):
            continue
        for accumulator in (all_units,floors[space['floor']]):
            accumulator.update(
                units=1,total_area=space['area'],assigned=used,available=spare,
                counters=len(occupants),empty=int(not occupants))
        output.append(card)
    result = []
    for number,capacity in sorted(floors.items()):
        rating = period.percentages(capacity['assigned'],capacity['total_area'])
        result.append({'floor':number,**capacity,'utilization_bp':rating})
    return {'date':day,'store_id':ctx.store_id,'rows':output,'floors':result,'totals':dict(all_units)}


@get('/mall/units/<code>')
def show(ctx, code):
    interval = period.selection(ctx,days=90)
    return calendar(ctx,code,*interval.values)


@post('/mall/units')
def add_space(ctx):
    code,name,level,zone,size = ctx.fields('code','name','floor','zone','area')
    ctx.db.execute(
        '''INSERT INTO mall.mall_unit(store_id,code,floor,zone,name,kind,area,frontage,location,
           line_leader,start_date,end_date,facilities) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)''',
        (ctx.store_id,code,level,zone,name,ctx.data.get('kind','shop'),int(size),ctx.data.get('frontage'),
         ctx.data.get('location'),ctx.data.get('line_leader'),ctx.data.get('start_date',ctx.today),
         ctx.data.get('end_date'),encode(ctx.data.get('facilities') or [])))
    office.log(ctx,'unit',code,'register','新增租区 '+name,body={'area':size})
    return unit(ctx,code)


@get('/mall/vacancies')
def offers(ctx):
    first = ctx.data.get('from',ctx.today)
    last = ctx.data.get('to') or (period.date_of(first)+period.DAY*29).isoformat()
    minimum = int(ctx.data.get('area') or 1)
    needs = set((ctx.data.get('facilities') or '').split(','))-{''}
    spaces = ctx.rows(
        '''SELECT * FROM mall.mall_unit WHERE store_id=? AND area>=?
           AND start_date<=? AND (end_date IS NULL OR end_date>=?)''',
        (ctx.store_id,minimum,first,last))
    matches = []
    for space in spaces:
        if ctx.data.get('kind') and space['kind']!=ctx.data['kind']:
            continue
        if needs-set(json.loads(space['facilities'] or '[]')):
            continue
        coverage = calendar(ctx,space['code'],first,last)
        if coverage['available']<minimum:
            continue
        matches.append({
            **coverage['unit'],'available':coverage['available'],'excess':coverage['available']-minimum,
            'occupied_bp':coverage['occupied_bp'],'neighbours':len(coverage['leases'])
        })
    return {'from':first,'to':last,'area':minimum,'offers':sorted(matches,key=lambda p:p['excess'])}


@get('/mall/leases')
def register(ctx):
    sql = '''SELECT l.*,u.floor,u.zone,u.line_leader,t.name AS enterprise FROM mall.counter_right l
             JOIN mall.mall_unit u ON l.store_id=u.store_id AND l.unit=u.code
             JOIN mall.tenant t ON l.tenant=t.id WHERE l.store_id=?'''
    args = [ctx.store_id]
    for column in ('unit','tenant','status','external_code','trade_name'):
        if ctx.data.get(column):
            sql += ' AND l.'+column+'=?'
            args.append(ctx.data[column])
    for column in ('floor','zone','line_leader'):
        if ctx.data.get(column):
            sql += ' AND u.'+column+'=?'
            args.append(ctx.data[column])
    if ctx.data.get('date'):
        sql += ' AND l.starts<=? AND (l.ends IS NULL OR l.ends>=?)'
        args += [ctx.data['date']]*2
    return ctx.page(sql,args,order='u.floor,u.zone,l.unit,l.starts')


@get('/mall/leases/<key>')
def contract(ctx, key):
    result = current(ctx,key)
    result['contracts'] = ctx.rows(
        '''SELECT id,revision,reference,starts,ends,plan,status,approved,signed
           FROM mall.mall_contract WHERE lease=? ORDER BY revision DESC''',(key,))
    result['assignments'] = ctx.rows(
        'SELECT * FROM mall.counter_use WHERE lease=? ORDER BY priority DESC,effective',(key,))
    result['handover'] = ctx.rows(
        'SELECT * FROM mall.mall_handback WHERE lease=? ORDER BY effective DESC,id',(key,))
    return result


def agreement_space(ctx, lease):
    last = lease['ends']
    start = lease['starts']
    space = unit(ctx,lease['unit'])
    if start<space['start_date'] or space['end_date'] and (not last or last>space['end_date']):
        raise BusinessError('铺位在租期内没有全程开放')
    appointments = occupancy(ctx,space['code'],start,last,lease['id'])
    if not last:
        last = max([start,*(r['starts'] for r in appointments)])
    schedule = space_time(appointments,start,last,space['area'])
    shortages = [r['from'] for r in schedule if r['free']<lease['space']]
    if shortages:
        raise BusinessError('自 '+shortages[0]+' 起可租面积不足')


@post('/mall/leases')
def apply(ctx):
    location,company,first = ctx.fields('unit','tenant','starts')
    registered = unit(ctx,location)
    partner = office.tenant(ctx,company)
    title = ctx.data.get('trade_name') or partner['alias'] or partner['name']
    key = ctx.serial('MLO')
    last = ctx.data.get('ends')
    if last and first>last:
        raise BusinessError('营业开始日应在结束日之前')
    amount = int(ctx.data.get('space') or registered['area'])
    ctx.db.execute(
        """INSERT INTO mall.counter_right(id,store_id,unit,tenant,trade_name,external_code,
           starts,ends,space,status,memo,handler,modified) VALUES(?,?,?,?,?,?,?,?,?,'applied',?,?,?)""",
        (key,ctx.store_id,location,company,title,ctx.data.get('external_code',location),first,last,
         amount,ctx.data.get('memo'),office.clerk(ctx),ctx.now))
    office.log(ctx,'right',key,'apply','申报铺位 '+location,lease=key,tenant=company,
               body={'from':first,'to':last,'space':amount})
    return contract(ctx,key)


@post('/mall/leases/<key>/review')
def review(ctx, key):
    action, = ctx.fields('action')
    lease = current(ctx,key)
    if lease['status'] not in ('applied','reserved'):
        raise BusinessError('只处理尚未开业的铺位申请')
    if action=='reserve':
        agreement_space(ctx,lease)
        state = 'reserved'
    elif action=='withdraw':
        state = 'withdrawn'
    else:
        raise BusinessError('请选择预留或撤回')
    ctx.db.execute(
        'UPDATE mall.counter_right SET status=?,countersign=?,modified=? WHERE id=?',
        (state,office.clerk(ctx),ctx.now,key))
    office.log(ctx,'right',key,state,'招商确认 '+lease['trade_name'],lease=key,tenant=lease['tenant'])
    return contract(ctx,key)
