"""预约台账和月台资料。"""

from collections import Counter
import contextlib
from datetime import datetime, time
import json

from infrastructure.runtime import BusinessError, open_database, encode, install
from infrastructure.transport import get, post
from services.stock.layout import site_of
from services.purchasing import ordering
from services.reporting.period import date_of


LANES = (
    ('D01','北侧一号','ambient',18000,360,1080,10,1,'收货一组'),
    ('D02','北侧二号','ambient',9000,420,1080,5,0,'收货二组'),
    ('D03','侧廊','ambient',6500,540,1260,5,1,'小车班'),
    ('C01','低温一号','chilled',13000,300,1020,15,1,'冷链早班'),
    ('C02','低温二号','chilled',9000,480,1320,15,0,'冷链中班'),
    ('F01','冷冻专口','frozen',15000,360,1020,25,1,'冷冻组'),
    ('V01','蔬果卸货棚','cool',13000,240,1080,20,1,'鲜品组')
)
PHASES = {
    'pending':'待排期','booked':'待入场','waiting':'候卸','active':'卸车中',
    'verified':'验收完成','cleared':'已离场','void':'已取消','absent':'失约'
}
SCHEDULED = ('pending','booked','waiting','active')


def setup(site):
    with contextlib.closing(open_database(site.master)) as db:
        install(db,'inbound.sql')
        if not db.execute('SELECT code FROM dock_lane LIMIT 1').fetchone():
            with db:
                db.executemany(
                    """INSERT INTO dock_lane(warehouse_id,code,name,area,trailer_max,opens,closes,
                           cleanup,lift,crew,status) VALUES(?,?,?,?,?,?,?,?,?,?,'open')""",
                    [(key,*line) for key in site.depots for line in LANES])


def minute(value):
    if isinstance(value,int):
        return value
    if value=='24:00':
        return 1440
    try:
        local = time.fromisoformat(value)
    except (TypeError,ValueError) as exc:
        raise BusinessError('时刻请填小时和分钟') from exc
    return local.hour*60+local.minute


def display(n):
    if n is None:
        return None
    return '%02d:%02d'%divmod(n,60)


def operator(ctx):
    return ctx.data.get('operator','收货内勤')


def depot(ctx, key):
    return ctx.one(
        'SELECT * FROM dock_lane WHERE warehouse_id=? AND code=?',(site_of(ctx),key),missing='月台编号未登记')


@get('/inbound/lanes')
def roster(ctx):
    query = 'SELECT * FROM dock_lane WHERE warehouse_id=?'
    args = [site_of(ctx)]
    for name in ('status','area','crew'):
        if ctx.data.get(name):
            query += ' AND '+name+'=?'
            args.append(ctx.data[name])
    return ctx.rows(query+' ORDER BY area,code',args)


@post('/inbound/lanes')
def save(ctx):
    code,name,area = ctx.fields('code','name','area')
    start = minute(ctx.data.get('opens','06:00'))
    end = minute(ctx.data.get('closes','18:00'))
    if end<=start:
        raise BusinessError('月台开放时段请按日填报')
    ctx.db.execute(
        """INSERT INTO dock_lane(warehouse_id,code,name,area,trailer_max,opens,closes,cleanup,lift,crew,status)
           VALUES(?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(warehouse_id,code) DO UPDATE SET
           name=excluded.name,area=excluded.area,trailer_max=excluded.trailer_max,opens=excluded.opens,
           closes=excluded.closes,cleanup=excluded.cleanup,lift=excluded.lift,
           crew=excluded.crew,status=excluded.status""",
        (site_of(ctx),code,name,area,int(ctx.data.get('trailer_max',13000)),start,end,
         int(ctx.data.get('cleanup',10)),int(ctx.data.get('lift',0)),ctx.data.get('crew'),ctx.data.get('status','open')))
    return depot(ctx,code)


@post('/inbound/closures')
def pause(ctx):
    code,start,end,reason = ctx.fields('bay','starts','ends','reason')
    lane = depot(ctx,code)
    date = date_of(ctx.data.get('day',ctx.today)).isoformat()
    key = ctx.serial('DM')
    ctx.db.execute(
        """INSERT INTO lane_closure(id,warehouse_id,bay,day,starts,ends,reason,agent,state)
           VALUES(?,?,?,?,?,?,?,?,'active')""",
        (key,lane['warehouse_id'],code,date,minute(start),minute(end),reason,operator(ctx)))
    return ctx.one('SELECT * FROM lane_closure WHERE id=?',(key,))


@post('/inbound/closures/<ref>/cancel')
def reopen(ctx, ref):
    ctx.db.execute("UPDATE lane_closure SET state='cancelled' WHERE id=?",(ref,))
    return ctx.one('SELECT * FROM lane_closure WHERE id=?',(ref,),missing='没有这段停用记录')


