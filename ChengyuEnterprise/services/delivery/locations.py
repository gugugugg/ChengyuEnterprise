"""服务站、配送片区与站内用的方格坐标。"""

import contextlib
import math
from unicodedata import normalize
import json

from infrastructure.runtime import BusinessError, open_database, install, encode
from infrastructure.transport import get, post


AREA_MAP = [
    ('A','中街商圈','客运站北门',1550,750,'09:00','20:00',8,''),
    ('B','河东生活区','澜庭一期',3710,-290,'07:45','20:25',5,''),
    ('C','西园社区','林苑社区',-2450,-2150,'08:00','19:15',5,''),
    ('D','南郊新城','花园城',-630,-5430,'08:00','19:00',7,''),
    ('E','高新园区','云创园一期',4490,3670,'08:30','17:00',12,'工作日'),
    ('F','沿江公寓','滨江新居',-4790,2120,'08:30','21:00',6,''),
    ('G','西郊产业园','物流园南门',-7540,660,'10:00','16:30',15,'工作日'),
    ('H','东岭大学城','创意学院',8350,1240,'10:30','18:00',10,''),
    ('J','南站','南站候车室',1830,-8110,'07:00','22:00',12,''),
    ('K','新港','海天港区',-2950,9520,'09:00','19:00',15,'预约'),
]


def distance(a,b):
    dx=a['east']-b['east']
    dy=a['north']-b['north']
    return int(math.hypot(dx,dy)*1.17+0.5)


def initialize(site):
    from services.delivery import fleet
    with contextlib.closing(open_database(site.master)) as db:
        install(db,'delivery.sql')
        with db:
            db.execute('BEGIN')
            for store in site.stores.values():
                seed_hub(db,store)
                fleet.install(db,store)


