"""价签编版与核发。营业台保留每一次下发前的工作样，离线机使用整批机读卡。"""

from base64 import b64encode,b64decode
import json

from foundation import rail_port as driver
from infrastructure.runtime import BusinessError,encode
from infrastructure.transport import get,post

from . import rates,rack


@get('/rail/orders')
def directory(ctx):
    sql='SELECT * FROM till.rail_order WHERE 1=1'
    values=[]
    for name in ('panel','status','issuer','signer','origin','day'):
        if ctx.data.get(name):
            sql+=' AND '+name+'=?'
            values.append(ctx.data[name])
    if ctx.data.get('sku'):
        sql+=' AND id IN (SELECT booklet FROM till.rail_letter WHERE sku=?)'
        values.append(ctx.data['sku'])
    if ctx.data.get('q'):
        sql+=' AND (id LIKE ? OR title LIKE ? OR template LIKE ?)'
        values+=['%'+ctx.data['q']+'%']*3
    return ctx.page(sql,values,order='compiled DESC,id DESC')


def header(ctx,key):
    return ctx.one('SELECT * FROM till.rail_order WHERE id=?',(key,),missing='未找到价签编版单')


def recover(row):
    for key in ('prior','desired','source','samples','film'):
        if row.get(key):
            row[key]=json.loads(row[key])
    return row


def letters(ctx,key):
    rows=ctx.rows('SELECT * FROM till.rail_letter WHERE booklet=? ORDER BY position',(key,))
    return [recover(r) for r in rows]


@get('/rail/orders/<key>')
def record(ctx,key):
    doc=header(ctx,key)
    doc['items']=letters(ctx,key)
    doc['cycles']=ctx.rows(
        '''SELECT id,started,ended,operator,mode,total,status,sequence,sent,held,failed
           FROM till.rail_cycle WHERE booklet=? ORDER BY sequence''',(key,))
    doc['currency']=ctx.store['currency']
    return doc


def file_rows(ctx,data):
    code=data['panel']
    day=data.get('day') or ctx.today
    box=rack.panel(ctx,code)
    revision=box['generation']+1
    panel={r['address']:r for r in rack.sockets(ctx,code)}
    available=[]
    dropped=[]
    try:
        for model in driver.import_strip(b64decode(data['content'])):
            slot=panel.get(model['address'])
            if not slot:
                dropped.append(model['address'])
                continue
            series={**model,'printing':revision}
            item,_=rates.current(ctx,box,slot,day)
            line={
                'binding':slot['binding'],'supply':'file','source':data.get('name','机读卡'),
                'article':item['name'],'barcode':item['barcode'],'listed':item['price'],'form':series,
                'method':'external','reduced':model['additional'],'expected':rates.screen_value(item['price'],slot),
            }
            available.append(rates.proof(ctx,code,line,day))
    except (driver.RegisterError,ValueError,KeyError) as exc:
        raise BusinessError('下载器不能识别本批价签卡 '+str(exc)) from exc
    return rates.preview(ctx,box,available,dropped,day,revision)


@post('/rail/import/preview')
def read_sheet(ctx):
    ctx.fields('content','panel')
    return file_rows(ctx,ctx.data)


def compose(ctx,pack,options,origin='counter'):
    if not pack['items']:
        raise BusinessError('本次没有符合条件的价签')
    document=ctx.serial('SGB')
    panel=pack['panel']
    title=options.get('title') or pack['day']+' '+panel+' 换签'
    sequence=pack['generation']
    ctx.db.execute(
        """INSERT INTO till.rail_order(id,panel,store_id,title,day,compiled,issuer,origin,template,generation,
           pieces,price_changes,caption,original,status,updated)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,'draft',?)""",
        (document,panel,ctx.store_id,title,pack['day'],ctx.now,rack.clerk(ctx),origin,options.get('name'),
         sequence,pack['pieces'],pack['price_changes'],options.get('memo'),options.get('original'),ctx.now))
    lines=[]
    for i,row in enumerate(pack['items'],1):
        card=row['form']
        sample=row['image']
        before=row['previous']
        source={k:v for k,v in row.items() if k not in ('previous','form','image')}
        lines.append((
            document,i,row['address'],row['binding'],row['sku'],card['price'],sample['price'],row['listed'],
            row['method'],encode(before) if before else None,encode(card),encode(source),encode(sample),
        ))
    ctx.db.executemany(
        """INSERT INTO till.rail_letter(
           booklet,position,address,binding,sku,amount,display,listed,method,prior,desired,source,samples,outcome)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,'open')""",lines)
    ctx.db.execute('UPDATE till.rail_panel SET generation=? WHERE code=?',(sequence,panel))
    rack.motion(ctx,panel,'prepare',document=document,memo=title,new={'generation':sequence,'rows':len(lines)})
    return record(ctx,document)