def header(ctx, key, *stages):
    head = ctx.one('SELECT * FROM receiving_visit WHERE id=?',(key,),missing='未查到送货预约')
    if stages and head['stage'] not in stages:
        raise BusinessError('当前预约处于'+PHASES[head['stage']]+'，不能继续该操作',409)
    return head


def timeline(ctx, key, code, data=None, stamp=None, reason=None):
    ctx.db.execute(
        """INSERT INTO receiving_change(visit,stage,stamp,operator,reason,changes)
           VALUES(?,?,?,?,?,?)""",
        (key,code,stamp or ctx.now,operator(ctx),reason or ctx.data.get('reason'),encode(data or {})))


def annotate(row):
    row['stage_name'] = PHASES[row['stage']]
    row['from'] = display(row['earliest'])
    row['to'] = display(row['latest'])
    row['arrival'] = display(row['appointment'])
    row['finish'] = display(row['planned_end'])
    row['release'] = display(row['release_at'])
    return row


@get('/inbound/visits')
def index(ctx):
    query = """SELECT v.*,(SELECT count(*) FROM receiving_load l WHERE l.visit=v.id) AS count,
              (SELECT SUM(quantity) FROM receiving_load l WHERE l.visit=v.id) AS quantity_milli
              FROM receiving_visit v WHERE v.warehouse_id=?"""
    values = [site_of(ctx)]
    for field in ('supplier','carrier','area','bay','stage','day','plate'):
        if ctx.data.get(field):
            query += ' AND v.'+field+'=?'
            values.append(ctx.data[field])
    if ctx.data.get('purchase'):
        query += ' AND v.id IN (SELECT visit FROM receiving_load WHERE purchase=?)'
        values.append(ctx.data['purchase'])
    if ctx.data.get('q'):
        query += ' AND (v.sender LIKE ? OR v.id LIKE ? OR v.waybill LIKE ? OR v.plate LIKE ?)'
        values.extend(['%'+ctx.data['q']+'%']*4)
    return ctx.page(query,values,order='v.day DESC,v.appointment,v.earliest,v.id',convert=annotate)


def loads(ctx, key):
    return ctx.rows(
        """SELECT l.*,i.name,i.category,i.unit,i.weighted,i.sale_pack,i.shelf_days,p.cost,
               p.expected,p.qty_milli-p.received_milli AS outstanding_milli
           FROM receiving_load l JOIN item i ON l.sku=i.sku
             JOIN purchase_line p ON p.purchase_id=l.purchase AND p.position=l.position
           WHERE l.visit=? ORDER BY l.sequence""",(key,))


@get('/inbound/visits/<key>')
def detail(ctx, key):
    head = annotate(header(ctx,key))
    head['lines'] = loads(ctx,key)
    head['history'] = ctx.rows('SELECT * FROM receiving_change WHERE visit=? ORDER BY seq',(key,))
    for row in head['history']:
        row['changes'] = json.loads(row['changes'])
    head['locations'] = ctx.rows('SELECT * FROM inbound_putaway WHERE visit=? ORDER BY line,piece',(key,))
    head['charges'] = ctx.rows('SELECT * FROM dock_invoice WHERE visit=? ORDER BY created',(key,))
    head['pieces'] = sum(r['quantity'] for r in head['lines'])
    return head
def outstanding(ctx, purchase, line, excluding=None):
    booked = ctx.value(
        """SELECT SUM(l.quantity) FROM receiving_load l JOIN receiving_visit v ON v.id=l.visit
           WHERE v.stage IN ('pending','booked','waiting','active') AND l.purchase=?
             AND l.position=? AND v.id!=?""",(purchase,line['position'],excluding or ''),0)
    return line['qty_milli']-line['received_milli']-booked


@get('/inbound/purchases/<ref>')
def manifest(ctx, ref):
    record = ordering.detail(ctx,ref)
    for line in record['lines']:
        available = outstanding(ctx,ref,line)
        line['available_milli'] = available
        line['booked_milli'] = line['outstanding_milli']-available
    record['visits'] = ctx.rows(
        """SELECT DISTINCT v.id,v.day,v.carrier,v.plate,v.stage,v.appointment,v.bay FROM receiving_visit v
           JOIN receiving_load l ON v.id=l.visit WHERE l.purchase=? ORDER BY v.day,v.appointment""",(ref,))
    return record


def collect(ctx, purchase, selection, excluding=None):
    book = ordering.detail(ctx,purchase)
    if book['status'] not in ('ordered','partial'):
        raise BusinessError('请选择尚待签收的采购单')
    if not selection:
        selection = []
        for line in book['lines']:
            enough = outstanding(ctx,purchase,line,excluding)
            if enough>0:
                selection.append({'position':line['position'],'sku':line['sku'],'qty_milli':enough})
    if not selection:
        raise BusinessError('本单已全部约车')
    entries = []
    for line in selection:
        item = ordering.line_for(book['lines'],line['sku'],line.get('position'))
        requested = int(line['qty_milli'])
        if not 0<requested<=outstanding(ctx,purchase,item,excluding):
            raise BusinessError(item['name']+' 预约数量超过待发量')
        entries.append({
            'purchase':purchase,'position':item['position'],'sku':item['sku'],'quantity':requested,
            'batch':line.get('batch'),'manufactured':line.get('made'),'expiry':line.get('expires'),
            'inspection':int(line.get('inspection',0)),'grade':line.get('grade','A')
        })
    return book,entries


