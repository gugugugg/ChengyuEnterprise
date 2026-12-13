"""晨会挂签、回条传送和闭店巡签。"""

from collections import Counter
from datetime import date,timedelta

from infrastructure.runtime import Request,BusinessError
from infrastructure.transport import get,post
from services.merchandise.baskets import codes
from . import rack,rates,orders,courier,survey


def scope(ctx):
    data=ctx.data
    keys=codes(data.get('panels') or data.get('panel'))
    if keys:
        return [rack.panel(ctx,code) for code in keys]
    generation=data.get('schedule')
    if generation:
        return ctx.rows('SELECT * FROM till.rail_panel WHERE schedule=? ORDER BY cabinet,channel,code',(generation,))
    return ctx.rows('SELECT * FROM till.rail_panel ORDER BY cabinet,channel,code')


def session(ctx,values):
    return Request(ctx.site,ctx.store_id,dict(values,operator=rack.clerk(ctx)),ctx.db)


def work_day(ctx):
    if ctx.data.get('day'):
        return ctx.data['day']
    offset=1 if ctx.data.get('tomorrow') else 0
    return (date.fromisoformat(ctx.today)+timedelta(days=offset)).isoformat()


def changed(ctx,box,day):
    params={
        'panel':box['code'],'day':day,'skus':ctx.data.get('skus'),
        'addresses':ctx.data.get('addresses'),'changed_only':not ctx.data.get('all'),
    }
    return params,rates.render(ctx,params)


def pull(ctx,box,day):
    params,pack=changed(ctx,box,day)
    if not pack['pieces']:
        return {'panel':box['code'],'count':0,'status':'unchanged'}
    order=orders.compose(ctx,pack,params,'night')
    data={'panel':box['code'],'order':order['id'],'count':order['pieces'],'status':order['status']}
    if ctx.data.get('publish'):
        task=session(ctx,{'action':'approve','memo':ctx.data.get('memo') or day+' 商品部价目'})
        orders.sign(task,order['id'])
        report=courier.issue(task,order['id'],{'day':day,'hold':ctx.data.get('hold')})
        data.update(cycle=report['id'],status=report['status'],sent=report['sent'],held=report['held'])
    return data


def open_market(ctx):
    day=work_day(ctx)
    rows=[pull(ctx,box,day) for box in scope(ctx)]
    return {
        'day':day,'count':sum(row['count'] for row in rows),'rows':rows,
        'booklets':sum(bool(r['count']) for r in rows),'sent':sum(r.get('sent',0) for r in rows),
        'held':sum(r.get('held',0) for r in rows),
    }


def letters(ctx):
    rows=[courier.collect(ctx,box['code']) for box in scope(ctx)]
    return {
        'count':sum(row['cycles'] for row in rows),'rows':rows,
        'sent':sum(r['sent'] for r in rows),'held':sum(r['held'] for r in rows),
    }


def walk(ctx):
    day=work_day(ctx)
    rows=[]
    for box in scope(ctx):
        params={'day':day,'machine':True,'panel':box['code'],'purpose':ctx.data.get('purpose','闭店清点')}
        task=session(ctx,params)
        visit=survey.start(task)
        item={
            'panel':box['code'],'survey':visit['id'],'read':visit['inspected'],'differences':visit['differences'],
            'faults':visit['faults'],'status':visit['status'],
        }
        if visit['differences'] and ctx.data.get('change'):
            item['correction']=survey.correction(task,visit['id'])['id']
        if visit['differences'] and ctx.data.get('refer') and box['fixture']:
            item['checks']=[r['id'] for r in survey.transfer(task,visit['id'])['items']]
        if not visit['differences'] and ctx.data.get('close'):
            item['status']=survey.close(task,visit['id'])['status']
        rows.append(item)
    return {
        'day':day,'count':sum(r['read'] for r in rows),
        'differences':sum(r['differences'] for r in rows),'rows':rows,
    }


@get('/rail/control')
def summary(ctx):
    day=work_day(ctx)
    rows=[]
    totals=Counter()
    groups=Counter()
    for item in scope(ctx):
        code=item['code']
        display=rack.inventory(ctx,item)
        data={k:display[k] for k in ('code','name','channel','fixture','connected','generation')}
        checked=ctx.one(
            '''SELECT * FROM till.rail_survey WHERE panel=? AND business_day<=?
               ORDER BY business_day DESC,opened DESC LIMIT 1''',(code,day))
        current=ctx.rows(
            'SELECT id,status,pieces FROM till.rail_order WHERE day=? AND panel=? ORDER BY compiled DESC',(day,code))
        count={
            'sockets':display['connected_labels'],'blanks':display['blank'],
            'battery_low':display['battery_low'],'retained':display['busy'],
            'awaiting':display['replies_due'],'orders':len(current),'planned':sum(c['pieces'] for c in current),
            'published':sum(c['status']=='completed' for c in current),
            'differences':checked['differences'] if checked else 0,
        }
        for row in current:
            groups[row['status']]+=1
        totals.update(count)
        data.update(count,latest=checked['id'] if checked else None,
                    last_appointment=checked['business_day'] if checked else None,
                    newest=current[0]['id'] if current else None)
        rows.append(data)
    return {'day':day,'rows':rows,'totals':dict(totals),'states':dict(groups)}


@get('/rail/control/plan')
def required(ctx):
    day=work_day(ctx)
    estimates=[]
    for box in scope(ctx):
        try:
            params,forecast=changed(ctx,box,day)
            count=forecast['pieces']
            estimates.append({
                'panel':box['code'],'fixture':box['fixture'],'pieces':count,
                'prices':forecast['price_changes'],'products':forecast['articles'],'cells':len(forecast['low']),
                'status':'ready' if count else 'current','addresses':[r['address'] for r in forecast['items']],
            })
        except BusinessError as error:
            estimates.append({'panel':box['code'],'fixture':box['fixture'],'status':'pending','error':str(error)})
    return {
        'items':estimates,'day':day,'pending':sum(e['status']=='pending' for e in estimates),
        'total':sum(e.get('pieces',0) for e in estimates),
    }


@post('/rail/control/publish')
def morning(ctx):
    return open_market(ctx)


@post('/rail/control/walk')
def evening(ctx):
    return walk(ctx)
