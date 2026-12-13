"""自提站与分温格口。格口编号按现场铭牌，站点与门店组合使用。"""

from collections import defaultdict
from contextlib import closing
from infrastructure.runtime import BusinessError, open_database
from infrastructure.transport import get, post


AREAS={
    'N':'常温','C':'冷藏','F':'冷冻','G':'易碎'
}
STANDARD=(
    ('N',18,12000),('N',6,30000),('C',12,10000),('F',4,12000),('G',4,8000)
)


def initialise(site):
    with closing(open_database(site.master)) as db:
        with db:
            db.execute('BEGIN')
            for store in site.stores.values():
                shop=store['id']
                code=shop+'-D1'
                if db.execute('SELECT 1 FROM pickup_station WHERE id=?',(code,)).fetchone():
                    continue
                db.execute(
                    """INSERT INTO pickup_station(id,store_id,name,location,open_time,close_time,
                       cooling,status,owner,updated) VALUES(?,?,?,?,?,?,1,'open',?,?)""",
                    (code,shop,'一楼服务台','正门右侧','08:00','22:30','值班柜员',site.clock.iso()))
                for zone,count,grams in STANDARD:
                    provision(db,shop,code,zone,count,grams)


def provision(db,shop,station,storage,count,capacity):
    current=db.execute('SELECT COUNT(*) FROM pickup_cell WHERE station=? AND storage=?',
                       (station,storage)).fetchone()[0]
    rows=[]
    for n in range(current,current+count):
        label='%s%02d'%(storage,n+1)
        place='%s 第%d组 %d层'%(AREAS[storage],1+n//6,1+n%6)
        rows.append((station,label,shop,storage,capacity,place))
    db.executemany(
        """INSERT INTO pickup_cell(station,code,store_id,storage,capacity,location,status)
           VALUES(?,?,?,?,?,?,'vacant')""",rows)


def station(ctx,key):
    return ctx.one('SELECT * FROM pickup_station WHERE id=?',(key,),missing='自提站尚未启用')


def cell(ctx,key,code):
    return ctx.one('SELECT * FROM pickup_cell WHERE station=? AND code=?',(key,code),
                   missing='请核对格口编号')


def actor(ctx):
    return ctx.data.get('operator') or '自提柜员'


def occupancy(ctx,key):
    rows=ctx.rows(
        """SELECT storage,COUNT(*) total,SUM(status='occupied') occupied,SUM(status='vacant') vacant,
           SUM(status='repair') repair,MAX(CASE WHEN status='vacant' THEN capacity ELSE 0 END) largest
           FROM pickup_cell WHERE station=? GROUP BY storage ORDER BY storage""",(key,))
    return [{
        **r,'area':AREAS[r['storage']],
        'load_bp':10000*r['occupied']//r['total']
    } for r in rows]


@get('/pickups/stations')
def stations(ctx):
    rows=ctx.rows('SELECT * FROM pickup_station WHERE store_id=? ORDER BY id',(ctx.store_id,))
    for row in rows:
        row['load']=occupancy(ctx,row['id'])
        row['available']=sum(i['vacant'] for i in row['load'])
        row['queue']=ctx.value(
            "SELECT COUNT(*) FROM pickup_visit WHERE station=? AND state='queued'",(row['id'],))
    return rows


@post('/pickups/stations')
def new(ctx):
    name,address=ctx.fields('name','location')
    key=ctx.data.get('id') or ctx.serial('POINT')
    ctx.db.execute(
        """INSERT INTO pickup_station(id,store_id,name,location,open_time,close_time,
           cooling,status,owner,mobile,comments,updated) VALUES(?,?,?,?,?,?,?,'open',?,?,?,?)""",
        (key,ctx.store_id,name,address,ctx.data.get('open_time','09:00'),ctx.data.get('close_time','20:00'),
         int(bool(ctx.data.get('cooling',False))),actor(ctx),ctx.data.get('mobile'),
         ctx.data.get('comments'),ctx.now))
    for group in ctx.data.get('cells',[]):
        provision(ctx.db,ctx.store_id,key,group['storage'],int(group['count']),int(group['capacity']))
    return floor(ctx,key)


@post('/pickups/stations/<key>/cells')
def add_cells(ctx,key):
    current=station(ctx,key)
    zone,quantity,capacity=ctx.fields('storage','count','capacity')
    if zone not in AREAS:
        raise BusinessError('未登记此类温层')
    if zone in ('C','F') and not current['cooling']:
        raise BusinessError('本点未配备冷藏设备')
    provision(ctx.db,current['store_id'],key,zone,int(quantity),int(capacity))
    return floor(ctx,key)


@post('/pickups/stations/<key>/status')
def change(ctx,key):
    entry=station(ctx,key)
    state,=ctx.fields('status')
    if state not in ('open','closed','collect'):
        raise BusinessError('服务状态应为正常、关闭或只取')
    ctx.db.execute(
        """UPDATE pickup_station SET status=?,open_time=?,close_time=?,comments=?,
           owner=?,updated=? WHERE id=?""",
        (state,ctx.data.get('open_time',entry['open_time']),ctx.data.get('close_time',entry['close_time']),
         ctx.data.get('comments'),actor(ctx),ctx.now,key))
    return station(ctx,key)


@post('/pickups/stations/<key>/maintain')
def service(ctx,key):
    code,action=ctx.fields('code','action')
    entry=cell(ctx,key,code)
    if entry['held_for']:
        raise BusinessError('请先移走该格口的寄存物')
    state='repair' if action=='repair' else 'vacant'
    ctx.db.execute('UPDATE pickup_cell SET status=?,note=? WHERE station=? AND code=?',
                   (state,ctx.data.get('note'),key,code))
    return cell(ctx,key,code)


@get('/pickups/stations/<key>')
def floor(ctx,key):
    info=station(ctx,key)
    sql="""SELECT c.*,j.order_id,j.customer,j.due,j.expiry,j.on_hold,p.box,p.grams FROM pickup_cell c
           LEFT JOIN pickup_job j ON c.held_for=j.id
           LEFT JOIN pickup_piece p ON p.job=j.id AND p.code=c.code AND p.station=c.station
           WHERE c.station=?"""
    args=[key]
    for column in ('storage','status'):
        if ctx.data.get(column):
            sql+=' AND c.'+column+'=?'
            args.append(ctx.data[column])
    info['cells']=ctx.rows(sql+' ORDER BY c.storage,c.code',args)
    info['load']=occupancy(ctx,key)
    return info


def fit(ctx,point,boxes,preferences=None):
    if point['status']!='open':
        raise BusinessError('该点暂停寄存')
    slots=ctx.rows(
        """SELECT * FROM pickup_cell WHERE station=? AND status='vacant'
           ORDER BY capacity,code""",(point['id'],))
    assigned=[]
    left=[]
    requested=preferences or {}
    for box in sorted(boxes,key=lambda r:r['grams'],reverse=True):
        choice=requested.get(box['box'])
        for index,cell in enumerate(slots):
            if choice and cell['code']!=choice:
                continue
            if cell['storage']!=box['storage'] or cell['capacity']<box['grams']:
                continue
            assigned.append({**box,'station':point['id'],'code':cell['code'],'location':cell['location']})
            slots.pop(index)
            break
        else:
            left.append(box)
    return {
        'station':point['id'],'name':point['name'],'matches':assigned,
        'unavailable':left,'complete':not left,'vacant':len(slots)
    }


def store(ctx,job,space):
    ctx.db.execute(
        """UPDATE pickup_cell SET status='occupied',held_for=?,last_opened=?
           WHERE station=? AND code=?""",(job,ctx.now,space['station'],space['code']))


def release(ctx,space):
    ctx.db.execute(
        """UPDATE pickup_cell SET status='vacant',held_for=NULL,last_opened=?,released=?
           WHERE station=? AND code=?""",(ctx.now,ctx.now,space['station'],space['code']))
