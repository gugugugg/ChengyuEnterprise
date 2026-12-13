"""地区和网点的尾差记账口径。"""

from infrastructure.runtime import BusinessError
from infrastructure.transport import get,post
from . import series,catalogue


@get('/balance-policies')
def listing(ctx):
    sql='SELECT * FROM settlement_policy WHERE store_id=?'
    args=[ctx.store_id]
    if ctx.data.get('state'):
        sql+=' AND state=?'
        args.append(ctx.data['state'])
    return ctx.page(sql,args,order='created_at DESC,id DESC')


@get('/balance-policies/<key>')
def details(ctx,key):
    row=ctx.one('SELECT * FROM settlement_policy WHERE id=? AND store_id=?',
                (key,ctx.store_id),missing='本店未登记该尾差口径')
    row['items']=ctx.rows('SELECT * FROM settlement_threshold WHERE policy=? ORDER BY sequence',(key,))
    return row


@post('/balance-policies')
def create(ctx):
    name,lines=ctx.fields('title','items')
    key=ctx.serial('BA')
    ctx.db.execute(
        '''INSERT INTO settlement_policy(id,store_id,title,state,created_by,created_at,start_date,end_date,note)
           VALUES(?,?,?,'draft',?,?,?,?,?)''',
        (key,ctx.store_id,name,series.editor(ctx),ctx.now,ctx.data.get('start_date',ctx.today),
         ctx.data.get('end_date'),ctx.data.get('note')))
    for n,row in enumerate(lines,1):
        if row['kind'] not in catalogue.PROOFS:
            raise BusinessError('该核对项目未登记')
        ctx.db.execute('INSERT INTO settlement_threshold VALUES(?,?,?,?,?,?,?)',
                       (key,n,row['kind'],row['field'],int(row.get('tolerance',0)),
                        int(row.get('rate_bp',0)),row.get('reason')))
    return details(ctx,key)


@post('/balance-policies/<key>/review')
def review(ctx,key):
    details(ctx,key)
    decision,=ctx.fields('state')
    if decision not in ('active','withdrawn'):
        raise BusinessError('请填写启用或撤回')
    ctx.db.execute('UPDATE settlement_policy SET state=?,decided_by=?,decided_at=? WHERE id=?',
                   (decision,series.editor(ctx),ctx.now,key))
    return details(ctx,key)


def rules(ctx,key,day):
    data=details(ctx,key)
    if data['state']!='active':
        raise BusinessError('请选取已启用的尾差口径')
    if data['start_date']>day or data['end_date'] and data['end_date']<day:
        raise BusinessError('核对日期不在有效期内')
    result={}
    for item in data['items']:
        result.setdefault(item['kind'],{})[item['column_name']]={
            'tolerance':item['tolerance'],'rate_bp':item['rate_bp']
        }
    return result
