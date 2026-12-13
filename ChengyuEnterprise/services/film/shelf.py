"""营业档案的编卷与目录。"""

import json

from infrastructure.runtime import BusinessError, Request, encode
from infrastructure.transport import get,post
from . import originals


MODELS={
    'workroom':{
        'name':'财务室双栏','edition':3,'line_width':42,'encoding':'utf-8',
        'layout':{'height':66,'columns':2,'separate_day':True,'separate_series':False},
    },
    'micro':{
        'name':'柜台微缩卷','edition':3,'line_width':32,'encoding':'utf-8',
        'layout':{'height':78,'columns':3,'separate_day':False,'separate_series':False,'gutter':1},
    },
    'jacket':{
        'name':'门店插片袋','edition':3,'line_width':48,'encoding':'utf-8',
        'layout':{'height':72,'columns':1,'separate_day':True,'separate_series':True},
    },
    'silver':{
        'name':'银萍半栏机','edition':2,'line_width':36,'encoding':'gb18030',
        'layout':{'height':56,'columns':2,'top':2,'bottom':2,'gutter':1,'separate_day':True},
    },
    'east':{
        'name':'东湾营业档案机','edition':2,'line_width':40,'encoding':'cp932',
        'layout':{'height':66,'columns':2,'separate_day':True},
    },
}
PURPOSES={'original':'营业留存联','finance':'会计联','counter':'柜面副联'}
ORDER={'time':'营业日与时间','shift':'班次','department':'分类','reference':'原始业务号'}


def clerk(ctx):
    return ctx.data.get('operator') or '档案室'


def at(ctx,store):
    return Request(ctx.site,store,ctx.data,ctx.db)


def log(ctx,volume,event,prior=None,state=None,reference=None,notes=None):
    ctx.db.execute(
        '''INSERT INTO film_event(volume,event,occurred,branch,actor,before_state,after_state,
                reference,notes) VALUES(?,?,?,?,?,?,?,?,?)''',
        (volume,event,ctx.now,ctx.store_id,clerk(ctx),prior,state,reference,notes))


def decode(row):
    for key in ('scope','format'):
        if key in row:
            row[key]=json.loads(row[key])
    return row


def volume(ctx,key,*states):
    row=ctx.one('SELECT * FROM film_volume WHERE id=?',(key,),missing='没有该营业卷')
    if states and row['state'] not in states:
        raise BusinessError('本卷在当前状态下不能办理该项手续')
    return decode(row)


def convert_source(row):
    row['marks']=json.loads(row['marks'])
    if 'payload' in row:
        row['payload']=json.loads(row['payload'])
    return row


def source(ctx,key,serial):
    return convert_source(ctx.one('SELECT * FROM film_source WHERE volume=? AND serial=?',
                                  (key,serial),missing='本卷没有这一张单据'))


def records(ctx,key):
    for row in ctx.db.execute('SELECT * FROM film_source WHERE volume=? ORDER BY serial',(key,)):
        yield convert_source(dict(row))


def change(ctx,row,action,state,memo=None):
    ctx.db.execute('UPDATE film_volume SET state=? WHERE id=?',(state,row['id']))
    log(ctx,row['id'],action,row['state'],state,notes=memo)


@get('/films/models')
def models(ctx):
    return dict(purposes=PURPOSES,orders=ORDER,
                items=[dict(config,code=k) for k,config in MODELS.items()],
                kinds={k:v[0] for k,v in originals.BINDINGS.items()})


@get('/films/preview')
def preview(ctx):
    scope=originals.Period.selection(ctx)
    rows=originals.list_sources(ctx,scope,ctx.data.get('order_by'))
    page=max(1,int(ctx.data.get('page',1)))
    size=int(ctx.data.get('limit',40))
    return dict(total=len(rows),categories=originals.catalogue(rows),scope=scope.rules(),
                page=page,limit=size,items=rows[(page-1)*size:page*size])


@post('/films')
def new(ctx):
    label,=ctx.fields('label')
    purpose=ctx.data.get('purpose','original')
    model=ctx.data.get('template','workroom')
    if model not in MODELS or purpose not in PURPOSES:
        raise BusinessError('请从在用机型和所需联次中选择')
    form=MODELS[model]
    order=ctx.data.get('order_by','time')
    period=originals.Period.selection(ctx)
    documents=originals.list_sources(ctx,period,order)
    if not documents:
        raise BusinessError('选定期间没有要归档的营业记录')
    key=ctx.serial('JB')
    ctx.db.execute(
        '''INSERT INTO film_volume(id,label,branch,warehouse,currency,edition,start_date,end_date,purpose,
              template,format,encoding,line_width,order_by,scope,section,hold_until,state,created,creator,
              origin,originals,notes)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,'selected',?,?,?,?,?)''',
        (key,label,ctx.store_id,ctx.store['warehouse_id'],ctx.store['currency'],form['edition'],
         period.start,period.end,purpose,model,encode(form['layout']),form['encoding'],form['line_width'],
         order,encode(period.rules()),ctx.data.get('section'),ctx.data.get('hold_until'),ctx.now,clerk(ctx),
         ctx.data.get('origin'),len(documents),ctx.data.get('notes')))
    originals.freeze(ctx,key,documents)
    log(ctx,key,'assemble',state='selected',notes=label)
    return detail(ctx,key)


