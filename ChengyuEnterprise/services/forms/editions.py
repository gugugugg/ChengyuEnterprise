"""营运表式、定稿单和审批簿。"""

from base64 import b64encode
from contextlib import closing
import json
from zlib import compress, decompress

from infrastructure.runtime import BusinessError, encode, install, open_database
from infrastructure.transport import get, post
from services.reporting import period
from . import layouts, publisher


def setup(site):
    with closing(open_database(site.master)) as db:
        install(db,'forms.sql')


def compiler(ctx):
    return ctx.data.get('operator') or '统计员'


def definition(ctx, key, revision=None, published=False):
    query = 'SELECT * FROM form_definition WHERE ref=? AND store_id=?'
    args = [key,ctx.store_id]
    if revision:
        query += ' AND revision=?'
        args.append(int(revision))
    if published:
        query += " AND state IN ('published','superseded')"
    item = ctx.one(query+' ORDER BY revision DESC LIMIT 1',args,missing='未找到此表式的指定版本')
    item['layout'] = json.loads(item['layout'])
    return item


def resolve(ctx, data, final=False):
    if data.get('definition'):
        doc = definition(ctx,data['definition'],data.get('revision'),published=final)
        return {**doc['layout'],'definition':doc['ref'],'revision':doc['revision']}
    return layouts.input_data(data.get('form') or {'template':data.get('template')})


def issue_data(ctx, data, final=False):
    form = resolve(ctx,data,final)
    args = {**form.get('settings',{}),**data.get('values',{})}
    args.setdefault('editor',data.get('operator') or compiler(ctx))
    span = period.selection(ctx,args)
    return form,args,span,layouts.generate(ctx,form,args)


@get('/forms/definitions')
def book(ctx):
    query = '''SELECT ref,revision,title,department,editor,created_at,note,state,
               authorized,approved_at,response FROM form_definition f WHERE store_id=?'''
    params = [ctx.store_id]
    for key in ('department','editor','state'):
        if ctx.data.get(key):
            query += ' AND '+key+'=?'
            params.append(ctx.data[key])
    if ctx.data.get('current'):
        query += ' AND revision=(SELECT max(revision) FROM form_definition WHERE ref=f.ref)'
    if ctx.data.get('q'):
        query += ' AND (title LIKE ? OR ref LIKE ?)'
        params.extend(['%'+ctx.data['q']+'%']*2)
    return ctx.page(query,params,order='created_at DESC,ref DESC,revision DESC')


@get('/forms/definitions/<key>')
def design(ctx, key):
    item = definition(ctx,key,ctx.data.get('revision'))
    item['editions'] = ctx.rows(
        '''SELECT revision,name.title,editor,created_at,note,state,authorized,approved_at,response
           FROM form_definition name WHERE ref=? ORDER BY revision DESC''',(key,))
    return item


def write(ctx, key, revision, form):
    parsed = layouts.input_data(form)
    ctx.db.execute(
        '''INSERT INTO form_definition(ref,revision,store_id,title,department,editor,
           created_at,layout,note,state) VALUES(?,?,?,?,?,?,?,?,?,'draft')''',
        (key,revision,ctx.store_id,parsed['title'],parsed.get('department') or '营运部',
         compiler(ctx),ctx.now,encode(parsed),ctx.data.get('note')))
    return definition(ctx,key,revision)


@post('/forms/definitions')
def register(ctx):
    form, = ctx.fields('form')
    return write(ctx,ctx.serial('FRM'),1,form)


@post('/forms/definitions/<key>/revise')
def revise(ctx, key):
    source = definition(ctx,key,ctx.data.get('revision'))
    new = definition(ctx,key)['revision']+1
    altered = dict(source['layout'])
    altered.update(ctx.data.get('form',{}))
    return write(ctx,key,new,altered)


@post('/forms/definitions/<key>/review')
def accept(ctx, key):
    revision,decision = ctx.fields('revision','decision')
    draft = definition(ctx,key,revision)
    if draft['state']!='draft':
        raise BusinessError('此版表式已审结')
    if decision=='approve':
        state = 'published'
        ctx.db.execute(
            """UPDATE form_definition SET state='superseded'
               WHERE ref=? AND state='published'""",(key,))
    elif decision=='return':
        state = 'returned'
    else:
        raise BusinessError('请选择签发或退回')
    ctx.db.execute(
        '''UPDATE form_definition SET state=?,authorized=?,approved_at=?,response=?
           WHERE ref=? AND revision=?''',
        (state,compiler(ctx),ctx.now,ctx.data.get('memo'),key,revision))
    return definition(ctx,key,revision)


def manuscript(ctx, key):
    blob = ctx.value('SELECT data FROM form_issue WHERE id=? AND store_id=?',(key,ctx.store_id))
    if not blob:
        raise BusinessError('定稿单不存在')
    return json.loads(decompress(blob))


def original(ctx, data):
    if data.get('issue'):
        return manuscript(ctx,data['issue'])
    return issue_data(ctx,data)[3]


