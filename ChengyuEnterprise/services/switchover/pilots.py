"""按柜组和时段安排资料启用。一次可安排多个业务岗位。"""

from infrastructure.runtime import BusinessError, encode
from infrastructure.transport import get, post
from services.switchover import inbox

FUNCTIONS={
    'item':('counter','scanner','web'),
    'member':('counter','web','club'),
    'campaign':('counter','web'),
    'vendor':('purchasing',),
}
PHASES={
    'draft':('shadow','pilot','closed'),
    'shadow':('pilot','live','paused','closed'),
    'pilot':('shadow','live','paused','closed'),
    'live':('pilot','paused','closed'),
    'paused':('shadow','pilot','live','closed'),
}


def trial(ctx,key):
    return ctx.one('SELECT * FROM counter_trial WHERE store_id=? AND id=?',
                   (ctx.store_id,key),missing='本店未安排这项切换')


def log(ctx,key,action,before,after,info=None):
    ctx.db.execute(
        '''INSERT INTO trial_decision(trial,action,previous,target,reason,changed_at,operator,detail)
           VALUES(?,?,?,?,?,?,?,?)''',
        (key,action,before,after,ctx.data.get('reason'),ctx.now,inbox.user(ctx),
         encode(info) if info else None))


def services(ctx,key):
    return ctx.rows('SELECT family,channel FROM trial_service WHERE trial=? ORDER BY family,channel',(key,))


def conditions(ctx,key):
    return ctx.rows(
        'SELECT * FROM trial_selection WHERE trial=? ORDER BY family,kind,value',(key,))


def coverage(ctx,key,items):
    ctx.db.execute('DELETE FROM trial_service WHERE trial=?',(key,))
    for spec in items:
        family=spec['family']
        if family not in FUNCTIONS:
            raise BusinessError('服务台不承接这一类资料')
        channels=spec.get('channels') or FUNCTIONS[family]
        for channel in channels:
            if channel not in FUNCTIONS[family]:
                raise BusinessError('岗位未办理这类登记')
            ctx.db.execute('INSERT INTO trial_service VALUES(?,?,?)',(key,family,channel))


def assign(ctx,key,items):
    for clause in items:
        family=clause.get('family','item')
        action=clause.get('action','include')
        for term in clause['values']:
            params=key,family,clause['kind'],term
            if action=='remove':
                ctx.db.execute(
                    'DELETE FROM trial_selection WHERE trial=? AND family=? AND kind=? AND value=?',params)
            else:
                ctx.db.execute(
                    'INSERT OR REPLACE INTO trial_selection VALUES(?,?,?,?,?)',(*params,action))


@get('/pilots/options')
def settings(ctx):
    return dict(assignments=FUNCTIONS,phases=PHASES)


