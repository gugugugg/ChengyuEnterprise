"""卖场平面、陈列历史与巡店台账。"""

from collections import Counter, defaultdict
from contextlib import closing
from dataclasses import dataclass
from heapq import heappop, heappush

from infrastructure.runtime import BusinessError, install, open_database
from infrastructure.transport import get, post
from services.retail import catalog
from services.reporting import period
from services.stock import book


# 每行按顾客从入口向深处走的顺序列出。横向通道穿过首组、中庭、尾组。
AISLES = (
    ('A','鲜品区',('FV','MT','FD','DF')),
    ('B','中央食品',('BK','SN','IQ','GR')),
    ('C','家庭生活',('BV','CH','HH','PC')),
    ('D','综合品',('TE','BB','PT','ST'))
)
LINKS = (
    ('IN','A1',6,1),('IN','B1',3,1),('IN','P1',1,1),
    ('P1','C1',3,0),('P1','B1',2,0),('C1','OUT',3,1),('D1','OUT',5,1),
    ('P2','A4',2,0),('P2','B4',2,0),('C4','P3',2,0),('D4','P3',2,0)
)
CORNERS = (
    ('IN','正门',0),('OUT','结账台',40),('P1','中庭档期位',52),
    ('P2','早餐推荐',32),('P3','家庭日端架',40)
)
COLD = ('DF','FD','MT')


