"""纸面页、底片索引和放大件。"""

from contextlib import contextmanager

from foundation import folio
from infrastructure.runtime import BusinessError
from infrastructure.transport import get,post
from . import exposure,shelf


TITLES={
    'predicted':'题签','parent':'原业务号','reference':'卷内编号','client':'会员或顾客',
    'operator':'经办人','day':'营业日','subject':'事由','shift':'班次'
}
SOURCE_COLUMNS='''
    s.volume,s.serial,s.kind,s.reference,s.parent,s.day,s.occurred,s.operator,s.title,
    s.client,s.shift,s.status,s.currency,s.amount,s.tax,s.qty_milli,s.marks,s.subject,
    o.row_count,o.leaf,o.span,o.address,o.length,o.caption
'''


def selection(ctx):
    clauses=[]
    values=[]
    for field in ('kind','reference','day','shift','parent','serial','status','client'):
        if ctx.data.get(field):
            clauses.append('s.'+field+'=?')
            values.append(ctx.data[field])
    if ctx.data.get('author'):
        clauses.append('s.operator=?')
        values.append(ctx.data['author'])
    for name,op in [('from','>='),('to','<=')]:
        if ctx.data.get(name):
            clauses.append('s.day'+op+'?')
            values.append(ctx.data[name])
    if ctx.data.get('leaf'):
        clauses.append('o.leaf<=? AND o.leaf+o.span>?')
        values.extend([ctx.data['leaf']]*2)
    if ctx.data.get('mark'):
        clauses.append('s.marks LIKE ?')
        values.append('%"'+ctx.data['mark']+'"%')
    if ctx.data.get('number'):
        clauses.append('(s.reference=? OR s.parent=? OR s.volume=?)')
        values.extend([ctx.data['number']]*3)
    if ctx.data.get('q'):
        query='%' + ctx.data['q'] + '%'
        fields=['s.reference','s.parent','s.client','s.subject','s.operator','s.shift','o.caption']
        clauses.append('('+' OR '.join(f+' LIKE ?' for f in fields)+')')
        values.extend([query]*len(fields))
    for field in ('sku','member','sale','account','tender','service','movement'):
        if ctx.data.get(field):
            clauses.append('''EXISTS (SELECT 1 FROM film_relation d WHERE d.volume=s.volume AND d.serial=s.serial
                            AND d.kind=? AND d.reference=?)''')
            values.extend([field,ctx.data[field]])
    return clauses,values


def matching(ctx,key=None):
    filters,values=selection(ctx)
    if key:
        filters.append('s.volume=?')
        values.append(key)
    else:
        filters.append("v.state IN ('sealed','shelved','out')")
        if not ctx.data.get('network') or ctx.data.get('branch'):
            filters.append('v.branch=?')
            values.append(ctx.data.get('branch') or ctx.store_id)
        if ctx.data.get('box'):
            filters.append('v.box=?')
            values.append(ctx.data['box'])
    sql='''SELECT '''+SOURCE_COLUMNS+''',v.label,v.branch,v.box,v.box_slot,v.template
           FROM film_source s JOIN film_volume v ON s.volume=v.id
           LEFT JOIN film_original o ON o.volume=s.volume AND o.serial=s.serial
           WHERE '''+' AND '.join(filters)
    return sql,values


@get('/films/<key>/documents')
def contents(ctx,key):
    sql,args=matching(ctx,key)
    return ctx.page(sql,args,order='s.serial',convert=shelf.convert_source)


@get('/film-search')
def search(ctx):
    sql,args=matching(ctx)
    page=ctx.page(sql,args,order='s.occurred DESC,v.sealed DESC,s.volume,s.serial',convert=shelf.convert_source)
    page['groups']=ctx.rows(
        'SELECT branch,kind,count(*) AS hits,count(DISTINCT volume) AS volumes FROM ('+sql+
        ') GROUP BY branch,kind ORDER BY branch,kind',args)
    return page


@get('/films/<key>/documents/<serial>')
def original(ctx,key,serial):
    raw=shelf.source(ctx,key,serial)
    reading=ctx.one('SELECT * FROM film_original WHERE volume=? AND serial=?',(key,serial))
    raw['links']=ctx.rows('SELECT kind,reference,position,label FROM film_relation WHERE volume=? AND serial=? ORDER BY kind,position',
                          (key,serial))
    raw['frames']=ctx.rows('SELECT * FROM film_segment WHERE volume=? AND serial=? ORDER BY frame',(key,serial))
    if reading:
        raw.update(exposure.extract(ctx,key,serial))
    return raw


@get('/films/<key>/pages')
def pages(ctx,key):
    sql='SELECT * FROM film_page WHERE volume=?'
    values=[key]
    if ctx.data.get('day'):
        sql+=' AND first_day<=? AND last_day>=?'
        values.extend([ctx.data['day']]*2)
    if ctx.data.get('continued'):
        sql+=' AND continued>0'
    if ctx.data.get('refund'):
        sql+=' AND refunded<>0'
    return ctx.page(sql,values,order='leaf')