def attachment(doc, fmt):
    if fmt=='preview':
        return publisher.produce(doc)
    raw = publisher.produce(doc,fmt)
    return {
        'filename':doc['title']+' '+doc['period']+'.'+fmt,'format':fmt,
        'type':publisher.TYPES[fmt],'size':len(raw),'content':b64encode(raw).decode('ascii')
    }


@post('/forms/preview')
def preview(ctx):
    return publisher.produce(original(ctx,ctx.data))


@post('/forms/export')
def export(ctx):
    return attachment(original(ctx,ctx.data),ctx.data.get('format','xlsx'))


ISSUE_HEAD = '''id,store_id,title,template,definition,revision,period_from,period_to,
                parameters,prepared,compiled,based_on,pages,row_count,foreword,state,
                reviewed,decided,decision'''


def header(ctx, key):
    entry = ctx.one(
        'SELECT '+ISSUE_HEAD+' FROM form_issue WHERE id=? AND store_id=?',
        (key,ctx.store_id),missing='没有此份定稿单')
    entry['parameters'] = json.loads(entry['parameters'])
    return entry


@get('/forms/issues')
def issues(ctx):
    sql = 'SELECT '+ISSUE_HEAD+' FROM form_issue WHERE store_id=?'
    args = [ctx.store_id]
    for field in ('prepared','state','template','definition','based_on'):
        if ctx.data.get(field):
            sql += ' AND '+field+'=?'
            args.append(ctx.data[field])
    if ctx.data.get('month'):
        sql += ' AND substr(period_from,1,7)=?'
        args.append(ctx.data['month'])
    if ctx.data.get('q'):
        sql += ' AND (title LIKE ? OR id LIKE ?)'
        args.extend(['%'+ctx.data['q']+'%']*2)
    return ctx.page(sql,args,order='compiled DESC,id DESC')


@get('/forms/issues/<key>')
def issue(ctx, key):
    doc = header(ctx,key)
    doc['successors'] = ctx.rows(
        'SELECT id,prepared,compiled,state,foreword FROM form_issue WHERE based_on=? ORDER BY id',
        (key,))
    doc['questions'] = ctx.rows(
        'SELECT * FROM form_question WHERE issue=? ORDER BY raised_at,id',(key,))
    doc['delivery'] = ctx.rows(
        '''SELECT id,recipient,desk,subject,dispatched,closed,state,answer
             FROM form_delivery WHERE issue=? ORDER BY dispatched DESC,id''',(key,))
    return doc


def store(ctx, form, options, interval, document, parent=None):
    code = ctx.serial('PUB')
    proof = publisher.produce(document)
    ctx.db.execute(
        '''INSERT INTO form_issue(id,store_id,title,template,definition,revision,period_from,
           period_to,parameters,prepared,compiled,based_on,pages,row_count,foreword,state,data)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,'review',?)''',
        (code,ctx.store_id,document['title'],form.get('template'),form.get('definition'),form.get('revision'),
         interval.start,interval.end,encode(options),compiler(ctx),ctx.now,parent,proof['pages'],proof['count'],
         ctx.data.get('memo'),compress(encode(document).encode('utf-8'))))
    return issue(ctx,code)


@post('/forms/issues')
def compile_issue(ctx):
    return store(ctx,*issue_data(ctx,ctx.data,True))


@post('/forms/issues/<key>/reissue')
def remake(ctx, key):
    prior = header(ctx,key)
    if prior['definition']:
        form = definition(ctx,prior['definition'],prior['revision'])['layout']
        form.update(definition=prior['definition'],revision=prior['revision'])
    else:
        old = manuscript(ctx,key)
        form = {'title':old['title'],'template':prior['template']}
        if not form['template']:
            raise BusinessError('自选报表请先登记表式后再办补刊')
    changes = ctx.data.get('form')
    if changes:
        form.update(changes)
    options = {**prior['parameters'],**ctx.data.get('values',{})}
    options['editor'] = compiler(ctx)
    span = period.selection(ctx,options)
    return store(ctx,form,options,span,layouts.generate(ctx,form,options),key)


@post('/forms/issues/<key>/review')
def review(ctx, key):
    decision, = ctx.fields('decision')
    draft = header(ctx,key)
    if draft['state']!='review':
        raise BusinessError('定稿单已办结')
    if decision=='approve':
        state = 'approved'
        if draft['based_on']:
            ctx.db.execute(
                "UPDATE form_issue SET state='replaced' WHERE id=? AND state='approved'",
                (draft['based_on'],))
    elif decision=='return':
        state = 'returned'
    else:
        raise BusinessError('请选择签发或退回')
    ctx.db.execute(
        '''UPDATE form_issue SET state=?,reviewed=?,decided=?,decision=? WHERE id=?''',
        (state,compiler(ctx),ctx.now,ctx.data.get('memo'),key))
    return issue(ctx,key)
