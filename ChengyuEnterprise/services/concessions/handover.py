"""商户进退场会签。租区设施由楼面、工程部和收银主管分项点交。"""

from collections import Counter
from datetime import timedelta

from infrastructure.runtime import BusinessError
from infrastructure.transport import get, post
from services.reporting import period
from . import agreements, office, tenancy


EQUIPMENT = {
    '水表':('meter','吨'),'电表':('meter','千瓦时'),'燃气表':('meter','立方米'),
    '卷闸':('access','套'),'门禁卡':('access','张'),'钥匙':('access','把'),
    '新风':('engineering','组'),'空调':('engineering','台'),'照明':('engineering','组'),
    '下水':('engineering','点')
}


def standard(ctx, trade, kind):
    site = tenancy.unit(ctx,trade['unit'])
    items = []
    for facility in site['facilities']:
        group,measure = EQUIPMENT.get(facility,('facility','套'))
        expected = None if group=='meter' else 1
        items.append({'kind':group,'name':facility,'unit':measure,'expected':expected})
    items.extend([
        {'kind':'access','name':'钥匙','unit':'把','expected':2},
        {'kind':'access','name':'员工门禁卡','unit':'张','expected':2},
        {'kind':'desk','name':'专柜收款牌','unit':'套','expected':1},
        {'kind':'desk','name':'营业资料联','unit':'份','expected':1}
    ])
    if kind=='leave':
        entered = ctx.one(
            """SELECT * FROM mall.mall_handback WHERE lease=? AND kind='enter'
               AND status='closed' ORDER BY completed DESC LIMIT 1""",(trade['id'],))
        if entered:
            confirmed = ctx.rows(
                '''SELECT kind,name,unit,actual AS expected FROM mall.mall_inspection
                   WHERE handover=? ORDER BY sequence''',(entered['id'],))
            if confirmed:
                items = confirmed
    return items


def record(ctx, key):
    return ctx.one(
        'SELECT * FROM mall.mall_handback WHERE id=? AND store_id=?',
        (key,ctx.store_id),missing='没有此张进退场单')


def inspections(ctx, key):
    return ctx.rows(
        'SELECT * FROM mall.mall_inspection WHERE handover=? ORDER BY sequence',(key,))


def outstanding(items):
    return [row for row in items if row['state']=='pending' or row['state']=='dispute']


@get('/mall/handovers')
def register(ctx):
    query = '''SELECT h.*,c.trade_name,c.unit,
               (SELECT count(*) FROM mall.mall_inspection i
                WHERE i.handover=h.id AND i.state IN ('pending','dispute')) todo
               FROM mall.mall_handback h JOIN mall.counter_right c ON h.lease=c.id
               WHERE h.store_id=?'''
    params = [ctx.store_id]
    for key in ('kind','tenant','lease','status','operator','effective'):
        if ctx.data.get(key):
            query += ' AND h.'+key+'=?'
            params.append(ctx.data[key])
    if ctx.data.get('before'):
        query += ' AND h.effective<=?'
        params.append(ctx.data['before'])
    return ctx.page(query,params,order='h.effective DESC,h.id DESC')


@get('/mall/handovers/<key>')
def file(ctx, key):
    form = record(ctx,key)
    form['items'] = inspections(ctx,key)
    form['todo'] = len(outstanding(form['items']))
    form['states'] = dict(Counter(r['state'] for r in form['items']))
    form['damage'] = sum(item['damage'] or 0 for item in form['items'])
    return form


def item(ctx, key, sequence, data):
    number = ctx.serial('MIN')
    expected = data.get('expected')
    ctx.db.execute(
        """INSERT INTO mall.mall_inspection(id,handover,kind,sequence,name,unit,assigned,agreed,
           state,notes) VALUES(?,?,?,?,?,?,?,?,'pending',?)""",
        (number,key,data.get('kind','facility'),sequence,data['name'],data.get('unit','件'),
         expected,expected,data.get('memo')))
    return number


@post('/mall/leases/<lease>/handovers')
def notice(ctx, lease):
    kind,effective = ctx.fields('kind','effective')
    entry = tenancy.current(ctx,lease)
    if kind=='enter':
        if entry['status']!='reserved':
            raise BusinessError('请先办理铺位预留')
        if not agreements.match(ctx,lease,effective):
            raise BusinessError('入场当日无有效合同')
    elif kind=='leave':
        if entry['status']!='operating':
            raise BusinessError('请先核实当前经营情况')
        ctx.db.execute(
            """UPDATE mall.counter_right SET status='leaving',ends=?,modified=? WHERE id=?""",
            (effective,ctx.now,lease))
    elif kind!='check':
        raise BusinessError('交接类型为入场、离场或在场点验')
    key = ctx.serial('MHB')
    rows = ctx.data.get('items') or standard(ctx,entry,kind)
    ctx.db.execute(
        """INSERT INTO mall.mall_handback(id,store_id,lease,kind,effective,notified,expected,
           tenant,incoming,status,advice,operator,created)
           VALUES(?,?,?,?,?,?,?,?,?,'checking',?,?,?)""",
        (key,ctx.store_id,lease,kind,effective,ctx.today,ctx.data.get('expected',effective),
         entry['tenant'],ctx.data.get('incoming'),ctx.data.get('memo'),office.clerk(ctx),ctx.now))
    for number,line in enumerate(rows,1):
        item(ctx,key,number,line)
    office.log(ctx,'handover',key,kind,'发起铺位点交',lease=lease,tenant=entry['tenant'],
               body={'date':effective,'items':len(rows)})
    return file(ctx,key)


