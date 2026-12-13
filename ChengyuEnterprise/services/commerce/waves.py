"""库区作业卡。移交单按周转箱复核，前场只接收核对后的分货单。"""

from collections import Counter, defaultdict
from datetime import datetime
import json

from infrastructure.runtime import encode, BusinessError
from infrastructure.transport import get,post
from services.commerce import gateway, postings, pickplan
from services.stock import layout


def staff(ctx):
    return ctx.data.get('operator') or '电商拣货组'


def require(ctx,key,*accepted):
    wave=ctx.one('SELECT * FROM wv_batch WHERE id=?',(key,),missing='找不到此波次')
    if accepted and wave['state'] not in accepted:
        raise BusinessError('波次当前状态无法执行此操作',409)
    return wave


def record(ctx,key,action,reference=None,qty=0,details=None):
    ctx.db.execute(
        '''INSERT INTO wv_log(wave,action,source,device,operation,operator,object,
           quantity,details,created) VALUES(?,?,?,?,?,?,?,?,?,?)''',
        (key,action,ctx.data.get('source','office'),ctx.data.get('device'),
         ctx.data.get('operation'),staff(ctx),reference,qty,encode(details or {}),ctx.now))
    ctx.db.execute('UPDATE wv_batch SET revision=revision+1 WHERE id=?',(key,))


def ticket(ctx,key,ref):
    return ctx.one('SELECT * FROM wv_order WHERE wave=? AND order_id=?',(key,ref),
                   missing='本波次没有该订单')


def assignments(ctx,key,order_id=None,section=None,open_only=False):
    target="""SELECT p.*,i.name,i.unit,i.weighted,i.barcode,o.lane,o.state AS handover,
              p.quantity-p.picked AS pending,p.picked-p.sorted AS to_sort
              FROM wv_pick p JOIN item i ON p.sku=i.sku JOIN wv_order o
                ON p.wave=o.wave AND p.order_id=o.order_id WHERE p.wave=?"""
    args=[key]
    if order_id:
        target+=' AND p.order_id=?'
        args.append(order_id)
    if section:
        target+=' AND p.section=?'
        args.append(section)
    if open_only:
        target+=" AND p.quantity>p.picked AND o.state NOT IN ('sent','dropped')"
    return ctx.rows(target+' ORDER BY p.route,p.sku,p.batch,p.order_id,p.position',args)


def summary(lines):
    counts=Counter()
    slots=set()
    active=set()
    for row in lines:
        if row['handover']=='dropped':
            continue
        active.add(row['order_id'])
        slots.add(row['bin'])
        counts.update({
            'units':row['quantity'],'grams':row['mass'],'lines':1,
            'picked':row['picked'],'sorted':row['sorted'],
            'remaining':row['pending'],'to_sort':row['to_sort']
        })
    return {
        'bins':len(slots),'orders':len(active),'grams':counts['grams'],'lines':counts['lines'],
        'units':counts['units'],'picked':counts['picked'],'sorted':counts['sorted'],
        'remaining':counts['remaining'],'to_sort':counts['to_sort'],
        'progress':100*counts['sorted']//counts['units'] if counts['units'] else 0
    }


def schedule(ctx,key,docs):
    rows=[]
    for idx,doc in enumerate(docs,1):
        slot=doc.get('slot') or {}
        rows.append((key,doc['id'],idx,doc['delivery'],doc.get('address'),doc['recipient'],
                     doc.get('point'),idx,doc['weight_grams'],slot.get('starts'),slot.get('ends'),
                     'open','%s%02d'%('A' if doc['delivery']=='pickup' else 'B',idx)))
    ctx.db.executemany(
        '''INSERT INTO wv_order(wave,order_id,position,delivery,address,recipient,point,priority,
           gross_grams,starts,ends,state,lane) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)''',rows)


def create_picks(ctx,key,sequence):
    rows=[]
    for line in sequence:
        row={**line,'id':ctx.serial('PK'),'wave':key,'updated':ctx.now}
        rows.append(row)
    ctx.db.executemany(
        '''INSERT INTO wv_pick(id,wave,order_id,position,storage,section,bin,route,sku,batch,
           expires,lot,quantity,mass,memo,updated) VALUES(:id,:wave,:order_id,:position,:storage,
           :section,:bin,:route,:sku,:batch,:expires,:lot,:quantity,:mass,:memo,:updated)''',rows)
    areas=sorted(set(r['section'] for r in rows))
    ctx.db.executemany(
        '''INSERT INTO wv_task(wave,section,route_no,changed,status) VALUES(?,?,?,?,'new')''',
        [(key,name,n,ctx.now) for n,name in enumerate(areas,1)])


