"""校样、会签和分栏比对。"""

from collections import Counter

from infrastructure.runtime import BusinessError, encode
from infrastructure.transport import get, post
from . import editions, publisher


def worksheet(book, code):
    if not code:
        return book['sheets'][0]
    for page in book['sheets']:
        if page['code']==code or page['name']==code:
            return page
    raise BusinessError('未找到指定的工作表')


def select_cell(sheet, position, field):
    title, prior = sheet['name'],None
    if position:
        if not 1<=int(position)<=len(sheet['lines']):
            raise BusinessError('批注行号超出印张范围')
        line = sheet['lines'][int(position)-1]
        title += ' / '+(line['title'] or '第 %s 行'%position)
        if field:
            column = next((c for c in sheet['columns'] if c['key']==field),None)
            if not column:
                raise BusinessError('此栏未在报表中列印')
            title += ' / '+column['label']
            prior = line['data'].get(field)
    return title,prior


@get('/forms/issues/<key>/proof')
def proof(ctx, key):
    page = publisher.produce(editions.manuscript(ctx,key))
    if not ctx.data.get('sheet'):
        return page
    sheet = worksheet(page,ctx.data['sheet'])
    lines = sheet.pop('lines')
    flag = ctx.data.get('kind')
    if flag:
        lines = [r for r in lines if r['kind']==flag]
    if ctx.data.get('attention'):
        lines = [r for r in lines if r['marked'] or r['flags']]
    if ctx.data.get('q'):
        text = str(ctx.data['q']).lower()
        lines = [r for r in lines if any(text in str(v).lower() for v in r['data'].values())]
    number = int(ctx.data.get('page',1))
    size = int(ctx.data.get('limit',60))
    return {**sheet,'page':number,'total':len(lines),'items':lines[(number-1)*size:number*size]}


def discussion(ctx, key):
    base = ctx.one(
        'SELECT * FROM form_question WHERE id=?',(key,),missing='批注记录未找到')
    base['thread'] = ctx.rows(
        'SELECT * FROM form_answer WHERE question=? ORDER BY seq',(key,))
    return base


@post('/forms/issues/<key>/questions')
def question(ctx, key):
    subject, = ctx.fields('subject')
    request = ctx.serial('FQQ')
    sheet = ctx.data.get('sheet')
    position = ctx.data.get('position')
    field = ctx.data.get('field')
    title = editions.header(ctx,key)['title']
    prior = None
    if sheet:
        doc = publisher.produce(editions.manuscript(ctx,key))
        page = worksheet(doc,sheet)
        title,prior = select_cell(page,position,field)
        sheet = page['code']
    ctx.db.execute(
        '''INSERT INTO form_question(id,issue,sheet,position,field,caption,prior,subject,
           raised_by,raised_at,state) VALUES(?,?,?,?,?,?,?,?,?,?,'pending')''',
        (request,key,sheet,position,field,title,encode(prior),subject,editions.compiler(ctx),ctx.now))
    return discussion(ctx,request)


@get('/forms/questions')
def inbox(ctx):
    query = '''SELECT q.*,i.title,i.prepared,i.period_from,i.period_to
               FROM form_question q JOIN form_issue i ON i.id=q.issue WHERE i.store_id=?'''
    args = [ctx.store_id]
    for col in ('issue','sheet','raised_by','state','answered_by'):
        if ctx.data.get(col):
            query += ' AND q.'+col+'=?'
            args.append(ctx.data[col])
    if ctx.data.get('editor'):
        query += ' AND i.prepared=?'
        args.append(ctx.data['editor'])
    return ctx.page(query,args,order='q.raised_at DESC,q.id DESC')


@get('/forms/questions/<request>')
def detail(ctx, request):
    return discussion(ctx,request)


@post('/forms/questions/<request>/reply')
def reply(ctx, request):
    answer, = ctx.fields('answer')
    previous = discussion(ctx,request)
    action = ctx.data.get('action','reply')
    if action=='resolve':
        state = 'resolved'
    elif action=='reopen':
        state = 'pending'
    elif editions.compiler(ctx)==previous['raised_by']:
        state = 'pending'
    else:
        state = 'answered'
    author = editions.compiler(ctx)
    ctx.db.execute(
        'INSERT INTO form_answer(question,author,happened,response,state) VALUES(?,?,?,?,?)',
        (request,author,ctx.now,answer,state))
    ctx.db.execute(
        'UPDATE form_question SET state=?,answered_by=?,answered_at=?,answer=? WHERE id=?',
        (state,author,ctx.now,answer,request))
    return discussion(ctx,request)


def identify(sheet, keys):
    result = {}
    for row in sheet['lines']:
        if row['kind']!='detail':
            continue
        record = row['data']
        key = tuple(record.get(k) for k in keys)
        result[key] = row
    return result


def diff(left, right, fields):
    changes = []
    for field in fields:
        before = left.get(field)
        after = right.get(field)
        if before==after:
            continue
        cell = {'key':field,'before':before,'after':after}
        if isinstance(after,(int,float)) and isinstance(before,(int,float)):
            cell['delta'] = after-before
        changes.append(cell)
    return changes


def column_names(sheet):
    return {col['key']:col['label'] for col in sheet['columns']}


def deltas(old, new, data):
    a,b = column_names(old),column_names(new)
    keys = data.get('keys') or [next(iter(b))]
    fields = data.get('fields') or [k for k in dict.fromkeys([*a,*b]) if k not in keys]
    before,after = identify(old,keys),identify(new,keys)
    changes = []
    tally = Counter()
    for coordinate in dict.fromkeys([*after,*before]):
        src = before.get(coordinate)
        dest = after.get(coordinate)
        details = diff(src['data'] if src else {},dest['data'] if dest else {},fields)
        if not src:
            kind = 'new'
        elif not dest:
            kind = 'removed'
        elif details:
            kind = 'amended'
        else:
            tally['unchanged'] += 1
            continue
        tally[kind] += 1
        changes.append({
            'keys':dict(zip(keys,coordinate)),'kind':kind,'cells':details,
            'left':src['sequence'] if src else None,'right':dest['sequence'] if dest else None
        })
    return {
        'sheet':new['code'],'name':new['name'],'currency':new['currency'],
        'headings':{**a,**b},'keys':keys,'changes':changes,'counts':dict(tally),
        'totals':diff(old['totals'],new['totals'],fields)
    }


@post('/forms/issues/compare')
def compare(ctx):
    first,last = ctx.fields('before','after')
    a = publisher.produce(editions.manuscript(ctx,first))
    b = publisher.produce(editions.manuscript(ctx,last))
    pages = []
    for item in ctx.data.get('matches') or [ctx.data]:
        source = worksheet(a,item.get('before_sheet') or item.get('sheet'))
        dest = worksheet(b,item.get('after_sheet') or item.get('sheet'))
        pages.append(deltas(source,dest,item))
    return {
        'before':editions.header(ctx,first),'after':editions.header(ctx,last),
        'sheets':pages,'count':sum(len(p['changes']) for p in pages)
    }
