"""手持机路线和分区拣货记录。弱信号区由机内登记，回到工作站再上传。"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, date
from infrastructure.runtime import BusinessError
from infrastructure.transport import get, post
from services.commerce import waves, pickplan
from services.commerce.waves import record, require, staff, assignments
from services.retail import catalog
from services.stock import book


def section(ctx,key,code):
    return ctx.one('SELECT * FROM wv_task WHERE wave=? AND section=?',(key,code),
                   missing='该区没有待拣商品')


def assignment(ctx,key,line):
    return ctx.one(
        """SELECT p.*,i.name,i.weighted,i.barcode,i.unit,o.state handover
           FROM wv_pick p JOIN item i ON p.sku=i.sku JOIN wv_order o
             ON p.order_id=o.order_id AND o.wave=p.wave
           WHERE p.wave=? AND p.id=?""",(key,line),missing='拣货行不存在')


@get('/picking/waves/<key>/walk')
def walk(ctx,key):
    wave=require(ctx,key)
    ordered=assignments(ctx,key,section=ctx.data.get('section'),open_only=True)
    stops={}
    for row in ordered:
        group=(row['bin'],row['sku'],row['batch'])
        stop=stops.setdefault(group,{
            'bin':row['bin'],'section':row['section'],'sku':row['sku'],'barcode':row['barcode'],
            'batch':row['batch'],'name':row['name'],'expires':row['expires'],'unit':row['unit'],
            'weighted':bool(row['weighted']),'qty_milli':0,'targets':[]
        })
        stop['qty_milli']+=row['pending']
        stop['targets'].append({
            'id':row['id'],'order_id':row['order_id'],'qty_milli':row['pending'],
            'lane':row['lane'],'remark':row.get('memo')
        })
    header=[wave['label'],ctx.site.depots[wave['warehouse_id']]['name']+'  '+key,
            '编号   货位    商品与批号                    应取']
    for n,stop in enumerate(stops.values(),1):
        header.append('%02d   %s   %s / %s   %g%s'%(
            n,stop['bin'],stop['name'],stop['batch'],stop['qty_milli']/1000,stop['unit']))
        header.append('     '+'  '.join(f"{t['lane']}  {t['qty_milli']/1000:g}" for t in stop['targets']))
    return {'id':key,'stops':list(stops.values()),'text':'\n'.join(header),'revision':wave['revision']}


@post('/picking/waves/<key>/assign')
def assign(ctx,key):
    require(ctx,key,'released','active')
    code,worker=ctx.fields('section','picker')
    old=section(ctx,key,code)
    if old['status']=='finished':
        raise BusinessError('该库区已交接完毕')
    ctx.db.execute(
        """UPDATE wv_task SET operator=?,badge=?,status='picking',started=COALESCE(started,?),
           changed=? WHERE wave=? AND section=?""",
        (worker,ctx.data.get('device'),ctx.now,ctx.now,key,code))
    ctx.db.execute("UPDATE wv_batch SET state='active' WHERE id=?",(key,))
    record(ctx,key,'assign',code,details={'from':old['operator'],'to':worker})
    return section(ctx,key,code)


def targets(ctx,key,row):
    if row.get('line'):
        return [assignment(ctx,key,row['line'])]
    product=catalog.lookup(ctx,row['barcode'] if 'barcode' in row else row.get('sku'))
    candidates=assignments(ctx,key,section=row.get('section'),open_only=True)
    selected=[p for p in candidates if product['sku']==p['sku']]
    for field in ('batch','bin','order_id'):
        if row.get(field):
            selected=[p for p in selected if p[field]==row[field]]
    if not selected:
        raise BusinessError(product['name']+' 无未完成任务')
    return selected


def apply(ctx,key,scan):
    candidates=targets(ctx,key,scan)
    first=candidates[0]
    if scan.get('barcode') and catalog.lookup(ctx,scan['barcode'])['sku']!=first['sku']:
        raise BusinessError('请按任务要求确认商品条码')
    take=book.quantity(first,scan.get('qty_milli',1000))
    remaining=take
    picked=[]
    for row in candidates:
        task=section(ctx,key,row['section'])
        if task['status']!='picking':
            raise BusinessError('请先在手持机领取本区任务')
        if row['handover']=='dropped':
            raise BusinessError('订单已退回组长')
        if scan.get('batch') and row['batch']!=scan['batch']:
            raise BusinessError('当前拣选批号与作业卡不同')
        n=min(row['quantity']-row['picked'],remaining)
        if n<=0:
            continue
        ctx.db.execute(
            'UPDATE wv_pick SET picked=picked+?,updated=?,owner=? WHERE id=?',
            (n,ctx.now,staff(ctx),row['id']))
        detail={'bin':row['bin'],'batch':row['batch'],'sku':row['sku'],'order_id':row['order_id']}
        record(ctx,key,'pick',row['id'],n,detail)
        picked.append({**detail,'assignment':row['id'],'qty_milli':n})
        remaining-=n
        if not remaining:
            break
    if remaining:
        raise BusinessError('拣货数量超出当前库位任务')
    return {'sku':first['sku'],'picked':picked,'qty_milli':take}


@post('/picking/waves/<key>/scan')
def scan(ctx,key):
    require(ctx,key,'active')
    return apply(ctx,key,ctx.data)


@post('/picking/waves/<key>/receive')
def transcribe(ctx,key):
    require(ctx,key,'active')
    device,rows=ctx.fields('device','records')
    taken=[]
    ignored=[]
    meta=ctx.data
    try:
        for source in rows:
            op=source['operation']
            if ctx.value("SELECT 1 FROM wv_log WHERE wave=? AND operation=? AND action='pick'",(key,op)):
                ignored.append(op)
                continue
            ctx.data={**meta,**source,'source':'pda','device':device}
            taken.append({'operation':op,**apply(ctx,key,source)})
    finally:
        ctx.data=meta
    return {'wave':key,'device':device,'applied':taken,'duplicates':ignored}


@post('/picking/waves/<key>/undo')
def undo(ctx,key):
    require(ctx,key,'active')
    ref,reason=ctx.fields('line','reason')
    item=assignment(ctx,key,ref)
    count=book.quantity(item,ctx.data.get('qty_milli',item['picked']-item['sorted']))
    if item['picked']-item['sorted']<count:
        raise BusinessError('退回拣货前请先从周转箱取出商品')
    ctx.db.execute('UPDATE wv_pick SET picked=picked-?,updated=? WHERE id=?',(count,ctx.now,ref))
    record(ctx,key,'undo',ref,-count,{'reason':reason,'bin':item['bin']})
    return assignment(ctx,key,ref)


@post('/picking/waves/<key>/finish-area')
def finish_section(ctx,key):
    require(ctx,key,'active')
    code,=ctx.fields('section')
    section(ctx,key,code)
    missing=assignments(ctx,key,section=code,open_only=True)
    if missing:
        raise BusinessError('库区还有未拣货商品 '+missing[0]['name'])
    ctx.db.execute(
        "UPDATE wv_task SET status='finished',finished=?,changed=? WHERE wave=? AND section=?",
        (ctx.now,ctx.now,key,code))
    record(ctx,key,'finish',code)
    return section(ctx,key,code)


@post('/picking/waves/<key>/short')
def short(ctx,key):
    require(ctx,key,'active')
    line,reason=ctx.fields('line','reason')
    item=assignment(ctx,key,line)
    n=item['quantity']-item['picked']
    if n<=0:
        raise BusinessError('本行商品已拣足')
    ticket=ctx.serial('SC')
    ctx.db.execute(
        """INSERT INTO wv_short(id,wave,assignment,order_id,sku,bin,state,missing,requester,reason,filed)
           VALUES(?,?,?,?,?,?,'open',?,?,?,?)""",
        (ticket,key,line,item['order_id'],item['sku'],item['bin'],n,staff(ctx),reason,ctx.now))
    record(ctx,key,'short',line,n,{'issue':ticket,'reason':reason})
    return shortage(ctx,ticket)


@get('/picking/shortages')
def shortages(ctx):
    sql="""SELECT s.*,b.warehouse_id,i.name FROM wv_short s JOIN wv_batch b ON b.id=s.wave
           JOIN item i ON s.sku=i.sku WHERE b.store_id=?"""
    args=[ctx.store_id]
    for col in ('state','wave','order_id','sku','agent'):
        if ctx.data.get(col):
            sql+=' AND s.'+col+'=?'
            args.append(ctx.data[col])
    return ctx.page(sql,args,order='s.filed DESC,s.id')


@get('/picking/shortages/<ref>')
def shortage(ctx,ref):
    doc=ctx.one('SELECT * FROM wv_short WHERE id=?',(ref,),missing='缺货单不存在')
    line=assignment(ctx,doc['wave'],doc['assignment'])
    wave=require(ctx,doc['wave'])
    alternatives=[]
    for row in book.choices(ctx,wave['warehouse_id'],doc['sku']):
        if row['id']==line['lot']:
            continue
        n=row['qty_milli']-pickplan.assigned(ctx,row['id'])
        if n>=doc['missing']:
            alternatives.append({**row,'usable':n})
    doc.update(line=line,alternatives=alternatives)
    return doc


def reroute(ctx,doc,chosen):
    line=doc['line']
    alternative=next((item for item in doc['alternatives'] if item['id']==chosen),None)
    if not alternative:
        raise BusinessError('请选取能够补足数量的货位')
    if line['picked']:
        raise BusinessError('已有实物拣出，请先退回再变更批次')
    location=alternative['bin']
    ctx.db.execute(
        """UPDATE wv_pick SET original_bin=bin,original_lot=lot,replacement=1,section=?,bin=?,
           batch=?,lot=?,expires=?,route=?,updated=? WHERE id=?""",
        (location[0],location,alternative['batch'],chosen,alternative['expires'],
         pickplan.scan_cost(location),ctx.now,doc['assignment']))
    ctx.db.execute(
        """INSERT INTO wv_task(wave,section,route_no,changed,status) VALUES(?,?,?,?,'ready')
           ON CONFLICT(wave,section) DO UPDATE SET status='ready',changed=excluded.changed""",
        (doc['wave'],location[0],ord(location[0])-64,ctx.now))


@post('/picking/shortages/<ref>/resolve')
def resolve(ctx,ref):
    doc=shortage(ctx,ref)
    if doc['state']!='open':
        raise BusinessError('该项缺货已处理')
    action,note=ctx.fields('action','note')
    found=0
    if action=='alternate':
        reroute(ctx,doc,ctx.data.get('lot'))
    elif action=='returned':
        found=doc['missing']
    elif action=='reassign':
        original=ctx.data
        try:
            ctx.data={**original,'order_id':doc['order_id'],'reason':note}
            waves.drop(ctx,doc['wave'])
        finally:
            ctx.data=original
    else:
        raise BusinessError('请选择更换库位、原位补齐或订单转交')
    ctx.db.execute(
        """UPDATE wv_short SET state='closed',handling=?,agent=?,resolved=?,note=?,
           found=?,alternative=? WHERE id=?""",
        (action,staff(ctx),ctx.now,note,found,ctx.data.get('lot'),ref))
    record(ctx,doc['wave'],'resolve',doc['assignment'],found,{'action':action,'note':note})
    return shortage(ctx,ref)
