"""营业表式的传阅、定期送达和收件回执。"""

from datetime import datetime, timedelta
import json

from infrastructure.runtime import BusinessError, Request, encode
from infrastructure.transport import get, post
from services.work import records, documents, calendar
from . import editions, publisher


def normalize(recipients):
    results = {}
    for row in recipients:
        if isinstance(row,str):
            row = {'recipient':row}
        name = row['recipient']
        desk = row.get('desk','')
        results[name] = {'recipient':name,'desk':desk}
    return list(results.values())


def group(ctx, key):
    address = ctx.one(
        'SELECT * FROM form_address WHERE id=? AND store_id=?',(key,ctx.store_id),
        missing='尚未登记此收件组')
    address['recipients'] = json.loads(address['recipients'])
    return address


@post('/forms/groups')
def define(ctx):
    title,people = ctx.fields('name','recipients')
    current = ctx.one(
        'SELECT id FROM form_address WHERE store_id=? AND name=?',(ctx.store_id,title))
    key = current['id'] if current else ctx.serial('FLD')
    ctx.db.execute(
        '''INSERT OR REPLACE INTO form_address VALUES(?,?,?,?,?,?,?,?)''',
        (key,ctx.store_id,title,editions.compiler(ctx),ctx.now,encode(normalize(people)),
         ctx.data.get('description'),int(ctx.data.get('active',True))))
    return group(ctx,key)


@get('/forms/groups')
def contacts(ctx):
    names = ctx.rows(
        'SELECT * FROM form_address WHERE store_id=? ORDER BY name',(ctx.store_id,))
    for line in names:
        line['recipients'] = json.loads(line['recipients'])
        line['size'] = len(line['recipients'])
        line['schedules'] = ctx.value(
            '''SELECT count(*) FROM form_circulation AS c JOIN work_schedule AS w ON w.id=c.id
               WHERE c.folder=? AND w.active=1''',(line['id'],))
    return {'items':names,'total':len(names)}


def assignment(ctx, regular=False):
    data = ctx.data
    recipients = list(data.get('recipients') or [])
    if data.get('group'):
        folder = group(ctx,data['group'])
        if not folder['active']:
            raise BusinessError('收件组已停用')
        recipients.extend(folder['recipients'])
    if not recipients:
        raise BusinessError('请选择收件人')
    params = {
        'values':data.get('values') or {},'format':data.get('format','xlsx'),
        'recipients':normalize(recipients),'operator':editions.compiler(ctx),
        'reply_hours':data.get('reply_hours'),'group':data.get('group')
    }
    if data.get('issue') and not regular:
        document = editions.header(ctx,data['issue'])
        if document['state']!='approved':
            raise BusinessError('本期尚未签发或已被替换')
        params['issue'] = document['id']
    else:
        document = editions.resolve(ctx,data,True)
        for name in ('template','definition','revision'):
            if document.get(name):
                params[name] = document[name]
        if not params.get('template') and not params.get('definition'):
            raise BusinessError('自编表式请登记后再发行')
    params['subject'] = data.get('subject') or document['title']
    return params


@post('/forms/send')
def send(ctx):
    params = assignment(ctx)
    card = {
        'title':params['subject'],'kind':'form_report','params':params,
        'operator':params['operator'],'output_name':params['subject'],'source':'publisher',
        'note':ctx.data.get('memo'),'due_at':ctx.data.get('due_at'),
        'priority':ctx.data.get('priority')
    }
    return records.add(ctx,card)