def seed_hub(db,store):
    shop=store['id']
    if db.execute('SELECT 1 FROM delivery_hub WHERE store_id=?',(shop,)).fetchone():
        return
    db.execute(
        'INSERT INTO delivery_hub VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',
        (shop,store['name']+'配送站',store['address'],0,0,'08:00','20:00',store['zone'],26,3,6,18))
    for code,name,alias,east,north,start,to,delay,rule in AREA_MAP:
        key=shop+'-'+code
        amount=distance({'east':east,'north':north},{'east':0,'north':0})
        postcode=str(store['accounting_no']+100*(ord(code)-64))
        db.execute(
            '''INSERT INTO delivery_area(id,store_id,title,point,aliases,postcode,east,north,
               hub_km,open_at,close_at,dwell,district,restricted,extra,created_at)
               VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
            (key,shop,name,alias,encode([name,alias]),postcode,east,north,amount/1000,
             start,to,delay,name,rule,int(amount>8000),'2018-06-18'))


def hub(ctx):
    return ctx.one('SELECT * FROM delivery_hub WHERE store_id=?',(ctx.store_id,),
                   missing='门店尚未开通配送')


def area(ctx,code):
    result=ctx.one('SELECT * FROM delivery_area WHERE id=?',(code,),missing='配送片区不存在')
    result['aliases']=json.loads(result['aliases'])
    return result


def candidates(ctx):
    for row in ctx.rows(
        'SELECT * FROM delivery_area WHERE store_id=? AND enabled=1 ORDER BY id',(ctx.store_id,)):
        row['aliases']=json.loads(row['aliases'])
        yield row


def clean(value):
    return ''.join(normalize('NFKC',value or '').casefold().split())


def nearest(ctx,point):
    rows=list(candidates(ctx))
    return min(rows,key=lambda row:distance(point,row),default=None)


def find(ctx,form):
    if form.get('area'):
        return area(ctx,form['area'])
    if form.get('location_code'):
        return area(ctx,form['location_code'])
    if 'east' in form and 'north' in form:
        return nearest(ctx,form)
    addr=clean(form.get('address'))
    locality=clean(form.get('district'))
    by_street=None
    for row in candidates(ctx):
        if form.get('postcode') and row['postcode']==form['postcode']:
            return row
        if locality and clean(row['district'])==locality:
            return row
        if not addr:
            continue
        words=[row['title'],row['point'],*row['aliases']]
        if any(clean(item) in addr for item in words if item):
            by_street=row
    return by_street


def appointment(ctx,form):
    center=hub(ctx)
    selected=find(ctx,form)
    if selected:
        east=selected['east']
        north=selected['north']
        opens=selected['open_at']
        shuts=selected['close_at']
        dwell=selected['dwell']
        name=selected['title']
        code=selected['id']
        remote=bool(selected['extra'])
    else:
        east=north=0
        opens=center['dispatch_time']
        shuts=center['cut_time']
        dwell=center['stop_minutes']
        name='营业台代约'
        code=None
        remote=False
    slot=form.get('slot') or {}
    return {
        'area':code,'name':name,'east':int(form.get('east',east)),
        'north':int(form.get('north',north)),'opens':slot.get('starts') or form.get('opens') or opens,
        'shuts':slot.get('ends') or form.get('shuts') or shuts,
        'service_minutes':int(form.get('service_minutes') or dwell),
        'remote':remote,'promised':slot.get('day') or form.get('promised') or ctx.today,
        'zone':center['timezone']
    }


@get('/delivery/hub')
def info(ctx):
    row=hub(ctx)
    row['areas']=len(list(candidates(ctx)))
    row['ready']=ctx.value(
        "SELECT count(*) FROM delivery_note WHERE origin=? AND status='ready'",(ctx.store_id,))
    return row


@post('/delivery/hub')
def revise(ctx):
    current=hub(ctx)
    data={key:ctx.data.get(key,current[key]) for key in current}
    ctx.db.execute(
        '''UPDATE delivery_hub SET title=:title,address=:address,east=:east,north=:north,
           dispatch_time=:dispatch_time,cut_time=:cut_time,mean_kph=:mean_kph,
           min_minutes=:min_minutes,stop_minutes=:stop_minutes,radius_km=:radius_km
           WHERE store_id=:store_id''',data)
    return info(ctx)


@get('/delivery/areas')
def territories(ctx):
    sql='SELECT * FROM delivery_area WHERE store_id=?'
    args=[ctx.store_id]
    q=ctx.data.get('q')
    if q:
        sql+=' AND (title LIKE ? OR aliases LIKE ? OR postcode LIKE ?)'
        args.extend(['%'+q+'%']*3)
    def converted(row):
        row['aliases']=json.loads(row['aliases'])
        return row
    return ctx.page(sql,args,order='enabled DESC,title',convert=converted)


@post('/delivery/areas')
def record(ctx):
    title,east,north=ctx.fields('title','east','north')
    link=ctx.data.get('id') or ctx.serial('Z')
    head=hub(ctx)
    km=distance(head,{'east':int(east),'north':int(north)})/1000
    ctx.db.execute(
        '''INSERT OR REPLACE INTO delivery_area(id,store_id,title,point,aliases,postcode,
           east,north,hub_km,open_at,close_at,dwell,district,restricted,extra,enabled,created_at)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
        (link,ctx.store_id,title,ctx.data.get('point',title),encode(ctx.data.get('aliases',[])),
         ctx.data.get('postcode'),int(east),int(north),km,ctx.data.get('open_at','08:00'),
         ctx.data.get('close_at','19:00'),int(ctx.data.get('dwell',7)),ctx.data.get('district',title),
         ctx.data.get('restricted'),int(ctx.data.get('extra',km>8)),int(ctx.data.get('enabled',True)),ctx.now))
    return area(ctx,link)


@post('/delivery/locate')
def locate(ctx):
    district=appointment(ctx,ctx.data)
    center=hub(ctx)
    meters=distance(center,district)
    district.update(meters=meters,local=meters<=center['radius_km']*1000,matched=bool(district['area']))
    return district