@post('/picking/waves')
def create(ctx):
    plan=pickplan.PickPlan(ctx)
    allocation=plan.compute()
    if allocation['pending']:
        names='、'.join(dict.fromkeys(r['name'] for r in allocation['missing']))
        raise BusinessError('请先补足符合配送日期的货品 '+names)
    ref=ctx.serial('WV')
    delivery={doc['delivery'] for doc in plan.shipments}
    purpose=next(iter(delivery)) if len(delivery)==1 else 'mixed'
    ctx.db.execute(
        """INSERT INTO wv_batch(id,store_id,warehouse_id,owner,label,destination,due,mode,state,
           created_at,note,capacity,keep_days,journey) VALUES(?,?,?,?,?,?,?,?,'planned',?,?,?,?,?)""",
        (ref,ctx.store_id,plan.wh,staff(ctx),ctx.data.get('label') or ctx.today+' 电商备货',
         purpose,ctx.data.get('due'),plan.route,ctx.now,ctx.data.get('note'),
         int(ctx.data.get('tote_grams',18000)),plan.days,plan.travel))
    schedule(ctx,ref,plan.shipments)
    create_picks(ctx,ref,plan.pick)
    record(ctx,ref,'create',qty=len(plan.shipments),details=allocation['sections'])
    return detail(ctx,ref)


@get('/picking/waves')
def index(ctx):
    sql="""SELECT w.*,(SELECT COUNT(*) FROM wv_order o WHERE w.id=o.wave AND state!='dropped') orders,
             (SELECT SUM(p.quantity-p.picked) FROM wv_pick p WHERE p.wave=w.id) pending
             FROM wv_batch w WHERE w.warehouse_id=?"""
    args=[layout.site_of(ctx)]
    for k in ('state','owner','destination','store_id'):
        if ctx.data.get(k):
            sql+=' AND w.'+k+'=?'
            args.append(ctx.data[k])
    if ctx.data.get('q'):
        sql+=' AND (w.id LIKE ? OR w.label LIKE ?)'
        args+=['%'+ctx.data['q']+'%']*2
    return ctx.page(sql,args,order='w.created_at DESC,w.id DESC')


@get('/picking/waves/<key>')
def detail(ctx,key):
    doc=require(ctx,key)
    doc['orders']=ctx.rows('SELECT * FROM wv_order WHERE wave=? ORDER BY position',(key,))
    doc['lines']=assignments(ctx,key)
    doc['summary']=summary(doc['lines'])
    doc['totes']=ctx.rows('SELECT * FROM wv_tote WHERE wave=? ORDER BY id',(key,))
    doc['tasks']=ctx.rows('SELECT * FROM wv_task WHERE wave=? ORDER BY route_no',(key,))
    doc['shortages']=ctx.rows('SELECT * FROM wv_short WHERE wave=? ORDER BY filed',(key,))
    for task in doc['tasks']:
        task['summary']=summary([p for p in doc['lines'] if p['section']==task['section']])
    return doc


@get('/picking/waves/<key>/history')
def history(ctx,key):
    sql='SELECT * FROM wv_log WHERE wave=?'
    args=[key]
    for field in ('action','operator','device','object'):
        if ctx.data.get(field):
            sql+=' AND '+field+'=?'
            args.append(ctx.data[field])
    return ctx.page(sql,args,order='seq',convert=lambda x:{**x,'details':json.loads(x['details'])})


@post('/picking/waves/<key>/release')
def release(ctx,key):
    require(ctx,key,'planned')
    for order in ctx.rows('SELECT * FROM wv_order WHERE wave=? ORDER BY position',(key,)):
        if order['state']=='dropped':
            continue
        remote=postings.local(ctx,order['order_id'])
        if remote['stage']!='paid':
            raise BusinessError('请先剔除已变更的订单 '+remote['id'])
    ctx.db.execute("UPDATE wv_batch SET state='released',released_at=? WHERE id=?",(ctx.now,key))
    ctx.db.execute("UPDATE wv_task SET status='ready',changed=? WHERE wave=?",(ctx.now,key))
    record(ctx,key,'release')
    return detail(ctx,key)


@post('/picking/waves/<key>/drop')
def drop(ctx,key):
    require(ctx,key,'planned','released','active')
    ref,reason=ctx.fields('order_id','reason')
    row=ticket(ctx,key,ref)
    if row['state'] not in ('open','checking'):
        raise BusinessError('复核完成后请由交接岗处理')
    if ctx.value('SELECT sum(sorted) FROM wv_pick WHERE wave=? AND order_id=?',(key,ref)):
        raise BusinessError('请先将箱内商品退回分货台')
    ctx.db.execute("UPDATE wv_order SET state='dropped',remarks=? WHERE wave=? AND order_id=?",(reason,key,ref))
    ctx.db.execute("UPDATE wv_short SET state='closed',resolved=? WHERE wave=? AND order_id=? AND state='open'",
                   (ctx.now,key,ref))
    record(ctx,key,'drop',ref,details={'reason':reason})
    return detail(ctx,key)


@post('/picking/waves/<key>/cancel')
def cancel(ctx,key):
    require(ctx,key,'planned','released','active')
    reason,=ctx.fields('reason')
    sent=ctx.value("SELECT COUNT(*) FROM wv_order WHERE wave=? AND state='sent'",(key,))
    if sent:
        raise BusinessError('已交接部分订单，请退回剩余订单后结批')
    ctx.db.execute("UPDATE wv_order SET state='dropped' WHERE wave=?",(key,))
    ctx.db.execute("UPDATE wv_task SET status='cancelled',changed=? WHERE wave=?",(ctx.now,key))
    ctx.db.execute("UPDATE wv_batch SET state='cancelled',closed_by=?,finished_at=? WHERE id=?",
                   (staff(ctx),ctx.now,key))
    record(ctx,key,'cancel',details={'reason':reason})
    return detail(ctx,key)