def active(ctx, key):
    document = record(ctx,key)
    if document['status']!='checking':
        raise BusinessError('点交已结束')
    return document


@post('/mall/handovers/<key>/add')
def add(ctx, key):
    active(ctx,key)
    items, = ctx.fields('items')
    pos = len(inspections(ctx,key))
    for n,row in enumerate(items,1):
        item(ctx,key,n+pos,row)
    return file(ctx,key)


def disposition(agreed, actual, data, meter):
    if data.get('accept'):
        return 'settled'
    if meter:
        return 'dispute' if agreed is not None and actual<agreed else 'read'
    return 'dispute' if agreed is not None and actual!=agreed else 'agreed'


@post('/mall/handovers/<key>/inspect')
def inspect(ctx, key):
    form = active(ctx,key)
    items, = ctx.fields('items')
    by_code = {r['id']:r for r in inspections(ctx,key)}
    checked = []
    for line in items:
        previous = by_code.get(line['id'])
        if not previous:
            raise BusinessError('请核对点交单与项目号')
        actual = int(line.get('actual',previous['actual']))
        agreed = line.get('agreed',previous['agreed'])
        state = disposition(agreed,actual,line,previous['kind']=='meter')
        cost = int(line.get('damage',previous['damage'] or 0))
        note = line.get('memo') or previous['notes']
        ctx.db.execute(
            '''UPDATE mall.mall_inspection SET actual=?,agreed=?,damage=?,state=?,
               notes=?,operator=?,happened=? WHERE id=?''',
            (actual,agreed,cost,state,note,office.clerk(ctx),ctx.now,line['id']))
        checked.append({'name':previous['name'],'qty':actual,'charge':cost,'result':state})
    office.log(ctx,'handover',key,'check','点交记录',lease=form['lease'],tenant=form['tenant'],body=checked)
    return file(ctx,key)


@post('/mall/handovers/<key>/cancel')
def cancel(ctx, key):
    form = active(ctx,key)
    if form['kind']=='leave':
        ctx.db.execute(
            "UPDATE mall.counter_right SET status='operating',ends=NULL,modified=? WHERE id=?",
            (ctx.now,form['lease']))
    ctx.db.execute(
        """UPDATE mall.mall_handback SET status='cancelled',completed=?,notes=? WHERE id=?""",
        (ctx.now,ctx.data.get('memo'),key))
    office.log(ctx,'handover',key,'cancel','撤回点交',lease=form['lease'],tenant=form['tenant'])
    return file(ctx,key)


@post('/mall/handovers/<key>/complete')
def complete(ctx, key):
    received, = ctx.fields('received')
    handback = active(ctx,key)
    lines = inspections(ctx,key)
    pending = outstanding(lines)
    if pending:
        raise BusinessError('待交接或待协商共 %d 项'%len(pending))
    rights = tenancy.current(ctx,handback['lease'])
    if handback['kind']=='enter':
        tenancy.agreement_space(ctx,rights)
        ctx.db.execute(
            """UPDATE mall.counter_right SET status='operating',starts=?,modified=? WHERE id=?""",
            (handback['effective'],ctx.now,rights['id']))
    elif handback['kind']=='leave':
        ctx.db.execute(
            """UPDATE mall.counter_right SET status='ended',ends=?,modified=? WHERE id=?""",
            (handback['effective'],ctx.now,rights['id']))
    ctx.db.execute(
        """UPDATE mall.mall_handback SET status='closed',supervisor=?,approved=?,received=?,
           completed=?,notes=? WHERE id=?""",
        (office.clerk(ctx),ctx.now,received,ctx.now,ctx.data.get('memo'),key))
    office.log(ctx,'handover',key,'close','点交签回',lease=rights['id'],tenant=rights['tenant'],
               body={'received':received,'damage':sum(r['damage'] or 0 for r in lines)})
    return file(ctx,key)


@get('/mall/handovers/<key>/charges')
def report(ctx, key):
    doc = file(ctx,key)
    consumption = []
    charges = []
    for row in doc['items']:
        if row['kind']=='meter' and row['actual'] is not None:
            initial = row['assigned']
            final = row['actual']
            consumption.append({
                'name':row['name'],'unit':row['unit'],'begin':initial,'end':final,
                'difference':final-initial if initial is not None else None
            })
        if row['damage']:
            charges.append({
                'name':row['name'],'amount':row['damage'],'memo':row['notes'],
                'position':row['sequence'],'operator':row['operator']
            })
    return {
        'id':key,'lease':doc['lease'],'date':doc['effective'],'state':doc['status'],
        'damages':charges,'readings':consumption,'amount':doc['damage']
    }
