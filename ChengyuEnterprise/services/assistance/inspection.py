"""会办实物与交班袋。验退过程中原票与仓库接货人员共用一张记录。"""

from infrastructure.runtime import BusinessError
from infrastructure.transport import get,post
from . import links,requests


RESULTS={'available':'上架','inspect':'仓库待验','damaged':'破损品'}


def header(ctx,key):
    return ctx.one('SELECT * FROM agency_inspection WHERE id=? AND outlet=?',
                   (key,ctx.store_id),missing='本营业点未登记此验货批次')


def items(ctx,key):
    return ctx.rows('SELECT * FROM agency_parcel WHERE batch=? ORDER BY line',(key,))


def change(ctx,key,action,state,comment):
    previous=header(ctx,key)
    ctx.db.execute(
        '''INSERT INTO agency_memo(batch,clerk,occurred,topic,before_state,after_state,comments)
           VALUES(?,?,?,?,?,?,?)''',
        (key,links.operator(ctx),ctx.now,action,previous['state'],state,comment))
    ctx.db.execute('UPDATE agency_inspection SET state=? WHERE id=?',(state,key))


def loadable(ctx,key):
    result=header(ctx,key)
    if result['state'] not in ('received','checking'):
        raise BusinessError('验退记录已经交班，请从交班簿查阅')
    return result


def count(rows):
    status=dict(received=0,wanted=0,unchecked=0,available=0,inspect=0,damaged=0,short=0,excess=0)
    for row in rows:
        status['wanted']+=row['qty_milli']
        if row['received_milli'] is None:
            status['unchecked']+=1
            continue
        accepted=row['received_milli']
        status['received']+=accepted
        status[row['result']]+=accepted
        net=accepted-row['qty_milli']
        status['short']+=max(-net,0)
        status['excess']+=max(net,0)
    status['complete']=not any(status[f] for f in ('unchecked','short','excess'))
    return status


@post('/agency/requests/<key>/check-in')
def register(ctx,key):
    record=requests.load(ctx,key)
    requests.check_payment(ctx,record)
    batch=ctx.serial('CV')
    ticket=record['ticket']
    doc=record['document']
    parcel=ctx.data.get('parcel')
    ctx.db.execute(
        """INSERT INTO agency_inspection(id,outlet,original,document,incoming,clerk,receive_at,state,
           memo,ticket,handling) VALUES(?,?,?,?,?,?,?,'received',?,?,?)""",
        (batch,ctx.store_id,doc['sale_store'],key,parcel,links.operator(ctx),ctx.now,
         ctx.data.get('memo'),ticket,ctx.data.get('handling','counter')))
    ctx.db.executemany(
        '''INSERT INTO agency_parcel(batch,line,original,sku,qty_milli,article,unit,lot)
           VALUES(?,?,?,?,?,?,?,?)''',
        ((batch,r['line'],r['original'],r['sku'],r['qty_milli'],r['article'],r['measure'],r['batch'])
         for r in doc['lines']))
    change(ctx,batch,'arrive','received',ctx.data.get('memo','收到待退商品'))
    return detail(ctx,batch)


@get('/agency/inspections')
def work(ctx):
    sql='''SELECT b.*,c.amount,c.currency,c.operator,
           (SELECT count(*) FROM agency_parcel l WHERE l.batch=b.id) AS pieces,
           (SELECT sum(received_milli) FROM agency_parcel l WHERE l.batch=b.id) AS received
           FROM agency_inspection b JOIN agency_copy c ON c.id=b.document WHERE b.outlet=?'''
    params=[ctx.store_id]
    for field in ('ticket','state','original','document','incoming','handling','clerk'):
        if ctx.data.get(field):
            sql+=' AND b.'+field+'=?'
            params.append(ctx.data[field])
    if ctx.data.get('date'):
        sql+=' AND substr(receive_at,1,10)=?'
        params.append(ctx.data['date'])
    if ctx.data.get('sku'):
        sql+=' AND b.id IN (SELECT batch FROM agency_parcel WHERE sku=?)'
        params.append(ctx.data['sku'])
    return ctx.page(sql,params,order='b.receive_at DESC,b.id DESC')


@get('/agency/inspections/<key>')
def detail(ctx,key):
    data=header(ctx,key)
    data['items']=items(ctx,key)
    data['totals']=count(data['items'])
    data['history']=ctx.rows('SELECT * FROM agency_memo WHERE batch=? ORDER BY seq',(key,))
    return data


