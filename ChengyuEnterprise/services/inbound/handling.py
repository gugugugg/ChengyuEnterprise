"""从进场到交回承运联。预约单管理装卸现场，实物仍由对应采购单生成验收单。"""

from collections import Counter, defaultdict
from datetime import datetime, timedelta
import json

from infrastructure.runtime import BusinessError, Request, encode
from infrastructure.transport import get, post
from services.purchasing import receipt
from services.reporting import period
from services.reporting.inventory import currency
from services.stock.layout import site_of
from . import office, capacity


def stamp(ctx, head, value=None):
    token = value or ctx.data.get('at')
    if not token:
        return ctx.now
    if 'T' not in token:
        token = head['day']+'T'+token
    mark = datetime.fromisoformat(token)
    if not mark.tzinfo:
        mark = mark.replace(tzinfo=ctx.zone)
    return mark.isoformat(timespec='seconds')


def record(ctx, key, stage, **params):
    time = params.pop('stamp',None)
    patch = {**params,'stage':stage,'modified':ctx.now}
    ctx.db.execute('UPDATE receiving_visit SET '+','.join(k+'=:'+k for k in patch)+' WHERE id=:id',
                   {**patch,'id':key})
    office.timeline(ctx,key,stage,params,stamp=time)


@post('/inbound/visits/<key>/arrive')
def arrive(ctx, key):
    head = office.header(ctx,key,'booked')
    seen = stamp(ctx,head)
    corrections = {k:ctx.data[k] for k in ('driver','waybill','plate') if ctx.data.get(k)}
    record(ctx,key,'waiting',stamp=seen,gate_in=seen,**corrections)
    return office.detail(ctx,key)


@post('/inbound/visits/<key>/unload')
def unload(ctx, key):
    head = office.header(ctx,key,'waiting')
    at = stamp(ctx,head)
    if at<head['gate_in']:
        raise BusinessError('卸货开始时刻请核对入场联')
    busy = ctx.one(
        """SELECT plate,waybill FROM receiving_visit
           WHERE stage='active' AND warehouse_id=? AND bay=?""",(head['warehouse_id'],head['bay']))
    if busy:
        raise BusinessError('月台尚有前车在卸货')
    record(ctx,key,'active',stamp=at,work_start=at)
    return office.detail(ctx,key)


@post('/inbound/visits/<key>/check')
def inspect(ctx, key):
    head = office.header(ctx,key,'active')
    rows, = ctx.fields('lines')
    existing = {r['sequence']:r for r in office.loads(ctx,key)}
    for row in rows:
        sequence = int(row['sequence'])
        before = existing.get(sequence)
        if not before:
            raise BusinessError('未找到预约行号')
        reject = int(row.get('rejected_milli',0))
        units = int(row.get('qty_milli',before['quantity']))
        received = units-reject
        if reject and not row.get('reason'):
            raise BusinessError('拒收请注明原因')
        if not 0<=received<=before['outstanding_milli'] or reject<0:
            raise BusinessError('请复核到货量与拒收量')
        data = {k:row[k] for k in ('expiry','manufactured','grade','temperature','water','inspection','batch')
                if k in row}
        data.update(
            accepted_milli=received,rejected_milli=reject,
            memo=row.get('reason') or row.get('memo'))
        updates = ','.join(k+'=:'+k for k in data)
        ctx.db.execute('UPDATE receiving_load SET '+updates+' WHERE visit=:key AND sequence=:i',
                       {'key':key,'i':sequence,**data})
    office.timeline(ctx,key,'check',{'checked':[row['sequence'] for row in rows]},stamp=stamp(ctx,head))
    return office.detail(ctx,key)


def record_parts(ctx, head, line):
    # 收货员给月台的蓝联只写数量。上架按司机提前带来的黄联办。
    # 两联批号不同先问承运人，仓管不另抄一遍。
    planned = ctx.rows(
        """SELECT * FROM inbound_putaway WHERE visit=? AND line=? AND status='held' ORDER BY piece""",
        (head['id'],line['sequence']))
    base = {
        'sku':line['sku'],'position':line['position'],'batch':line['batch'],
        'expires':line['expiry'],'made':line['manufactured'],'grade':line['grade'],
        'inspection':line['inspection'],'reason':line['memo']
    }
    accepted = line['accepted_milli']
    if accepted is None:
        accepted = line['quantity']
    refused = line['rejected_milli'] or 0
    pieces = []
    rest = accepted
    for part in planned:
        if rest<=0 or line['inspection']:
            phase = 'released'
            units = 0
        else:
            phase = 'placed'
            units = min(rest,part['qty_milli'])
            pieces.append({**base,'batch':base['batch'] or part['batch'],'qty_milli':units,
                           'bin':part['bay']})
            rest -= units
        ctx.db.execute(
            """UPDATE inbound_putaway SET status=?,qty_milli=?,last_change=?
               WHERE visit=? AND line=? AND piece=?""",
            (phase,units,ctx.now,head['id'],line['sequence'],part['piece']))
    if rest:
        pieces.append({**base,'qty_milli':rest})
    if refused:
        if not pieces:
            pieces.append({**base,'qty_milli':0})
        pieces[-1]['qty_milli'] += refused
        pieces[-1]['rejected_milli'] = refused
    ctx.db.execute(
        """UPDATE receiving_load SET accepted_milli=?,rejected_milli=? WHERE visit=? AND sequence=?""",
        (accepted,refused,head['id'],line['sequence']))
    return pieces


