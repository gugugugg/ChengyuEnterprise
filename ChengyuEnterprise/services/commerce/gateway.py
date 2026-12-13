"""各门店共用的订货入口。电商小票在完成自提或送达后进入当日销售账。"""

from __future__ import annotations

import json
from infrastructure.regional import office
from infrastructure.runtime import BusinessError
from infrastructure.transport import get, post
from services.commerce import postings, offers
from services.stock import reservations


def command(ctx,operation,**args):
    return office(ctx,operation,**{**ctx.data,**args})


@get('/online/status')
def status(ctx):
    if not ctx.site.office:
        return {'connection':'offline','store_id':ctx.store_id}
    return office(ctx,'office')


@get('/online/branches')
def branches(ctx):
    return office(ctx,'branch/list')


@get('/online/hours')
def working(ctx):
    return command(ctx,'schedule/hours')


@post('/online/hours')
def hours(ctx):
    return command(ctx,'schedule/write')


@get('/web-orders')
def orders(ctx):
    return command(ctx,'orders/index')


@get('/web-orders/<key>')
def detail(ctx,key):
    return office(ctx,'orders/view',id=key)


@post('/web-orders')
def submit(ctx):
    buyer,mode,phone=ctx.fields('recipient','delivery','phone')
    if mode=='delivery':
        ctx.fields('address')
    if ctx.data.get('external_id'):
        existing=office(ctx,'orders/index',channel=ctx.data.get('channel','online'),
                        external_id=ctx.data['external_id'])
        if existing['items']:
            return detail(ctx,existing['items'][0]['id'])
    quote=offers.estimate(ctx)
    key=ctx.serial('WO')
    due=offers.deadline(ctx)
    for row in quote['lines']:
        allocated=reservations.create(
            ctx,row['warehouse_id'],row['sku'],row['qty_milli'],'online',key,due)
        row['reservation']=allocated['id']
    form={
        **ctx.data, **quote,'id':key,'deadline':due,'recipient':buyer,
        'delivery':mode,'phone':phone,'currency':ctx.store['currency']
    }
    order=office(ctx,'orders/submit',**form)
    if order['id']==key:
        postings.remember(ctx,order,quote)
    return order


def progress(ctx,key,action):
    if action not in postings.ACTIONS:
        raise BusinessError('没有该线上单据操作')
    order=command(ctx,'orders/advance',id=key,action=action)
    postings.apply(ctx,order,action)
    return order


@post('/web-orders/<key>/modify')
def amend(ctx,key):
    row=command(ctx,'orders/modify',id=key)
    postings.mark(ctx,row)
    postings.log(ctx,key,'contact',note=ctx.data.get('reason','更正收货人'))
    return row


@post('/web-orders/<key>/reschedule')
def reschedule(ctx,key):
    row=command(ctx,'windows/move',id=key)
    postings.mark(ctx,row)
    postings.log(ctx,key,'reschedule',ref=row['slot_id'])
    return row


@post('/web-orders/<key>/point')
def place(ctx,key):
    data=command(ctx,'orders/locate',id=key)
    postings.mark(ctx,data)
    return data


@get('/web-orders/<key>/packing')
def preview(ctx,key):
    return command(ctx,'boxes/plan',id=key)


@post('/web-orders/<key>/repack')
def repack(ctx,key):
    data=command(ctx,'boxes/repack',id=key)
    postings.mark(ctx,data)
    return data


@post('/web-orders/<key>/<action>')
def advance(ctx,key,action):
    return progress(ctx,key,action)


@get('/online/customers/<key>')
def customer(ctx,key):
    return command(ctx,'orders/buyer',member_id=key)


@get('/online/pickups')
def pickups(ctx):
    return command(ctx,'orders/ready')


@get('/online/backlog')
def status_counts(ctx):
    return command(ctx,'orders/backlog')


@get('/online/payments')
def payments(ctx):
    return command(ctx,'payments/index')