def prepare(db, store, now, departments, articles):
    rows,assignments,links = [],[],list(LINKS)
    for ident,area,families in AISLES:
        for sequence,family in enumerate(families,1):
            code = ident+str(sequence)
            name,buyer = departments[family]
            size = 1200 if family in COLD else 1800
            layers = 3 if family in ('FV','MT','GR') else 5
            rows.append((store,code,name+'组','1F',area,name,'第%s排 %d组'%(ident,sequence),
                         size,layers,layers*32,1,buyer))
            if sequence>1:
                links.append((ident+str(sequence-1),code,4 if ident in ('B','C') else 6,0))
            if sequence!=2 and ident!='A':
                links.append((chr(ord(ident)-1)+str(sequence),code,7 if sequence==3 else 5,0))
            remaining = layers*32
            for index,item in enumerate(articles[name],1):
                facing = 4 if index<7 else 2
                if remaining<facing:
                    break
                depth = 3 if item['weighted'] else 5
                assignments.append((
                    'Z'+store+item['sku'],store,item['sku'],code,facing,depth,facing*depth,
                    index*10,int(family in COLD),'2000-01-01','开店图','商品部',now))
                remaining -= facing
    for code,name,size in CORNERS:
        rows.append((store,code,name,'1F','公共位',None,name,900,2,size,1,'楼面主管'))
    db.executemany('INSERT INTO floor_fixture VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',rows)
    db.executemany('INSERT INTO floor_link VALUES(?,?,?,?,?,1)',((store,*l) for l in links))
    db.executemany(
        """INSERT INTO floor_placement(id,store_id,sku,fixture,face,depth,units,sequence,pinned,since,
             origin,editor,created) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",assignments)


def setup(site):
    with closing(open_database(site.master)) as db:
        install(db,'merchandise.sql')
        if db.execute('SELECT 1 FROM floor_fixture LIMIT 1').fetchone():
            return
        departments = {code:(name,person) for code,name,person in db.execute(
            'SELECT code,name,buyer FROM department')}
        articles = defaultdict(list)
        for row in db.execute('SELECT sku,category,weighted FROM item WHERE active=1 ORDER BY sku'):
            articles[row['category']].append(row)
        with db:
            db.execute('BEGIN')
            for code in site.stores:
                prepare(db,code,site.clock.iso(),departments,articles)


def user(ctx):
    return ctx.data.get('operator') or '楼面主管'


def fixture(ctx, code):
    return ctx.one('SELECT * FROM floor_fixture WHERE store_id=? AND code=?',(ctx.store_id,code),
                   missing='陈列图没有这个货架')


def links(ctx):
    return ctx.rows('SELECT source,target,steps,one_way FROM floor_link WHERE store_id=? AND active=1',
                    (ctx.store_id,))


def positions(ctx, when, *, sku=None, code=None):
    query = """SELECT d.*,p.name,p.category,p.unit,p.weighted,p.barcode,p.brand,p.sale_pack
               FROM floor_placement d JOIN item p ON p.sku=d.sku
               WHERE d.store_id=? AND d.since<=? AND (d.through IS NULL OR d.through>=?)"""
    params = [ctx.store_id,when,when]
    if code:
        query += ' AND d.fixture=?'
        params.append(code)
    if sku:
        query += ' AND d.sku=?'
        params.append(sku)
    return ctx.rows(query+' ORDER BY d.fixture,d.sequence,d.sku',params)


def load(placements):
    units = occupied = 0
    products = set()
    for article in placements:
        occupied += article['face']
        units += article['units']
        products.add(article['sku'])
    return {'facing':occupied,'units':units,'variety':len(products)}


def utilization(rack, placements):
    data = load(placements)
    diff = rack['capacity']-data['facing']
    return {**rack,**data,'remaining':diff,'saturated':diff<=0,
            'used_bp':period.percentages(data['facing'],rack['capacity'])}


@get('/floor')
def floor_plan(ctx):
    when = ctx.data.get('date') or ctx.today
    fixtures = ctx.rows('SELECT * FROM floor_fixture WHERE store_id=? AND active=1 ORDER BY code',
                        (ctx.store_id,))
    assignments = positions(ctx,when)
    by_location = defaultdict(list)
    for article in assignments:
        by_location[article['fixture']].append(article)
    aisles = defaultdict(list)
    for row in fixtures:
        if ctx.data.get('floor') and row['floor']!=ctx.data['floor']:
            continue
        info = utilization(row,by_location[row['code']])
        aisles[row['area']].append(info)
    return {
        'date':when,'store_id':ctx.store_id,'aisles':dict(aisles),
        'summary':load(assignments),'paths':links(ctx)
    }


@get('/floor/fixtures/<code>')
def frontage(ctx, code):
    when = ctx.data.get('date',ctx.today)
    rack = fixture(ctx,code)
    articles = positions(ctx,when,code=code)
    for row in articles:
        row['available_milli'] = book.available(ctx,ctx.store['warehouse_id'],row['sku'])
        row['available_faces'] = row['available_milli']//(1000*row['depth'])
    return {**utilization(rack,articles),'date':when,'items':articles}


@post('/floor/fixtures')
def change(ctx):
    code, = ctx.fields('code')
    current = ctx.one('SELECT * FROM floor_fixture WHERE store_id=? AND code=?',(ctx.store_id,code))
    if not current:
        name,area,capacity = ctx.fields('name','area','capacity')
        current = dict(store_id=ctx.store_id,code=code,name=name,area=area,floor='1F',family=None,
                       location=name,width=1200,tiers=3,capacity=int(capacity),active=1,lead=user(ctx))
    for key in ('name','floor','area','family','location','lead'):
        if key in ctx.data:
            current[key] = ctx.data[key]
    for key in ('width','tiers','capacity','active'):
        if key in ctx.data:
            current[key] = int(ctx.data[key])
    ctx.db.execute(
        """INSERT OR REPLACE INTO floor_fixture(store_id,code,name,floor,area,family,location,
           width,tiers,capacity,active,lead) VALUES(:store_id,:code,:name,:floor,:area,:family,
           :location,:width,:tiers,:capacity,:active,:lead)""",current)
    return frontage(ctx,code)


@post('/floor/paths')
def update_path(ctx):
    source,target = ctx.fields('source','target')
    fixture(ctx,source)
    fixture(ctx,target)
    value = ctx.one(
        'SELECT * FROM floor_link WHERE source=? AND target=? AND store_id=?',(source,target,ctx.store_id))
    params = dict(store_id=ctx.store_id,source=source,target=target,active=1,one_way=0,steps=1)
    if value:
        params.update(value)
    for field in ('active','steps','one_way'):
        if field in ctx.data:
            params[field] = int(ctx.data[field])
    if params['steps']<=0:
        raise BusinessError('请按实际步数登记动线')
    ctx.db.execute(
        """INSERT OR REPLACE INTO floor_link(store_id,source,target,steps,one_way,active)
           VALUES(:store_id,:source,:target,:steps,:one_way,:active)""",params)
    return params


def existing(ctx, key):
    return ctx.one('SELECT * FROM floor_placement WHERE id=? AND store_id=?',(key,ctx.store_id),
                   missing='没有找到陈列明细')


def remove(ctx, key, day):
    original = existing(ctx,key)
    if original['since']>day:
        raise BusinessError('调整日早于原陈列日')
    end = (period.date_of(day)-period.DAY).isoformat()
    ctx.db.execute('UPDATE floor_placement SET through=? WHERE id=?',(end,key))
    return original


def put(ctx, sku, destination, day, form, origin, batch=None):
    rack = fixture(ctx,destination)
    if not rack['active']:
        raise BusinessError(rack['name']+' 已撤架')
    face = int(form.get('face',2))
    depth = int(form.get('depth',4))
    here = positions(ctx,day,code=destination)
    if face<=0 or depth<=0:
        raise BusinessError('请填写排面和每排进深')
    if not form.get('overflow') and load(here)['facing']+face>rack['capacity']:
        raise BusinessError(rack['name']+' 剩余排面不足')
    last = max((row['sequence'] for row in here),default=0)
    key = ctx.serial('DZ')
    ctx.db.execute(
        """INSERT INTO floor_placement VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (key,ctx.store_id,sku,destination,face,depth,face*depth,int(form.get('sequence',last+10)),
         int(form.get('pinned',False)),day,form.get('through') or None,origin,user(ctx),ctx.now,batch))
    return existing(ctx,key)


