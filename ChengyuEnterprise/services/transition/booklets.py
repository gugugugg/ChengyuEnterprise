"""门店交接单、勘误和递送。"""

from datetime import date
import json

from infrastructure.regional import office
from infrastructure.runtime import BusinessError, encode
from infrastructure.transport import get, post
from services.transition.exchange import FieldBook
from services.transition.extraction import Listing, section


def clerk(ctx):
    return ctx.data.get('operator','交接处')


def note(ctx,booklet,kind,line=None,description='',original=None,amended=None):
    ctx.db.execute(
        '''INSERT INTO transfer_log(booklet,kind,line_no,clerk,occurred_at,description,original,amended)
           VALUES(?,?,?,?,?,?,?,?)''',
        (booklet,kind,line,clerk(ctx),ctx.now,description,
         encode(original) if original else None,encode(amended) if amended else None))


def read(ctx,key):
    row=ctx.one(
        'SELECT * FROM transfer_booklet WHERE id=? AND store_id=?',
        (key,ctx.store_id),missing='本店没有此移交簿')
    row['criteria']=json.loads(row['criteria'])
    return row


def phase(row,*allowed):
    if row['status'] not in allowed:
        raise BusinessError('请核对交接单的办理进度')


def source(ctx):
    data=ctx.data
    day=date.fromisoformat(data.get('as_of',ctx.today)).isoformat()
    if data.get('profile'):
        sheet=FieldBook(ctx,data['profile'])
        family=sheet.sheet.family
        rows=sheet.decode(data['data'])
        origin=data.get('source',sheet.key)
    else:
        family,=ctx.fields('family')
        if data.get('items'):
            rows=((row,row) for row in data['items'])
            origin=data.get('source','manual')
        else:
            selection=Listing(ctx,family,data.get('criteria') or {},day)
            rows=((row,None) for row in selection.generate())
            origin='chain'
    return family,day,origin,rows