@get('/online/totals')
def payments_summary(ctx):
    return command(ctx,'payments/summary')


@post('/online/settle')
def cut(ctx):
    return command(ctx,'payments/cut')


@get('/online/boxes')
def boxes(ctx):
    return command(ctx,'boxes/index')


@get('/online/boxes/<key>')
def goods(ctx,key):
    return command(ctx,'boxes/contents',id=key)


@post('/online/boxes/<key>/seal')
def seal(ctx,key):
    return command(ctx,'boxes/seal',id=key)


@get('/online/pick-list')
def collect(ctx):
    return command(ctx,'boxes/packing-list')


@get('/online/tariffs')
def cards(ctx):
    return command(ctx,'rate-cards/index')


@post('/online/tariffs')
def add_card(ctx):
    return command(ctx,'rate-cards/issue')


@post('/online/tariffs/<key>/archive')
def close_card(ctx,key):
    return command(ctx,'rate-cards/archive',id=key)


@post('/online/shipping-quote')
def shipping(ctx):
    return command(ctx,'rate-cards/preflight')


@get('/online/windows')
def slots(ctx):
    return command(ctx,'windows/index')


@post('/online/windows')
def add_window(ctx):
    return command(ctx,'windows/create')


@get('/online/windows/<key>')
def slot(ctx,key):
    return command(ctx,'windows/detail',id=key)


@post('/online/windows/<key>/adjust')
def adjust(ctx,key):
    return command(ctx,'windows/adjust',id=key)


@post('/online/duplicate-windows')
def follow(ctx):
    return command(ctx,'windows/duplicate')


@get('/online/diary')
def diary(ctx):
    return command(ctx,'windows/diary')


@get('/online/notices')
def messages(ctx):
    return command(ctx,'notices/index')


@post('/online/notices/<key>/send')
def send(ctx,key):
    return command(ctx,'notices/dispatch',id=key)


@post('/online/notices/<key>/retry')
def retry(ctx,key):
    return command(ctx,'notices/retry',id=key)


@post('/online/notification-receipt')
def confirm(ctx):
    return command(ctx,'notices/receipt')


@get('/online/notice-totals')
def notice_totals(ctx):
    return command(ctx,'notices/outstanding')


@get('/online/compare/<key>')
def reconcile(ctx,key):
    record=detail(ctx,key)
    local=postings.detail(ctx,key)
    depot=ctx.rows(
        '''SELECT h.*,l.position FROM wh.hold h
           JOIN remote_item l ON h.id=l.reservation WHERE l.order_id=? ORDER BY l.position''',(key,))
    changes=[]
    if record['status']!=local['stage']:
        changes.append({'field':'status','office':record['status'],'store':local['stage']})
    if record['revision']!=local['version']:
        changes.append({'field':'revision','office':record['revision'],'store':local['version']})
    if bool(local['invoice'])!=(record['status']=='completed'):
        changes.append({'field':'invoice','office':record['status'],'store':local['invoice']})
    for local_line,original in zip(local['lines'],record['lines']):
        expected=original['qty_milli'] if record['status'] in ('shipped','completed') else 0
        if local_line['posted']!=expected:
            changes.append({'field':'posted','sku':original['sku'],'office':expected,'store':local_line['posted']})
    return {
        'order_id':key,'consistent':not changes,'differences':changes,
        'local_status':local['stage'],'central_status':record['status'],
        'reservations':depot,'invoice':local['invoice']
    }


@post('/online/expire')
def expire(ctx):
    pending=ctx.rows(
        """SELECT * FROM remote_order WHERE store_id=? AND stage='created' AND due_at<=?
           ORDER BY due_at""",(ctx.store_id,ctx.data.get('through',ctx.now)))
    processed=[]
    errors=[]
    for doc in pending:
        try:
            progress(ctx,doc['id'],'cancel')
            processed.append(doc['id'])
        except BusinessError as error:
            errors.append({'id':doc['id'],'reason':str(error)})
    return {'cancelled':processed,'exceptions':errors}
