"""值班作业。成卷后可清点、复阅或送总部登记。"""

from datetime import date,timedelta

from infrastructure.runtime import Request,BusinessError
from infrastructure.transport import post
from . import shelf,exposure,inspection,indexer,circulation,storage,originals


def order(ctx):
    values=ctx.data
    if values.get('volume'):
        return shelf.volume(ctx,values['volume'],'prepared','selected')
    if values.get('period'):
        today=date.fromisoformat(ctx.today)
        finish=today-timedelta(days=1)
        if values['period']=='month':
            finish=today.replace(day=1)-timedelta(days=1)
            start=finish.replace(day=1)
        elif values['period']=='week':
            finish-=timedelta(days=today.weekday())
            start=finish-timedelta(days=6)
        else:
            start=finish
        values.update({'from':start.isoformat(),'to':finish.isoformat()})
    period=originals.Period.selection(ctx)
    heading=shelf.clerk(ctx)+' '+period.start
    if period.end!=period.start:
        heading+=' 至 '+period.end
    values.setdefault('label',heading+' 营业卷')
    return shelf.new(ctx)


def assemble(ctx):
    pending=order(ctx)
    key=pending['id']
    item=exposure.prepare(ctx,key)
    result=dict(volume=key,count=item['originals'],leaves=item['leaves'],frames=item['frames'],
                label=item['label'],net=item['net'],tax=item['tax'],state=item['state'])
    if ctx.data.get('check'):
        review=inspection.inspect(ctx,key)
        result.update(review=review['id'],differences=review['differences'])
    if ctx.data.get('seal'):
        item=shelf.seal(ctx,key)
        if ctx.data.get('box'):
            item=storage.put(ctx,key)
            result.update(box=item['box'],slot=item['box_slot'])
        result.update(state=item['state'],sealed=item['sealed'])
        if ctx.data.get('transmit'):
            entry=indexer.publish(ctx,key)
            result.update(catalogue=entry['code'],receipt=entry['status'])
    return result


def scope(ctx):
    if ctx.data.get('volume'):
        return [ctx.data['volume']]
    if ctx.data.get('volumes'):
        return ctx.data['volumes']
    if ctx.data.get('box'):
        return [item['id'] for item in storage.holdings(ctx,ctx.data['box'])]
    raise BusinessError('请指定营业卷或资料柜')


def examine(ctx):
    group=scope(ctx)
    entries=[]
    sections=inspection.selected(ctx)
    for key in group:
        volume=shelf.volume(ctx,key,'prepared','sealed','shelved','out')
        ticket=inspection.register(ctx,volume,sections)
        row=ctx.one('SELECT rows,differences FROM film_assessment WHERE id=?',(ticket,))
        entries.append(dict(row,volume=key,receipt=ticket))
    return dict(entries=entries,count=sum(r['rows'] for r in entries),
                differences=sum(r['differences'] for r in entries))


def send(ctx):
    selected=scope(ctx)
    items=[]
    for key in selected:
        response=indexer.publish(ctx,key)
        items.append(dict(volume=key,registration=response['code'],count=response['originals'],
                          amount=response['net'],gap=response['gap'],status=response['status']))
    return dict(items=items,count=len(items),documents=sum(r['count'] for r in items))


def signatures(ctx):
    records=ctx.rows(
        '''SELECT c.volume,c.issue_no FROM film_catalogue c JOIN film_volume f ON f.id=c.volume
           WHERE c.confirmed IS NULL AND f.branch=? ORDER BY c.transmitted''',(ctx.store_id,))
    replies=[]
    for record in records:
        doc=indexer.receive(ctx,record['volume'])
        replies.append(dict(record,status=doc['status'],signed=doc['signed'],by=doc['signed_by']))
    return dict(items=replies,count=sum(bool(r['signed']) for r in replies))


def despatch(ctx):
    result=circulation.resend(ctx)
    return dict(result,count=len(result['sent']))


@post('/films/issue-day')
def batch(ctx):
    return assemble(Request(ctx.site,ctx.store_id,ctx.data.copy(),ctx.db))
