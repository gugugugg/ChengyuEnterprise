"""资料柜盘点。保管人按格抄录袋号，外借卡另计。"""

from collections import Counter

from infrastructure.runtime import BusinessError
from infrastructure.transport import get,post

from . import shelf,storage


RESULTS={'named':'账实相符','missing':'未见原卷','issued':'借卷卡','extra':'账外卷袋','misplaced':'位置不符'}


def compare(ctx,box,forms):
    book=storage.describe(ctx,box)
    expected={r['slot']:r for r in book['items']}
    actual={int(r['slot']):r for r in forms}
    names={item['id']:item['label'] for item in book['items']}
    results=[]
    seen={r['volume'] for r in forms if r.get('volume')}
    for number,slot in enumerate(sorted(set(expected)|set(actual)),1):
        claim=expected.get(slot,{})
        found=actual.get(slot,{})
        old=claim.get('id')
        new=found.get('volume') or None
        if not old and not new:
            continue
        if new and new not in names:
            names[new]=ctx.value('SELECT label FROM film_volume WHERE id=?',(new,))
        if not old:
            status='extra'
        elif old==new:
            status='named'
        elif not new and claim.get('ticket'):
            status='issued'
        elif new or old in seen:
            status='misplaced'
        else:
            status='missing'
        results.append(dict(number=number,slot=slot,expected=old,placed=new,
                            expected_label=claim.get('label'),placed_label=names.get(new),
                            status=status,comment=found.get('memo')))
    amounts=Counter(r['status'] for r in results)
    return dict(cabinet=box,expected=len(expected),counted=sum(bool(r.get('volume')) for r in forms),
                items=results,**{key:amounts[key] for key in RESULTS})


@post('/film-boxes/<box>/count')
def record(ctx,box):
    if 'items' not in ctx.data:
        raise BusinessError('请录入各格的实存卷号')
    statement=compare(ctx,box,ctx.data['items'])
    if ctx.data.get('preview'):
        return statement
    key=ctx.serial('CKF')
    ctx.db.execute(
        '''INSERT INTO film_check(id,cabinet,carried_out,clerk,expected,counted,issued,named,
           missing,misplaced,extra,notes) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)''',
        (key,box,ctx.now,shelf.clerk(ctx),statement['expected'],statement['counted'],
         statement['issued'],statement['named'],statement['missing'],statement['misplaced'],
         statement['extra'],ctx.data.get('notes')))
    ctx.db.executemany(
        '''INSERT INTO film_check_line(receipt,number,slot,expected,placed,expected_label,placed_label,
           status,comment) VALUES(:receipt,:number,:slot,:expected,:placed,:expected_label,:placed_label,
           :status,:comment)''',[dict(row,receipt=key) for row in statement['items']])
    return detail(ctx,key)


@get('/film-counts')
def rounds(ctx):
    sql="""SELECT r.*,b.title,b.location,b.store_id,
           r.missing+r.misplaced+r.extra AS anomalies
           FROM film_check r JOIN film_cabinet b ON r.cabinet=b.id WHERE 1=1"""
    params=[]
    if not ctx.data.get('network'):
        sql+=' AND b.store_id=?'
        params.append(ctx.store_id)
    for field in ('cabinet','clerk'):
        if ctx.data.get(field):
            sql+=' AND r.'+field+'=?'
            params.append(ctx.data[field])
    if ctx.data.get('differences'):
        sql+=' AND r.missing+r.misplaced+r.extra>0'
    return ctx.page(sql,params,order='r.carried_out DESC,r.id DESC')


@get('/film-counts/<key>')
def detail(ctx,key):
    record=ctx.one('SELECT * FROM film_check WHERE id=?',(key,),missing='资料柜清点记录不存在')
    record['items']=ctx.rows('SELECT * FROM film_check_line WHERE receipt=? ORDER BY number',(key,))
    record['box']=storage.cabinet(ctx,record['cabinet'])
    record['terms']=RESULTS
    return record