@post('/floor/placements')
def place(ctx):
    sku,code = ctx.fields('sku','fixture')
    item = catalog.lookup(ctx,sku)
    when = ctx.data.get('since') or ctx.today
    for row in positions(ctx,when,sku=item['sku'],code=code):
        remove(ctx,row['id'],when)
    return put(ctx,item['sku'],code,when,ctx.data,ctx.data.get('reason','门店上架'))


@post('/floor/placements/<key>/remove')
def take_down(ctx, key):
    when = ctx.data.get('effective') or ctx.today
    remove(ctx,key,when)
    return existing(ctx,key)


@get('/floor/find')
def locate(ctx):
    sku, = ctx.fields('sku')
    detail = catalog.lookup(ctx,sku)
    day = ctx.data.get('date') or ctx.today
    items = positions(ctx,day,sku=detail['sku'])
    for row in items:
        rack = fixture(ctx,row['fixture'])
        row.update(area=rack['area'],description=rack['name'],address=rack['location'],floor=rack['floor'])
    return {'store_id':ctx.store_id,'day':day,'product':detail,'items':items,**load(items)}


@get('/floor/history')
def history(ctx):
    sku, = ctx.fields('sku')
    return ctx.page(
        'SELECT d.* FROM floor_placement d WHERE d.sku=? AND d.store_id=?',
        (catalog.lookup(ctx,sku)['sku'],ctx.store_id),order='since DESC,created DESC')
@dataclass
class Segment:
    distance: int
    stations: tuple

    @property
    def end(self):
        return self.stations[-1]


class FloorMap:
    def __init__(self, paths):
        self.neighbors = defaultdict(dict)
        for path in paths:
            a,b = path['source'],path['target']
            self.neighbors[a][b] = path['steps']
            if not path['one_way']:
                self.neighbors[b][a] = path['steps']
        self.timetable = {}

    def around(self, source):
        if source in self.timetable:
            return self.timetable[source]
        best = {}
        queue = [(0,(source,))]
        while queue:
            length,path = heappop(queue)
            point = path[-1]
            if point in best:
                continue
            best[point] = Segment(length,path)
            for neighbor,cost in self.neighbors[point].items():
                if neighbor not in best:
                    heappush(queue,(length+cost,path+(neighbor,)))
        self.timetable[source] = best
        return best

    def nearest(self, code, choices):
        table = self.around(code)
        return min((table[dest] for dest in choices if dest in table),
                   key=lambda option:(option.distance,option.end),default=None)

    def gather(self, start, items, finish=None):
        current = start
        path = [start]
        tasks = []
        todo = dict(items)
        distance = 0
        while todo:
            choices = {code for options in todo.values() for code in options}
            leg = self.nearest(current,choices)
            if not leg:
                break
            path.extend(leg.stations[1:])
            current = leg.end
            distance += leg.distance
            targets = [tag for tag,options in todo.items() if current in options]
            tasks.append({'code':current,'pick':targets,'from_last':leg.distance,'sum':distance})
            for tag in targets:
                del todo[tag]
        arrived = None
        if finish:
            last = self.nearest(current,[finish])
            arrived = last is not None
            if last:
                path.extend(last.stations[1:])
                distance += last.distance
        return {'path':path,'steps':distance,'stops':tasks,'missing':list(todo),'arrived':arrived}


@post('/floor/walk')
def walk(ctx):
    source = ctx.data.get('start','IN')
    finish = ctx.data.get('end','OUT')
    targets = {}
    when = ctx.data.get('date') or ctx.today
    for code in ctx.data.get('fixtures',[]):
        rack = fixture(ctx,code)
        targets[code] = [code] if rack['active'] else []
    for product in ctx.data.get('articles',[]):
        sku = catalog.lookup(ctx,product)['sku']
        targets[sku] = [r['fixture'] for r in positions(ctx,when,sku=sku)]
    map_data = FloorMap(links(ctx))
    route = map_data.gather(source,targets,finish)
    for step in route['stops']:
        zone = fixture(ctx,step['code'])
        step.update(location=zone['location'],title=zone['name'])
    return {**route,'store_id':ctx.store_id,'date':when,'start':source,'end':finish}


def recorded(ctx, key):
    return ctx.one('SELECT * FROM display_check WHERE id=?',(key,),missing='未找到巡架单据')