@post('/register/booklets')
def collect(ctx):
    family,day,origin,rows=source(ctx)
    part_rows=int(ctx.data.get('part_rows',500))
    if part_rows<1:
        raise BusinessError('请填写每卷张数')
    key=ctx.serial('RJ')
    kind=section(family)
    title=ctx.data.get('title') or '%s %s资料移交'%(day,kind.title)
    ctx.db.execute(
        '''INSERT INTO transfer_booklet(id,store_id,source,family,title,as_of,label,criteria,file_name,
           status,collector,collected_at,expected,part_rows,notes) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
        (key,ctx.store_id,origin,family,title,day,ctx.data.get('label'),encode(ctx.data.get('criteria',{})),
         ctx.data.get('file_name'),'draft',clerk(ctx),ctx.now,0,part_rows,ctx.data.get('notes')))
    ctx.db.executemany(
        'INSERT INTO transfer_row VALUES(?,?,?,?,?,?)',
        ((key,n,row.get(kind.number),row.get('name'),encode(row),encode(sheet) if sheet else None)
         for n,(row,sheet) in enumerate(rows,1)))
    count=ctx.value('SELECT count(*) FROM transfer_row WHERE booklet=?',(key,))
    ctx.db.execute('UPDATE transfer_booklet SET expected=? WHERE id=?',(count,key))
    note(ctx,key,'collect',description='登记%d行'%count)
    return read(ctx,key)


@get('/register/booklets')
def list_books(ctx):
    query='SELECT * FROM transfer_booklet WHERE store_id=?'
    args=[ctx.store_id]
    for name in ('family','source','status','label'):
        if ctx.data.get(name):
            query+=' AND '+name+'=?'
            args.append(ctx.data[name])
    if ctx.data.get('q'):
        key='%'+ctx.data['q']+'%'
        query+=' AND (title LIKE ? OR id LIKE ?)'
        args.extend([key,key])
    return ctx.page(query,args,order='collected_at DESC,id DESC')


@get('/register/booklets/<key>')
def detail(ctx,key):
    row=read(ctx,key)
    row['parts']=ctx.rows('SELECT * FROM transfer_packet WHERE booklet=? ORDER BY part_no',(key,))
    row['history']=ctx.rows('SELECT * FROM transfer_log WHERE booklet=? ORDER BY seq',(key,))
    if row['status'] not in ('draft','void') and ctx.site.office:
        row['central']=office(ctx,'register/booklet',id=key)
    return row


def expand(row):
    for field in ('body','source_sheet'):
        if row.get(field):
            row[field]=json.loads(row[field])
    return row


@get('/register/booklets/<key>/rows')
def lines(ctx,key):
    read(ctx,key)
    sql='SELECT * FROM transfer_row WHERE booklet=?'
    args=[key]
    if ctx.data.get('q'):
        term='%'+ctx.data['q']+'%'
        sql+=' AND (title LIKE ? OR source_no LIKE ?)'
        args.extend([term,term])
    if ctx.data.get('line'):
        sql+=' AND line_no=?'
        args.append(ctx.data['line'])
    return ctx.page(sql,args,order='line_no',convert=expand)


@post('/register/booklets/<key>/correct')
def correct(ctx,key):
    sheet=read(ctx,key)
    phase(sheet,'draft')
    line,fields,explanation=ctx.fields('line','fields','memo')
    raw=ctx.one('SELECT * FROM transfer_row WHERE booklet=? AND line_no=?',(key,line),missing='移交行不存在')
    before=json.loads(raw['body'])
    after={**before,**fields}
    number=section(sheet['family']).number
    ctx.db.execute(
        'UPDATE transfer_row SET source_no=?,title=?,body=? WHERE booklet=? AND line_no=?',
        (after.get(number),after.get('name'),encode(after),key,line))
    note(ctx,key,'amend',line,explanation,before,after)
    return after


def open_book(ctx,row):
    info={k:row[k] for k in ('id','source','family','title','as_of','label','notes')}
    return office(ctx,'register/open',**info,planned=row['expected'],operator=row['collector'])


@post('/register/booklets/<key>/seal')
def seal(ctx,key):
    row=read(ctx,key)
    phase(row,'draft')
    count=row['expected']
    size=row['part_rows']
    ctx.db.executemany(
        '''INSERT INTO transfer_packet(booklet,part_no,begin_line,end_line,received)
           VALUES(?,?,?,?,0)''',((key,n,offset+1,min(offset+size,count))
                                 for n,offset in enumerate(range(0,count,size),1)))
    open_book(ctx,row)
    ctx.db.execute("UPDATE transfer_booklet SET status='sealed',sealed_at=? WHERE id=?",(ctx.now,key))
    note(ctx,key,'seal',description=row['title'])
    return detail(ctx,key)


def transmit(ctx,key,packet):
    selected=ctx.rows(
        '''SELECT body FROM transfer_row WHERE booklet=? AND line_no BETWEEN ? AND ?
           ORDER BY line_no''',(key,packet['begin_line'],packet['end_line']))
    info=office(ctx,'register/part',id=key,part_no=packet['part_no'],first_line=packet['begin_line'],
                rows=[json.loads(r['body']) for r in selected])
    ctx.db.execute(
        '''UPDATE transfer_packet SET received=?,updated_at=? WHERE booklet=? AND part_no=?''',
        (info['accepted'],info['received_at'],key,packet['part_no']))
    return info


@post('/register/booklets/<key>/deliver')
def deliver(ctx,key):
    row=read(ctx,key)
    phase(row,'draft','sealed','delivering')
    if row['status']=='draft':
        seal(ctx,key)
    packets=ctx.rows('SELECT * FROM transfer_packet WHERE booklet=? ORDER BY part_no',(key,))
    numbers=ctx.data.get('parts')
    sent=0
    for packet in packets:
        if numbers is not None and packet['part_no'] not in numbers:
            continue
        if packet['received'] and not ctx.data.get('repeat'):
            continue
        receipt=transmit(ctx,key,packet)
        sent+=receipt['accepted']
    left=ctx.value('SELECT count(*) FROM transfer_packet WHERE booklet=? AND received=0',(key,))
    submitted=None
    state='delivering'
    if not left and not ctx.data.get('hold'):
        report=office(ctx,'register/submit',id=key)
        submitted=report['submitted_at']
        state='checking'
    ctx.db.execute('UPDATE transfer_booklet SET status=?,submitted_at=? WHERE id=?',(state,submitted,key))
    note(ctx,key,'deliver',description='递送%d行，尚未接收%d卷'%(sent,left))
    return detail(ctx,key)


@post('/register/booklets/<key>/withdraw')
def withdraw(ctx,key):
    row=read(ctx,key)
    phase(row,'draft','sealed','delivering','checking')
    reason,=ctx.fields('reason')
    if row['status']!='draft':
        office(ctx,'register/withdraw',id=key,reason=reason)
    ctx.db.execute("UPDATE transfer_booklet SET status='void' WHERE id=?",(key,))
    note(ctx,key,'withdraw',description=reason)
    return detail(ctx,key)


@post('/register/booklets/<key>/issue')
def publish(ctx,key):
    row=read(ctx,key)
    phase(row,'checking','issued')
    result=office(ctx,'register/issue',id=key,memo=ctx.data.get('memo') or row['title'],operator=clerk(ctx))
    ctx.db.execute(
        """UPDATE transfer_booklet SET status='issued',confirmed_at=?,confirmed_by=? WHERE id=?""",
        (result['confirmed_at'],result['confirmed_by'],key))
    note(ctx,key,'issue',description=result['title'])
    return detail(ctx,key)