@post('/rail/import')
def cabinet(ctx):
    return compose(ctx,read_sheet(ctx),ctx.data,'portable')


@post('/rail/orders')
def prepare(ctx):
    return compose(ctx,rates.page(ctx),ctx.data)


@get('/rail/orders/<key>/download')
def download(ctx,key):
    doc=record(ctx,key)
    rows=[r['desired'] for r in doc['items']]
    try:
        raw=driver.export_strip(rows)
    except driver.RegisterError as error:
        raise BusinessError('旧台不支持这组价签内容') from error
    return {
        'name':key+'.sgd','content':b64encode(raw).decode('ascii'),'mime':'application/octet-stream',
        'bytes':len(raw),'pieces':len(rows),'generation':doc['generation'],'encoding':'gb18030',
    }


@get('/rail/orders/<key>/compare')
def changed(ctx,key):
    doc=record(ctx,key)
    code=doc['panel']
    box=rack.panel(ctx,code)
    slips={row['address']:row for row in rack.sockets(ctx,code)}
    rows=[]
    day=ctx.data.get('day') or doc['day']
    for item in doc['items']:
        port=slips.get(item['address'])
        changes=[]
        line={}
        if not port:
            changes.append('removed')
        else:
            if port['binding']!=item['binding']:
                changes.append('binding')
            if port['sku']!=item['sku']:
                changes.append('product')
            current,price_id=rates.current(ctx,box,port,day)
            if current['price']!=item['listed']:
                changes.append('rate')
            line=dict(current=port['sku'],price=current['price'],rate=price_id,
                      price_change=current['price']-item['listed'])
            previous=rack.glass(ctx,code,item['address'])
            if previous and previous['revision']>doc['generation']:
                changes.append('recent')
        rows.append({
            'position':item['position'],'address':item['address'],'sku':item['sku'],
            'amount':item['listed'],'issues':changes,'valid':not changes,**line,
        })
    return {'id':key,'day':day,'panel':code,'changes':sum(not r['valid'] for r in rows),'items':rows}


@post('/rail/orders/<key>/review')
def sign(ctx,key):
    action,=ctx.fields('action')
    target={'approve':'approved','return':'returned','withdraw':'cancelled'}
    if action not in target:
        raise BusinessError('请核准或退回该编版')
    doc=header(ctx,key)
    if doc['status'] not in ('draft','approved') or action!='withdraw' and doc['status']!='draft':
        raise BusinessError('该编版已办理，请查询下发记录')
    memo=ctx.data.get('memo')
    ctx.db.execute('''UPDATE till.rail_order SET signer=?,signature=?,status=?,finding=?,updated=?
                      WHERE id=?''',(rack.clerk(ctx),ctx.now,target[action],memo,ctx.now,key))
    rack.motion(ctx,doc['panel'],action,document=key,memo=memo)
    return record(ctx,key)


@post('/rail/orders/<key>/reissue')
def reissue(ctx,key):
    source=record(ctx,key)
    params={**ctx.data,'original':key,'panel':source['panel']}
    if not params.get('addresses'):
        params['addresses']=[r['address'] for r in source['items']]
    return compose(ctx,rates.render(ctx,params),params,'reissue')