def inspect(ctx, row, batch):
    sku = catalog.lookup(ctx,row['sku'])['sku']
    code = row['fixture']
    rack = fixture(ctx,code)
    date = row.get('at') or ctx.now
    details = positions(ctx,date[:10],code=code,sku=sku)
    expected = sum(item['units'] for item in details)
    units = int(row.get('units',0))
    gap = max(0,expected-units)
    diagnosis = '错位' if not details else '缺货' if units==0 else '补面' if gap else None
    issue = row.get('issue') or diagnosis
    tag = row.get('label')
    if tag is not None:
        price = catalog.lookup(ctx,sku)['price']
        if int(tag)!=price:
            issue = '核对价签'
    key = ctx.serial('JC')
    ctx.db.execute(
        """INSERT INTO display_check(id,store_id,fixture,recorded,sku,expected,units,gap,batch,tag,
             clerk,issue,state) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (key,ctx.store_id,code,date,sku,expected,units,gap,batch,tag,user(ctx),issue,
         'open' if issue else 'clear'))
    return {**recorded(ctx,key),'lead':rack['lead']}


@post('/floor/checks')
def scan(ctx):
    rows = ctx.data.get('items') or [ctx.data]
    batch = ctx.data.get('batch') or ctx.serial('FC')
    results = [inspect(ctx,item,batch) for item in rows]
    return {'batch':batch,'items':results,'issues':sum(1 for r in results if r['issue']),
            'gap':sum(r['gap'] for r in results)}


@get('/floor/checks')
def browse(ctx):
    sql = """SELECT c.*,i.name,i.unit FROM display_check c JOIN item i ON c.sku=i.sku
             WHERE c.store_id=?"""
    values = [ctx.store_id]
    for field in ('batch','fixture','clerk','sku','state','issue'):
        if ctx.data.get(field):
            sql += ' AND c.'+field+'=?'
            values.append(ctx.data[field])
    return ctx.page(sql,values,order='c.recorded DESC,c.rowid DESC')


@post('/floor/checks/<key>/resolve')
def confirm(ctx, key):
    action, = ctx.fields('action')
    row = recorded(ctx,key)
    if row['state']!='open':
        raise BusinessError('巡架单已签回')
    result = action
    if action=='label':
        data = catalog.lookup(ctx,row['sku'])
        ticket = ctx.serial('LB')
        ctx.db.execute('INSERT INTO labels VALUES(?,?,?,?,?,?,?, ?,NULL)',
                       (ticket,row['sku'],row['store_id'],data['name'],data['price'],data['unit'],
                        int(ctx.data.get('copies',1)),ctx.now))
        result = '换签 '+ticket
    elif action=='fill':
        result = '补货 %d'%int(ctx.data.get('units',row['gap']))
    elif action=='move':
        result = '移至 '+fixture(ctx,ctx.data.get('target'))['name']
    elif action=='accept':
        result = '主管放行'
    else:
        raise BusinessError('请选择换签、补货、移位或放行')
    ctx.db.execute(
        """UPDATE display_check SET state='done',completion=?,response=? WHERE id=?""",
        (ctx.now,' · '.join(s for s in [result,ctx.data.get('note'),user(ctx)] if s),key))
    return recorded(ctx,key)


@get('/floor/restock')
def restock(ctx):
    outstanding = ctx.rows(
        """SELECT d.* FROM display_check d JOIN
           (SELECT fixture,sku,max(recorded) AS latest FROM display_check WHERE store_id=?
              GROUP BY fixture,sku) r ON r.fixture=d.fixture AND r.sku=d.sku AND r.latest=d.recorded
           WHERE d.store_id=? AND d.gap>0 AND d.state='open' ORDER BY d.fixture,d.sku""",
        (ctx.store_id,ctx.store_id))
    warehouse = ctx.data.get('warehouse_id',ctx.store['warehouse_id'])
    demand = Counter()
    products = {}
    for check in outstanding:
        sku = check['sku']
        if sku not in products:
            data = catalog.lookup(ctx,sku)
            products[sku] = {
                'sku':sku,'name':data['name'],'pack':data['sale_pack'],'unit':data['unit'],
                'available':book.available(ctx,warehouse,sku)//1000,'destinations':[]
            }
        demand[sku] += check['gap']
        products[sku]['destinations'].append({
            'fixture':check['fixture'],'units':check['gap'],'check':check['id']
        })
    for sku,row in products.items():
        units = demand[sku]
        delivery = min(row['available'],units)
        cases,individual = divmod(delivery,row['pack'])
        row.update(units=units,delivery=delivery,cases=cases,pieces=individual,short=units-delivery)
    route = FloorMap(links(ctx)).gather(
        ctx.data.get('start','IN'),{r['id']:[r['fixture']] for r in outstanding},ctx.data.get('end'))
    return {
        'items':list(products.values()),'warehouse':warehouse,'route':route,
        'totals':{k:sum(r[k] for r in products.values()) for k in ('units','delivery','cases','short')}
    }