@post('/inbound/visits/<key>/accept')
def accept(ctx, key):
    head = office.header(ctx,key,'active')
    finish = stamp(ctx,head)
    if finish<head['work_start']:
        raise BusinessError('结束时刻不应早于卸货开始')
    if ctx.data.get('lines'):
        inspect(ctx,key)
    purchases = defaultdict(list)
    for line in office.loads(ctx,key):
        units = record_parts(ctx,head,line)
        if units:
            purchases[line['purchase']].extend(units)
    notes = []
    for purchase,lines in purchases.items():
        data = {
            'operator':office.operator(ctx),'waybill':head['waybill'],'carrier':head['carrier'],
            'ref':key,'lines':lines,'warehouse_id':head['warehouse_id']
        }
        handler = Request(ctx.site,ctx.store_id,data,ctx.db)
        ticket = receipt.receive(handler,purchase)
        ctx.after_commit.extend(handler.after_commit)
        note = ticket['note_id']
        notes.append(note)
        ctx.db.execute(
            'UPDATE receiving_load SET receipt=? WHERE visit=? AND purchase=?',(note,key,purchase))
    record(ctx,key,'verified',stamp=finish,work_finish=finish)
    return {**office.detail(ctx,key),'notes_issued':notes}


def elapsed(begun, ended):
    if not begun or not ended:
        return None
    return round((datetime.fromisoformat(ended)-datetime.fromisoformat(begun)).total_seconds()/60)


def stats(head):
    eta = head['appointment']
    arrival = head['gate_in']
    delay = None
    if arrival and eta is not None:
        local = datetime.fromisoformat(arrival)
        offset = (local.date()-period.date_of(head['day'])).days
        delay = offset*1440+local.hour*60+local.minute-eta
    return {
        'difference':delay,'late':max(0,delay or 0),'early':max(0,-(delay or 0)),
        'waiting':elapsed(head['gate_in'],head['work_start']),
        'handling':elapsed(head['work_start'],head['work_finish']),
        'clearance':elapsed(head['work_finish'],head['gate_out']),
        'minutes':elapsed(head['gate_in'],head['gate_out'])
    }


def fees(head, terms):
    minutes = stats(head)
    cargo = sum(r['quantity'] for r in head['lines'])
    reject = sum(r['rejected_milli'] or 0 for r in head['lines'])
    by_case = 0
    for row in head['lines']:
        pack = max(1,row['sale_pack'])*1000
        by_case += (row['quantity']+pack-1)//pack
    allowed = int(terms.get('included',30))
    unit = int(terms.get('step',15))
    chargeable = max(0,(minutes['waiting'] or 0)-allowed)
    excess = (chargeable+unit-1)//unit
    setup = int(terms.get('entry',0))
    staff = int(terms.get('per_case',0))*by_case
    stay = excess*int(terms.get('per_step',0))
    cooling = int(terms.get('cooling',0)) if head['area'] in ('chilled','frozen') else 0
    return {
        'on_site':minutes,'cartons':by_case,'quantity_milli':cargo,'rejected_milli':reject,
        'excess':chargeable,'steps':excess,'entry':setup,'handling':staff,'waiting':stay,'cooling':cooling,
        'total':setup+staff+stay+cooling
    }


@post('/inbound/visits/<key>/costs')
def quote(ctx, key):
    head = office.detail(ctx,key)
    return {**fees(head,ctx.data),'currency':currency(ctx,head['warehouse_id'])}


@post('/inbound/visits/<key>/depart')
def clear(ctx, key):
    office.header(ctx,key,'verified')
    head = office.detail(ctx,key)
    at = stamp(ctx,head)
    if at<head['work_finish']:
        raise BusinessError('请核对卸货结束时间')
    head['gate_out'] = at
    cost = fees(head,ctx.data.get('charges',{}))
    if cost['total']:
        charge = ctx.serial('DH')
        ctx.db.execute(
            """INSERT INTO dock_invoice(id,warehouse_id,visit,carrier,day,currency,fee,amount,
                       created,operator,status,reference)
               VALUES(?,?,?,?,?,?,?,?,?,?,'pending',?)""",
            (charge,head['warehouse_id'],key,head['carrier'],at[:10],currency(ctx,head['warehouse_id']),
             encode(cost),cost['total'],ctx.now,office.operator(ctx),head['waybill']))
    record(ctx,key,'cleared',stamp=at,gate_out=at,handling_fee=cost['total'])
    return {**office.detail(ctx,key),'settlement':cost}


@get('/inbound/charges')
def charges(ctx):
    span = period.selection(ctx)
    query = 'SELECT * FROM dock_invoice WHERE warehouse_id=? AND day BETWEEN ? AND ?'
    params = [site_of(ctx),*span.values]
    for k in ('status','carrier','operator','visit'):
        if ctx.data.get(k):
            query += ' AND '+k+'=?'
            params.append(ctx.data[k])
    return ctx.page(query,params,order='day DESC,id DESC',convert=lambda r:{**r,'fee':json.loads(r['fee'])})


@post('/inbound/charges/<ref>/confirm')
def confirm(ctx, ref):
    row = ctx.one('SELECT * FROM dock_invoice WHERE id=?',(ref,),missing='未找到承运联')
    ctx.db.execute(
        "UPDATE dock_invoice SET status='confirmed',reference=?,operator=? WHERE id=?",
        (ctx.data.get('reference') or row['reference'],office.operator(ctx),ref))
    return ctx.one('SELECT * FROM dock_invoice WHERE id=?',(ref,))