@post('/films/<key>/rescan')
def rescan(ctx,key):
    row=volume(ctx,key,'selected','prepared')
    from . import exposure
    period=originals.Period.selection(ctx,row['scope'])
    source_ctx=at(ctx,row['branch'])
    receipts=originals.list_sources(source_ctx,period,row['order_by'])
    if not receipts:
        raise BusinessError('本期没有新资料')
    exposure.clear(ctx,key)
    ctx.db.execute('DELETE FROM film_relation WHERE volume=?',(key,))
    ctx.db.execute('DELETE FROM film_source WHERE volume=?',(key,))
    originals.freeze(source_ctx,key,receipts)
    ctx.db.execute(
        '''UPDATE film_volume SET originals=?,leaves=0,frames=0,payload_bytes=0,net=0,tax=0,
           prepared=NULL WHERE id=?''',(len(receipts),key))
    change(ctx,row,'rescan','selected',ctx.data.get('memo'))
    return detail(ctx,key)


@get('/films')
def index(ctx):
    query='''SELECT v.*,b.title AS box_title,b.location AS shelf_location
             FROM film_volume v LEFT JOIN film_cabinet b ON b.id=v.box WHERE 1=1'''
    args=[]
    if not ctx.data.get('network'):
        query+=' AND v.branch=?'
        args.append(ctx.store_id)
    for field in ('branch','template','section','purpose','box','state','creator','origin'):
        if ctx.data.get(field):
            query+=' AND v.'+field+'=?'
            args.append(ctx.data[field])
    if ctx.data.get('from'):
        query+=' AND v.end_date>=?'
        args.append(ctx.data['from'])
    if ctx.data.get('to'):
        query+=' AND v.start_date<=?'
        args.append(ctx.data['to'])
    if ctx.data.get('reference'):
        query+=' AND v.id IN (SELECT volume FROM film_source WHERE reference=? OR parent=?)'
        args.extend([ctx.data['reference']]*2)
    if ctx.data.get('q'):
        query+=' AND (v.label LIKE ? OR v.id LIKE ? OR v.notes LIKE ?)'
        args.extend(['%'+ctx.data['q']+'%']*3)
    return ctx.page(query,args,order='v.created DESC,v.id DESC',convert=decode)


@get('/films/<key>')
def detail(ctx,key):
    row=volume(ctx,key)
    row['categories']=ctx.rows(
        '''SELECT kind,count(*) AS documents,sum(amount) AS amount,sum(tax) AS tax,
           sum(qty_milli) AS qty_milli,min(day) AS first_day,max(day) AS last_day
           FROM film_source WHERE volume=? GROUP BY kind ORDER BY min(serial)''',(key,))
    for group in row['categories']:
        group['title']=originals.BINDINGS[group['kind']][0]
    row['events']=ctx.rows('SELECT * FROM film_event WHERE volume=? ORDER BY id DESC',(key,))
    row['assessments']=ctx.rows(
        '''SELECT id,observed,clerk,rows,differences,remarks FROM film_assessment
           WHERE volume=? ORDER BY observed DESC,id DESC''',(key,))
    row['access']=ctx.rows(
        '''SELECT status,count(*) AS requests,sum(print_count) AS copies FROM film_request
           WHERE volume=? GROUP BY status''',(key,))
    row['catalogue']=ctx.one('SELECT * FROM film_catalogue WHERE volume=?',(key,))
    if row['catalogue']:
        row['catalogue']['summary']=json.loads(row['catalogue']['summary'])
    return row


@post('/films/<key>/withdraw')
def withdraw(ctx,key):
    row=volume(ctx,key,'selected','prepared')
    reason,=ctx.fields('memo')
    change(ctx,row,'withdraw','withdrawn',reason)
    return detail(ctx,key)


@post('/films/<key>/seal')
def seal(ctx,key):
    row=volume(ctx,key,'prepared')
    ctx.db.execute(
        '''UPDATE film_volume SET keeper=?,sealed=?,hold_until=coalesce(?,hold_until) WHERE id=?''',
        (clerk(ctx),ctx.now,ctx.data.get('hold_until'),key))
    change(ctx,row,'seal','sealed',ctx.data.get('memo'))
    return detail(ctx,key)