@post('/pilots')
def create(ctx):
    title,=ctx.fields('name')
    key=ctx.serial('ST')
    data=ctx.data
    ctx.db.execute(
        '''INSERT INTO counter_trial(id,store_id,desk,name,state,owner,from_date,to_date,
           starts,ends,priority,fallback,created,changed,note) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
        (key,ctx.store_id,data.get('desk','front'),title,'draft',data.get('owner',inbox.user(ctx)),
         data.get('from_date',ctx.today),data.get('to_date'),data.get('starts'),data.get('ends'),
         int(data.get('priority',1)),int(data.get('fallback',True)),ctx.now,ctx.now,data.get('note')))
    coverage(ctx,key,data.get('services') or [{'family':'item'}])
    assign(ctx,key,data.get('rules',[]))
    log(ctx,key,'create',None,'draft',data)
    return detail(ctx,key)


@get('/pilots')
def plans(ctx):
    query='SELECT * FROM counter_trial WHERE store_id=?'
    values=[ctx.store_id]
    for name in ('state','owner','desk'):
        if ctx.data.get(name):
            query+=' AND '+name+'=?'
            values.append(ctx.data[name])
    if ctx.data.get('family'):
        query+=' AND id IN (SELECT trial FROM trial_service WHERE family=?)'
        values.append(ctx.data['family'])
    return ctx.page(query,values,order='changed DESC,id DESC')


@get('/pilots/<key>')
def detail(ctx,key):
    row=trial(ctx,key)
    row['services']=services(ctx,key)
    row['rules']=conditions(ctx,key)
    row['next']=PHASES.get(row['state'],[])
    row['history']=ctx.rows('SELECT * FROM trial_decision WHERE trial=? ORDER BY seq',(key,))
    row['copies']=ctx.rows(
        '''SELECT * FROM till.delivery_subscription WHERE desk=? AND family IN (
           SELECT family FROM trial_service WHERE trial=?) ORDER BY family''',(row['desk'],key))
    row['surveys']=ctx.rows('SELECT * FROM trial_survey WHERE trial=? ORDER BY created_at DESC',(key,))
    return row


@post('/pilots/<key>/scope')
def revise(ctx,key):
    row=trial(ctx,key)
    if row['state']=='closed':
        raise BusinessError('本次切换已经结束')
    fields=('owner','priority','from_date','to_date','starts','ends','fallback','name','desk','note')
    changes={field:ctx.data[field] for field in fields if field in ctx.data}
    changes['changed']=ctx.now
    pairs=','.join(k+'=?' for k in changes)
    ctx.db.execute('UPDATE counter_trial SET '+pairs+' WHERE id=?',(*changes.values(),key))
    if 'services' in ctx.data:
        coverage(ctx,key,ctx.data['services'])
    if 'rules' in ctx.data:
        assign(ctx,key,ctx.data['rules'])
    log(ctx,key,'revise',row['state'],row['state'],ctx.data)
    return detail(ctx,key)


@post('/pilots/<key>/phase')
def transition(ctx,key):
    current=trial(ctx,key)
    now=current['state']
    mode,=ctx.fields('state')
    if mode=='resume' and now=='paused':
        mode=current['previous']
    if mode not in PHASES.get(now,()):
        raise BusinessError('请核对本次启用阶段')
    ctx.db.execute('UPDATE counter_trial SET state=?,previous=?,changed=? WHERE id=?',(mode,now,ctx.now,key))
    log(ctx,key,'switch',now,mode)
    return detail(ctx,key)


def in_hours(clock,start,end):
    if not start and not end:
        return True
    if start and end and start>end:
        return clock>=start or clock<end
    return (not start or clock>=start) and (not end or clock<end)


def schedules(ctx,family,channel,day=None,hour=None):
    day=day or ctx.today
    hour=hour or ctx.now[11:16]
    items=ctx.rows(
        """SELECT t.* FROM counter_trial t JOIN trial_service s ON s.trial=t.id
           WHERE t.store_id=? AND t.state IN ('shadow','pilot','live') AND s.family=? AND s.channel=?
           AND t.from_date<=? AND (t.to_date IS NULL OR t.to_date>=?)
           ORDER BY t.priority DESC,t.changed DESC,t.id DESC""",(ctx.store_id,family,channel,day,day))
    return [t for t in items if in_hours(hour,t['starts'],t['ends'])]


def permitted(ctx,plan,family,props):
    rules=ctx.rows('SELECT kind,value,disposition FROM trial_selection WHERE trial=? AND family=?',
                   (plan['id'],family))
    positive=set()
    matched=set()
    for rule in rules:
        key=rule['kind']
        hit=rule['value']==str(props.get(key,''))
        if rule['disposition']=='exclude':
            if hit:
                return False
        else:
            positive.add(key)
            if hit:
                matched.add(key)
    return plan['state']=='live' or positive==matched


@get('/pilot-routing')
def in_effect(ctx):
    channel=ctx.data.get('channel','counter')
    family=ctx.data.get('family','item')
    rows=schedules(ctx,family,channel,ctx.data.get('date'),ctx.data.get('hour'))
    for row in rows:
        row['rules']=conditions(ctx,row['id'])
        row['applies']=permitted(ctx,row,family,ctx.data)
    return dict(channel=channel,family=family,items=rows)