def load_rows(ctx):
    orders = ctx.data.get('purchases')
    if not orders:
        purchase, = ctx.fields('purchase')
        orders = [{'id':purchase,'lines':ctx.data.get('lines')}]
    batches = []
    first = None
    for source in orders:
        request = {'id':source} if isinstance(source,str) else source
        head,lines = collect(ctx,request['id'],request.get('lines'))
        if not first:
            first = head
        if head['warehouse_id']!=first['warehouse_id']:
            raise BusinessError('一次预约只能指定一个卸货地')
        batches.extend(lines)
    return first,batches


def set_load(ctx, key, rows):
    ctx.db.executemany(
        """INSERT INTO receiving_load(visit,sequence,purchase,position,sku,quantity,batch,
              manufactured,expiry,inspection,grade)
           VALUES(:visit,:seq,:purchase,:position,:sku,:quantity,:batch,
                  :manufactured,:expiry,:inspection,:grade)""",
        ({'visit':key,'seq':index,**row} for index,row in enumerate(rows,1)))


def appointment(data, defaults):
    start = minute(data.get('earliest',defaults.get('earliest',480)))
    latest = minute(data.get('latest',defaults.get('latest',1020)))
    if latest<start:
        raise BusinessError('最晚可到场时间应在最早到场时间之后')
    return {
        'day':date_of(data.get('day') or defaults['day']).isoformat(),
        'area':data.get('area',defaults['area']),'earliest':start,'latest':latest,
        'carrier':data.get('carrier',defaults.get('carrier','供方自送')),
        'trailer':int(data.get('trailer',defaults.get('trailer',6500))),
        'plate':data.get('plate',defaults.get('plate')),'driver':data.get('driver',defaults.get('driver')),
        'duration':int(data.get('duration',defaults.get('duration',30))),
        'lift':int(data.get('lift',defaults.get('lift',0))),
        'urgency':int(data.get('urgency',defaults.get('urgency',1))),
        'waybill':data.get('waybill',defaults.get('waybill')),'notes':data.get('notes',defaults.get('notes'))
    }


@post('/inbound/visits')
def create(ctx):
    first,batches = load_rows(ctx)
    depot_id = first['warehouse_id']
    area = ctx.value(
        """SELECT b.temperature FROM wh.bay b JOIN wh.balance l
           ON b.warehouse_id=l.warehouse_id AND b.code=l.bin WHERE l.warehouse_id=? AND l.sku=?""",
        (depot_id,batches[0]['sku']),'ambient')
    key = ctx.serial('DV')
    data = appointment(ctx.data,{'day':first['expected'] or ctx.today,'area':area})
    data.update(
        id=key,warehouse_id=depot_id,supplier=first['supplier_id'],sender=first['supplier_name'],
        stage='pending',agent=operator(ctx),created=ctx.now,modified=ctx.now
    )
    query = 'INSERT INTO receiving_visit('+','.join(data)+') VALUES ('+','.join(':'+k for k in data)+')'
    ctx.db.execute(query,data)
    set_load(ctx,key,batches)
    timeline(ctx,key,'pending',{'orders':sorted(set(r['purchase'] for r in batches))})
    return detail(ctx,key)


@post('/inbound/visits/<key>/reschedule')
def change(ctx, key):
    record = header(ctx,key,'pending','booked','absent')
    data = appointment(ctx.data,record)
    data.update(stage='pending',modified=ctx.now,appointment=None,release_at=None,planned_end=None,bay=None,booked=0)
    sets = ','.join(col+'=:'+col for col in data)
    ctx.db.execute('UPDATE receiving_visit SET '+sets+' WHERE id=:id',{**data,'id':key})
    timeline(ctx,key,'rescheduled',{'from':record['day'],'to':data['day']})
    return detail(ctx,key)


@post('/inbound/visits/<key>/cancel')
def cancel(ctx, key):
    reason, = ctx.fields('reason')
    header(ctx,key,'pending','booked','waiting')
    ctx.db.execute("UPDATE receiving_visit SET stage='void',modified=? WHERE id=?",(ctx.now,key))
    ctx.db.execute("UPDATE inbound_putaway SET status='void' WHERE visit=? AND status='held'",(key,))
    timeline(ctx,key,'void',reason=reason)
    return detail(ctx,key)


@post('/inbound/visits/<key>/absent')
def absent(ctx, key):
    header(ctx,key,'booked')
    ctx.db.execute("UPDATE receiving_visit SET stage='absent',modified=? WHERE id=?",(ctx.now,key))
    timeline(ctx,key,'absent',reason=ctx.data.get('reason') or '预约失约')
    return detail(ctx,key)
