"""差异转办、下柜、补交资料和门店更正。"""

from collections import defaultdict
import json

from infrastructure.runtime import BusinessError,Request
from infrastructure.transport import get,post
from services.retail import catalog
from services.transition import booklets
from services.switchover import pilots,inbox,surveys


def operator(ctx):
    return ctx.data.get('operator','值班主任')


def route(ctx,survey,rows,description):
    title=survey['name']+' · '+survey['family']+'补交'
    numbers=sorted({r['local_no'] for r in rows})
    criteria={'numbers':numbers,'area':'network','past':True}
    form=dict(family=survey['family'],criteria=criteria,title=title,
              label=survey['id'],notes=description,operator=operator(ctx))
    internal=Request(ctx.site,ctx.store_id,form,ctx.db)
    return booklets.collect(internal)['id']


def exclude(ctx,survey,rows):
    numbers=sorted({r['local_no'] for r in rows})
    action=dict(family=survey['family'],kind='number',values=numbers,action='exclude')
    pilots.assign(ctx,survey['trial'],[action])
    plan=pilots.trial(ctx,survey['trial'])
    pilots.log(ctx,plan['id'],'defer',plan['state'],plan['state'],action)
    return plan['id']


def price(ctx,survey,row,description):
    if survey['family']!='item' or row['field']!='price':
        raise BusinessError('店价追改只处理商品的销售价格')
    proposed=row['proposal']
    form=dict(price=proposed,effective=ctx.data.get('effective',ctx.today),
              reason=description,operator=operator(ctx))
    internal=Request(ctx.site,ctx.store_id,form,ctx.db)
    return catalog.adjust_price(internal,row['local_no'])['id']


def save(ctx,survey,row,action,description,reference):
    owner=ctx.data.get('responsible',operator(ctx))
    ctx.db.execute(
        '''INSERT INTO trial_correction(id,survey,position,remedy,operator,created_at,description,reference)
           VALUES(?,?,?,?,?,?,?,?)''',
        (ctx.serial('SC'),survey['id'],row['position'],action,operator(ctx),ctx.now,description,reference))
    ctx.db.execute(
        '''UPDATE trial_question SET resolution=?,responsible=?,actioned=?,comment=?
           WHERE survey=? AND position=?''',
        (action,owner,ctx.now,description,survey['id'],row['position']))


@post('/surveys/<key>/remedy')
def resolve(ctx,key):
    header=surveys.sheet(ctx,key)
    positions,action,memo=ctx.fields('positions','action','memo')
    if action not in ('open','assigned','accepted','exclude','reissue','price','settled'):
        raise BusinessError('请选择处置意见')
    rows=[surveys.question(ctx,key,n) for n in positions]
    common=None
    if action=='reissue':
        common=route(ctx,header,rows,memo)
    if action=='exclude':
        common=exclude(ctx,header,rows)
    references=[]
    for row in rows:
        target=common
        if action=='price':
            target=price(ctx,header,row,memo)
        save(ctx,header,row,action,memo,target)
        if target and target not in references:
            references.append(target)
    result=surveys.detail(ctx,key)
    result['references']=references
    return result


@get('/surveys/<key>/corrections')
def history(ctx,key):
    surveys.sheet(ctx,key)
    sql='''SELECT c.*,q.local_no,q.title,q.field,q.outcome FROM trial_correction c
           JOIN trial_question q ON c.survey=q.survey AND c.position=q.position WHERE c.survey=?'''
    params=[key]
    for field in ('operator','remedy','reference'):
        if ctx.data.get(field):
            sql+=' AND c.'+field+'=?'
            params.append(ctx.data[field])
    return ctx.page(sql,params,order='c.created_at DESC,c.id DESC')


@get('/pilot-tasks')
def pending(ctx):
    sql="""SELECT t.name,t.desk,s.family,s.trial,q.* FROM trial_question q
           JOIN trial_survey s ON s.id=q.survey JOIN counter_trial t ON s.trial=t.id
           WHERE t.store_id=? AND q.resolution IN ('open','assigned')"""
    args=[ctx.store_id]
    if ctx.data.get('responsible'):
        sql+=' AND q.responsible=?'
        args.append(ctx.data['responsible'])
    if ctx.data.get('trial'):
        sql+=' AND t.id=?'
        args.append(ctx.data['trial'])
    return ctx.page(sql,args,order='s.created_at,q.position',convert=surveys.expand)


@get('/surveys/<key>/sales')
def impact(ctx,key):
    form=surveys.sheet(ctx,key)
    if form['family']!='item':
        raise BusinessError('售额测算仅适用于商品册')
    first=ctx.data.get('from',ctx.today)
    last=ctx.data.get('to',ctx.today)
    warehouse=ctx.store['warehouse_id']
    rows=ctx.rows(
        """WITH sales AS (
           SELECT r.sku,sum(r.qty_milli-r.returned_milli) AS qty,
                  sum(r.net-r.returned_amount) AS amount,count(distinct r.ticket_id) AS tickets
           FROM ticket t JOIN receipt_row r ON t.id=r.ticket_id
           WHERE t.store_id=? AND t.business_date BETWEEN ? AND ? GROUP BY r.sku)
           SELECT q.position,q.local_no,q.title,q.category,q.resolution,q.source,q.proposal,
                  coalesce(s.qty,0) AS qty_milli,coalesce(s.amount,0) AS net,
                  coalesce(s.tickets,0) AS tickets,b.on_hand_milli,b.reserved_milli,b.blocked_milli
           FROM trial_question q LEFT JOIN sales s ON s.sku=q.local_no
           LEFT JOIN wh.balance b ON b.sku=q.local_no AND b.warehouse_id=?
           WHERE q.survey=? AND q.field='price' ORDER BY q.position""",
        (ctx.store_id,first,last,warehouse,key))
    from services.stock.book import as_money
    effects=defaultdict(int)
    for row in rows:
        row['source']=json.loads(row['source'])
        row['proposal']=json.loads(row['proposal'])
        diff=row['proposal']-row['source']
        available=(row['on_hand_milli'] or 0)-(row['reserved_milli'] or 0)-(row['blocked_milli'] or 0)
        row['price_gap']=diff
        row['sales_gap']=as_money(diff,row['qty_milli'])
        row['inventory_gap']=as_money(diff,available)
        for field in ('qty_milli','net','sales_gap','inventory_gap'):
            effects[field]+=row[field]
    return dict(survey=key,start=first,end=last,items=rows,totals=effects,currency=ctx.store['currency'])


@get('/surveys/<key>/progress')
def progress(ctx,key):
    form=surveys.sheet(ctx,key)
    current=inbox.subscription(ctx,form['desk'],form['family'])
    groups=ctx.rows(
        """SELECT q.local_no,max(q.title) AS title,max(q.category) AS category,
           count(*) AS questions,sum(q.resolution IN ('open','assigned')) AS open,
           count(distinct c.id) AS actions,max(c.created_at) AS last_touch
           FROM trial_question q LEFT JOIN trial_correction c
             ON c.survey=q.survey AND c.position=q.position
           WHERE q.survey=? GROUP BY q.local_no ORDER BY open DESC,q.local_no""",(key,))
    updates=ctx.rows(
        '''SELECT high_mark,id,kind,installed,entries FROM till.delivered_pack
           WHERE family=? AND desk=? AND high_mark>? AND installed IS NOT NULL ORDER BY high_mark''',
        (form['family'],form['desk'],form['last_release']))
    return dict(survey=key,items=groups,releases=updates,last_release=current['last_release'])