@post('/forms/subscriptions')
def subscribe(ctx):
    params = assignment(ctx,True)
    params['values'] = params['values'] or {'range':'yesterday'}
    task = {
        **ctx.data.get('calendar',{}),'kind':'form_report','title':params['subject'],
        'params':params,'operator':params['operator']
    }
    request = Request(ctx.site,ctx.store_id,task,ctx.db)
    schedule = calendar.create(request)
    ctx.after_commit.extend(request.after_commit)
    ctx.db.execute(
        '''INSERT INTO form_circulation(id,store_id,folder,book,definition,revision,template,
           creator,prepared,title,parameters,recipients,format) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)''',
        (schedule['id'],ctx.store_id,params.get('group'),ctx.data.get('department'),
         params.get('definition'),params.get('revision'),params.get('template'),
         params['operator'],ctx.now,params['subject'],encode(params['values']),
         encode(params['recipients']),params['format']))
    return schedule


@get('/forms/subscriptions')
def subscriptions(ctx):
    query = '''SELECT c.*,s.active,s.next_tick,s.last_tick,s.last_task,s.issued,s.first_at,s.repeat_mode,
               s.catch_up,s.zone FROM form_circulation c JOIN work_schedule s ON c.id=s.id
                  WHERE c.store_id=?'''
    params = [ctx.store_id]
    for key in ('folder','book','definition','template','creator','format'):
        if ctx.data.get(key):
            query += ' AND c.'+key+'=?'
            params.append(ctx.data[key])
    if ctx.data.get('active') is not None:
        query += ' AND s.active=?'
        params.append(int(ctx.data['active']))

    def unpack(item):
        item['parameters'] = json.loads(item['parameters'])
        item['recipients'] = json.loads(item['recipients'])
        return item
    return ctx.page(query,params,order='s.active DESC,s.next_tick,c.id',convert=unpack)


def render(ctx):
    if ctx.data.get('issue'):
        book = editions.manuscript(ctx,ctx.data['issue'])
    else:
        book = editions.issue_data(ctx,ctx.data,True)[3]
    fmt = ctx.data.get('format','xlsx')
    if fmt not in ('xlsx','html','csv'):
        raise BusinessError('请选择收件方使用的文件格式')
    proof = publisher.produce(book)
    parts = [{
        'sheet':part['name'],'currency':part['currency'],'caption':part['caption'],
        'description':part['subtitle'],'count':part['count'],'marked':part['marked']
    } for part in proof['sheets']]
    return documents.Sheet([
        ('sheet','工作表'),('currency','币别'),('caption','附注'),
        ('description','说明'),('count','行数'),('marked','重点')
    ],parts,{
        'period':book['period'],'count':proof['count'],'pages':proof['pages'],'title':book['title'],
        'publisher':book['publisher'],'recipient_count':len(ctx.data.get('recipients',[]))
    },publisher.produce(book,fmt),fmt)


def deliver(ctx, task, content):
    params = task['params']
    recipients = params.get('recipients') or []
    due = None
    if params.get('reply_hours'):
        due = (datetime.fromisoformat(ctx.now)+timedelta(
            hours=float(params['reply_hours']))).isoformat(timespec='seconds')
    for row in recipients:
        ctx.db.execute(
            '''INSERT INTO form_delivery(id,store_id,document,task,schedule,issue,recipient,desk,
               sender,dispatched,subject,period,due_at,state) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,'new')''',
            (ctx.serial('FDB'),ctx.store_id,content['document_id'],task['id'],task.get('schedule'),
             params.get('issue'),row['recipient'],row['desk'],task['operator'],ctx.now,
             params['subject'],content['period'],due))


def envelope(ctx, key):
    letter = ctx.one(
        'SELECT * FROM form_delivery WHERE store_id=? AND id=?',(ctx.store_id,key),
        missing='未找到传阅单')
    letter['attachment'] = documents.header(ctx,letter['document'])
    return letter


def conditions(ctx):
    where = ' WHERE d.store_id=?'
    params = [ctx.store_id]
    for key in ('subject','recipient','desk','sender','document','issue','schedule','task','state'):
        if ctx.data.get(key):
            where += ' AND d.'+key+'=?'
            params.append(ctx.data[key])
    if ctx.data.get('pending'):
        where += ' AND d.closed IS NULL'
    if ctx.data.get('overdue'):
        where += ' AND d.closed IS NULL AND julianday(d.due_at)<julianday(?)'
        params.append(ctx.now)
    return where,params