@post('/agency/inspections/<key>/receive')
def record(ctx,key):
    sheet=loadable(ctx,key)
    lines,=ctx.fields('lines')
    prior={r['line']:r for r in items(ctx,key)}
    for data in lines:
        row=prior[int(data['line'])]
        qty=int(data.get('received_milli',row['qty_milli']))
        decision=data.get('kind',row['result'] or 'inspect')
        if decision not in RESULTS:
            raise BusinessError('请填写上架、待验或破损')
        ctx.db.execute(
            '''UPDATE agency_parcel SET received_milli=?,appearance=?,result=?,lot=?,made_on=?,
               expires=?,notes=? WHERE batch=? AND line=?''',
            (qty,data.get('appearance'),decision,data.get('lot',row['lot']),data.get('made_on'),
             data.get('expires'),data.get('notes'),key,row['line']))
    change(ctx,key,'inspect','checking',ctx.data.get('memo','核对实物 %d 项'%len(lines)))
    return detail(ctx,key)


@post('/agency/inspections/<key>/seal')
def seal(ctx,key):
    sheet=loadable(ctx,key)
    rows=items(ctx,key)
    status=count(rows)
    if not status['complete']:
        raise BusinessError('实物与原回执数量不符，请向区域申请更正')
    memo=ctx.data.get('memo','实物清点完毕')
    if links.available(ctx):
        response=links.connect(ctx,'decision',id=sheet['document'],action='inspect',memo=memo,
                               lines=[dict(line=r['line'],kind=r['result'],batch=r['lot']) for r in rows])
        requests.store(ctx,response)
    ctx.db.execute(
        'UPDATE agency_inspection SET inspection=?,closed_at=? WHERE id=?',
        (links.operator(ctx),ctx.now,key))
    change(ctx,key,'seal','sealed',memo)
    return detail(ctx,key)


@post('/agency/inspections/<key>/decline')
def reject(ctx,key):
    memo,=ctx.fields('memo')
    previous=header(ctx,key)
    if previous['state']=='paid':
        raise BusinessError('商品已入库，请从库存台账办理')
    change(ctx,key,'reject','returned',memo)
    return detail(ctx,key)


def payable(ctx,document,batch):
    report=header(ctx,batch)
    if report['document']!=document or report['state']!='sealed':
        raise BusinessError('请核对验退回执是否相符并已签字')
    return [dict(sku=r['sku'],position=r['original'],qty_milli=r['received_milli'],
                 kind=r['result'],batch=r['lot']) for r in items(ctx,batch)]


def completed(ctx,batch,refund):
    ctx.db.execute('UPDATE agency_inspection SET refund_no=? WHERE id=?',(refund,batch))
    change(ctx,batch,'payment','paid',refund)


@get('/agency/receiving')
def by_lot(ctx):
    query="""SELECT b.id,b.state,b.document,b.incoming,b.original,b.ticket,b.clerk,b.receive_at,
             b.refund_no,r.line,r.sku,r.article,r.unit,r.lot,r.result,r.qty_milli,r.received_milli,
             r.made_on,r.expires,r.appearance,r.notes,d.movement
             FROM agency_inspection b JOIN agency_parcel r ON b.id=r.batch
             LEFT JOIN refund_detail d ON d.refund_id=b.refund_no AND d.position=r.line
             WHERE b.outlet=?"""
    args=[ctx.store_id]
    if ctx.data.get('from'):
        query+=' AND substr(b.receive_at,1,10)>=?'
        args.append(ctx.data['from'])
    if ctx.data.get('to'):
        query+=' AND substr(b.receive_at,1,10)<=?'
        args.append(ctx.data['to'])
    for k in ('r.lot','r.sku','r.result','b.state','b.original','b.document','b.incoming'):
        if ctx.data.get(k[2:]):
            query+=' AND '+k+'=?'
            args.append(ctx.data[k[2:]])
    result=ctx.page(query,args,order='b.receive_at DESC,b.id DESC,r.line')
    result['totals']=ctx.rows(
        '''SELECT state,result,count(*) AS entries,sum(qty_milli) AS expected,
           sum(received_milli) AS actual FROM ('''+query+') GROUP BY state,result',args)
    return result
