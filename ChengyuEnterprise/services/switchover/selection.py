"""柜组交接期间的取号与试用记录。"""

import json

from infrastructure.runtime import BusinessError, encode
from infrastructure.transport import get
from services.switchover import pilots,reading


REPORT={
    'item':('sku','name','unit','weighted','price','cost','tax_bp','active'),
    'member':('id','name','phone','tier','status','birthday','opt_in'),
    'vendor':('id','name','terms','grade','status','currency','lead_days'),
    'campaign':('id','name','kind','status','amount','threshold','rate_bp','priority','stackable'),
}


def fields(family,record):
    if record is not None:
        return {k:record.get(k) for k in REPORT[family]}


def channel(ctx):
    return getattr(ctx,'service_window','counter')


def scope(ctx,family,way):
    memo=getattr(ctx,'active_pilots',{})
    if (family,way) not in memo:
        memo[family,way]=pilots.schedules(ctx,family,way)
        ctx.active_pilots=memo
    return memo[family,way]


def observation(ctx,plan,old,new,card,way,family,token,source):
    if not ctx.db.in_transaction:
        return
    first,last=fields(family,old),fields(family,new)
    if not old:
        status='introduced'
    elif not new:
        status='unlisted'
    else:
        status='match' if first==last else 'changed'
    option=card or {}
    key=option.get('local_no') or (old or {}).get('id')
    stamp=ctx.db.execute(
        '''INSERT INTO till.reading_access(trial,desk,family,channel,clerk,mode,token,local_no,
           object_id,revision,source,result,registered_at,previous_value,proposed_value)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
        (plan['id'],plan['desk'],family,way,ctx.data.get('operator'),plan['state'],str(token),key,
         option.get('object_id'),option.get('revision'),source,status,ctx.now,
         encode(first) if first else None,encode(last) if last else None))
    if not hasattr(ctx,'access_ids'):
        ctx.access_ids=[]
    ctx.access_ids.append(stamp.lastrowid)


def attach(ctx,ticket):
    if not getattr(ctx,'access_ids',None):
        return
    ctx.db.executemany('UPDATE till.reading_access SET receipt=? WHERE id=?',
                       ((ticket,n) for n in ctx.access_ids))
    ctx.access_ids.clear()


def identity(ctx,record):
    values=record or {}
    return {
        'number':values.get('sku') or values.get('id'),
        'section':values.get('category') or values.get('tier') or values.get('grade') or values.get('kind'),
        'clerk':ctx.data.get('operator'),
        'terminal':ctx.data.get('terminal','01'),
        'brand':values.get('brand'),
        'unit':values.get('unit'),
        'supplier':values.get('supplier'),
        'status':values.get('status'),
    }


def choose(ctx,way,family,token,old,amend=None):
    for plan in scope(ctx,family,way):
        card=reading.publication(ctx,plan['desk'],family,token,ctx.today)
        candidate=None
        if card:
            candidate=reading.as_item(ctx,card) if family=='item' else card['body'].copy()
            if amend:
                candidate=amend(candidate,card)
        data=identity(ctx,old or candidate)
        if not pilots.permitted(ctx,plan,family,data):
            continue
        if plan['state']=='shadow':
            origin='legacy'
            answer=old
        elif candidate is None and plan['fallback']:
            origin='fallback'
            answer=old
        else:
            origin='desk'
            answer=candidate
        observation(ctx,plan,old,candidate,card,way,family,token,origin)
        if answer is None and not plan['fallback'] and plan['state']!='shadow':
            raise BusinessError('本柜尚未领用该号 '+str(token))
        return answer
    return old


def item(ctx,token,original,way=None):
    through=way or channel(ctx)
    if not scope(ctx,'item',through):
        return original(ctx,token,True)
    missing=None
    try:
        old=original(ctx,token,False)
    except BusinessError as error:
        old=None
        missing=error
    result=choose(ctx,through,'item',token,old)
    if result is None:
        raise missing or BusinessError('商品未登记')
    if not result.get('active'):
        raise BusinessError(result['name']+' 已停用')
    return result


def at_counter(ctx,row):
    # 会员卡中的余额和消费次数随上一次签发落账。本机只保持当班增量。
    dynamic=('points','balance','lifetime_spend','lifetime_visits','last_sale','status')
    def extend(new,card):
        return {**row,**new,**{name:row[name] for name in dynamic},'id':card['local_no']}
    return choose(ctx,channel(ctx),'member',row['id'],row,extend)


def at_club(ctx,code,original):
    try:
        old=original(ctx,code)
    except BusinessError:
        if not scope(ctx,'member','club'):
            raise
        old=None
    row=choose(ctx,'club','member',code,old,
               lambda new,card:{**new,'id':card['local_no']})
    if not row:
        raise BusinessError('未登记的卡号')
    return row


def purchasing(ctx,current):
    def amend(new,card):
        return {**current,**new,'id':card['local_no']}
    return choose(ctx,'purchasing','vendor',current['id'],current,amend)


def active_campaigns(ctx,old):
    way=channel(ctx)
    active=scope(ctx,'campaign',way)
    if not active:
        return old
    table={row['id']:row for row in old}
    for rollout in active:
        sql,values=reading.issued(ctx,rollout['desk'],'campaign',ctx.today)
        for row in ctx.rows(sql,values):
            if row['local_no'] not in table and row['state']=='active':
                table[row['local_no']]=None
    selected=[]
    for key,previous in table.items():
        def current(card,record):
            if previous:
                card['spent']=previous['spent']
                card['issued']=previous['issued']
            return card
        result=choose(ctx,way,'campaign',key,previous,current)
        if result and result['status']=='active' and result['kind']!='coupon':
            selected.append(result)
    return sorted(selected,key=lambda r:(-r['priority'],r['id']))


def convert(row):
    for key in ('previous_value','proposed_value'):
        if row[key]:
            row[key]=json.loads(row[key])
    return row


@get('/pilots/<key>/reads')
def log(ctx,key):
    pilots.trial(ctx,key)
    sql='SELECT * FROM till.reading_access WHERE trial=?'
    args=[key]
    for field in ('family','channel','mode','source','result','clerk','receipt','local_no','token'):
        if ctx.data.get(field):
            sql+=' AND '+field+'=?'
            args.append(ctx.data[field])
    if ctx.data.get('date'):
        sql+=' AND substr(registered_at,1,10)=?'
        args.append(ctx.data['date'])
    return ctx.page(sql,args,order='id DESC',convert=convert)


@get('/pilots/<key>/activity')
def activity(ctx,key):
    row=pilots.trial(ctx,key)
    start=ctx.data.get('from',row['from_date'])
    finish=ctx.data.get('to',ctx.today)
    args=key,start,finish
    result=ctx.rows(
        """SELECT family,channel,source,mode,count(*) AS lookups,
           count(distinct receipt) AS receipts,count(distinct local_no) AS objects,
           sum(result='match') AS agreed,sum(result='changed') AS changed,
           sum(result='unlisted') AS unlisted,sum(result='introduced') AS introduced
           FROM till.reading_access WHERE trial=? AND substr(registered_at,1,10) BETWEEN ? AND ?
           GROUP BY family,channel,source,mode ORDER BY family,channel,source,mode""",args)
    turnovers=ctx.one(
        '''SELECT count(*) AS tickets,coalesce(sum(net-refunded),0) AS net,
           coalesce(sum(discount),0) AS discounts FROM ticket
           WHERE id IN (SELECT receipt FROM till.reading_access WHERE trial=?
           AND substr(registered_at,1,10) BETWEEN ? AND ?)''',args)
    return dict(trial=key,start=start,end=finish,items=result,**turnovers)