@get('/forms/deliveries')
def inbox(ctx):
    where,params = conditions(ctx)
    return ctx.page(
        '''SELECT d.*,r.version,r.format,r.bytes,r.rows FROM form_delivery d
              JOIN work_document r ON r.id=d.document'''+where,params,
        order='d.dispatched DESC,d.id DESC')


@get('/forms/delivery-summary')
def summary(ctx):
    where,params = conditions(ctx)
    field = ctx.data.get('group','recipient')
    if field not in ('recipient','desk','sender','subject','period','schedule','document'):
        raise BusinessError('请选择按人、岗位、主题、期间或文件查阅')
    rows = ctx.rows(
        '''SELECT d.'''+field+''' AS name,count(*) AS sent,
               sum(d.first_read IS NOT NULL) AS opened,sum(d.state='signed') AS signed,
               sum(d.state='returned') AS returned,sum(d.closed IS NULL) AS pending,
               sum(CASE WHEN d.closed IS NULL AND julianday(d.due_at)<julianday(?) THEN 1 ELSE 0 END)
                  AS overdue,
               round(avg((julianday(d.closed)-julianday(d.dispatched))*1440),1) AS avg_minutes
            FROM form_delivery d'''+where+' GROUP BY d.'+field+' ORDER BY name',[ctx.now,*params])
    totals = {k:sum(row[k] for row in rows) for k in (
        'sent','opened','signed','returned','pending','overdue')}
    return {'rows':rows,'totals':totals,'as_of':ctx.now}


@get('/forms/deliveries/<key>')
def read(ctx, key):
    return envelope(ctx,key)


@post('/forms/deliveries/<key>/open')
def open_mail(ctx, key):
    ctx.db.execute(
        """UPDATE form_delivery SET first_read=?,state='seen' WHERE id=? AND state='new'""",
        (ctx.now,key))
    info = envelope(ctx,key)
    info['attachment'] = documents.download(ctx,info['document'])
    return info


@post('/forms/deliveries/<key>/reply')
def answer(ctx, key):
    action, = ctx.fields('action')
    letter = envelope(ctx,key)
    if letter['closed']:
        raise BusinessError('此收件单已经签回')
    if action not in ('sign','return'):
        raise BusinessError('请签收或退回文件')
    if action=='return':
        ctx.fields('memo')
    state = 'signed' if action=='sign' else 'returned'
    ctx.db.execute(
        '''UPDATE form_delivery SET state=?,handled_by=?,first_read=coalesce(first_read,?),
           closed=?,answer=? WHERE id=?''',
        (state,ctx.data.get('operator',letter['recipient']),ctx.now,ctx.now,ctx.data.get('memo'),key))
    return envelope(ctx,key)


@post('/forms/deliveries/<key>/remind')
def remind(ctx, key):
    letter = envelope(ctx,key)
    if letter['closed']:
        raise BusinessError('已签回的单据无需催办')
    ctx.db.execute(
        'UPDATE form_delivery SET reminded=reminded+1,reminder=? WHERE id=?',(ctx.now,key))
    return envelope(ctx,key)


@post('/forms/deliveries/<key>/forward')
def forward(ctx, key):
    recipient, = ctx.fields('recipient')
    letter = envelope(ctx,key)
    new = ctx.serial('FDB')
    ctx.db.execute(
        '''INSERT INTO form_delivery(id,store_id,document,task,schedule,issue,recipient,desk,
           sender,dispatched,subject,period,due_at,state,forwarded)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,'new',?)''',
        (new,ctx.store_id,letter['document'],letter['task'],letter['schedule'],letter['issue'],
         recipient,ctx.data.get('desk'),ctx.data.get('operator',letter['recipient']),ctx.now,
         letter['subject'],letter['period'],ctx.data.get('due_at',letter['due_at']),key))
    return envelope(ctx,new)