def map_grid(ctx,key,leaf):
    roll=shelf.volume(ctx,key)
    form=folio.Format.sheet(**roll['format'])
    meta=ctx.one('SELECT * FROM film_page WHERE volume=? AND leaf=?',(key,leaf),missing='未找到缩印页')
    pieces=ctx.rows(
        '''SELECT p.*,s.reference,s.kind,s.title,s.amount,o.span,o.caption
           FROM film_segment p JOIN film_source s ON p.volume=s.volume AND p.serial=s.serial
           JOIN film_original o ON o.volume=p.volume AND o.serial=p.serial
           WHERE p.volume=? AND p.leaf=? ORDER BY p.frame''',(key,leaf))
    layout=dict(columns=form.columns,height=form.height,width=roll['line_width'],top=form.top,bottom=form.bottom)
    return dict(meta,layout=layout,items=pieces,currency=roll['currency'],title=roll['label'],total=roll['leaves'])


@get('/films/<key>/pages/<leaf>')
def full_size(ctx,key,leaf):
    chart=map_grid(ctx,key,leaf)
    slices={}
    for image in chart['items']:
        serial=image['serial']
        if serial not in slices:
            slices[serial]=exposure.extract(ctx,key,serial)['text']
        rows=slices[serial]
        first=image['start_line']-1
        last=first+image['line_count']
        prefix=['[承上  %s]'%image['reference']] if image['resume'] else []
        more=['[接下栏]'] if image['next'] else []
        image['text']=prefix+rows[first:last]+more
    return chart


@contextmanager
def machine(ctx,key,body=False):
    image=exposure.load(ctx,key,body)
    sheet=folio.Format(**image['note']['format'])
    try:
        cards=folio.read_index(image['directory'])
        with folio.Reader(cards,sheet) as viewer:
            yield image,viewer
    except folio.RegisterError as ex:
        raise BusinessError('阅卷机未能调阅，'+str(ex))


@get('/films/<key>/position')
def locate(ctx,key):
    leaf,column,row=ctx.fields('leaf','column','row')
    with machine(ctx,key) as (_,viewer):
        part=viewer.at(int(leaf),int(column),int(row))
        if part is None:
            return dict(empty=True)
        card=viewer.card(part['number'])
        return dict(empty=False,part=part,card=card.fields())


@get('/films/<key>/references')
def related(ctx,key):
    ref,=ctx.fields('reference')
    with machine(ctx,key) as (_,viewer):
        matches=[]
        for number in viewer.search(ref):
            card=viewer.card(number).fields()
            if card['reference']==ref:
                card['role']='self'
            elif card['parent']==ref:
                card['role']='dependent'
            matches.append(card)
        return dict(items=matches,reference=ref)


def project(image,slide):
    start=slide['address']
    fragment=image['body'][start:start+slide['length']]
    return fragment.decode(image['note']['encoding'],'replace').splitlines()


def numbers(ctx):
    serials,=ctx.fields('serials')
    if isinstance(serials,str):
        serials=serials.split(',')
    return [int(s) for s in serials]


@get('/films/<key>/project')
def side_by_side(ctx,key):
    with machine(ctx,key,True) as (image,viewer):
        selected=numbers(ctx)
        slides=viewer.spread(selected)
        records=[]
        for number,slide in zip(selected,slides):
            records.append(dict(requested=number,**slide,text=project(image,slide)))
        return dict(requests=selected,items=records,usage=viewer.meter(),label=image['note']['label'])


@get('/films/<key>/scroll')
def browse(ctx,key):
    step=int(ctx.data.get('step',1))
    start=int(ctx.data.get('start',1))
    count=int(ctx.data.get('limit',5))
    with machine(ctx,key,True) as (image,viewer):
        hits=[]
        for idx in range(count):
            current=start+idx*step
            if current<1 or current>viewer.rows:
                break
            slide=viewer.position(current)
            hits.append(dict(requested=current,**slide,text=project(image,slide)))
        return dict(items=hits,usage=viewer.meter(),current=start,step=step,total=viewer.rows)


@post('/films/<key>/capture')
def capture(ctx,key):
    indices=numbers(ctx)
    images=[]
    for serial in indices:
        picture=exposure.extract(ctx,key,serial)
        image=picture['card']
        images.append(dict(number=serial,reference=image['reference'],title=picture['caption'],
                           content='\n'.join(picture['text']),leaf=image['leaf'],span=image['span']))
    shelf.log(ctx,key,'capture',notes=ctx.data.get('memo'),reference=ctx.data.get('reference'))
    return dict(volume=key,items=images)
