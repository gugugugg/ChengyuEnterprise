"""线上售后受理和回程交接。门店在当班开具红字小票，客服留存回执。"""

from infrastructure.regional import office
from infrastructure.transport import get, post
from infrastructure.runtime import BusinessError
from services.commerce.gateway import command
from services.orders import returns


@get('/online/returns')
def index(ctx):
    return command(ctx,'care/index')


@get('/online/returns/<key>')
def detail(ctx,key):
    return office(ctx,'care/detail',id=key)


@get('/online/returnable')
def balance(ctx):
    return command(ctx,'care/balance')


@get('/online/return-report')
def report(ctx):
    return command(ctx,'care/stats')


@get('/online/reverse-shipments')
def reverse(ctx):
    return command(ctx,'reverse/index')


@post('/online/returns')
def request(ctx):
    order,reason=ctx.fields('order_id','reason')
    mode=ctx.data.get('mode','counter')
    if mode not in ('pickup','counter','parcel'):
        raise BusinessError('请选门店退回、上门取件或寄回')
    form={'disposition':'inspect',**ctx.data}
    preview=returns.prepare(ctx,order,form)
    return command(ctx,'care/open',mode=mode,lines=preview['lines'],reason=reason,
                   disposition=preview['disposition'])


def result(ctx,key):
    claim=detail(ctx,key)
    if claim['state']!='inspected':
        raise BusinessError('先办理实物验收再退款',409)
    lines=[]
    for row in claim['lines']:
        if row['accepted_milli']>0:
            lines.append({'sku':row['sku'],'position':row['sold_position'],
                          'qty_milli':row['accepted_milli'],'kind':row['disposition']})
    if not lines:
        raise BusinessError('没有可结算的入库明细')
    form={
        'lines':lines,'reason':claim['reason'],'method':'original','disposition':claim['disposition'],
        'operator':ctx.data.get('operator') or claim.get('owner') or '退货处',
    }
    return claim,form


@get('/online/returns/<key>/credit')
def credit(ctx,key):
    case,form=result(ctx,key)
    slip=returns.prepare(ctx,case['order_id'],form)
    return {'id':key,'store_id':case['store_id'],'authorised':case['authorised'],
            'total':slip['amount'],'variance':slip['amount']-case['authorised'],
            'methods':slip['payments'],'lines':slip['lines']}


@post('/online/returns/<key>/settle')
def settle(ctx,key):
    case,form=result(ctx,key)
    local=returns.process(ctx,case['order_id'],form)
    return command(ctx,'care/settle',id=key,amount=local['amount'],
                   lines=local['lines'],counter_ref=local['id'])


@post('/online/returns/<key>/<action>')
def progress(ctx,key,action):
    actions={'assign','notes','approve','decline','withdraw','parcel','collect','intake','reopen'}
    if action not in actions:
        raise BusinessError('没有该售后单操作')
    return command(ctx,'care/'+action,id=key)


@get('/online/returns/<key>/label')
def label(ctx,key):
    doc=detail(ctx,key)
    number=ctx.data.get('parcel')
    for package in reversed(doc['collection']):
        if number and package['id']!=number:
            continue
        printout=[
            '澄屿 · 回程取件联',package['tracking'],package['carrier'],
            '取件人  '+package['customer']+'  '+package['phone'],
            package.get('pickup_address') or '门店柜台',
            package.get('appointment') or '与收货人约定',
            '去向  '+ctx.site.stores[doc['store_id']]['name']+'  售后组',
            '原订单 '+doc['order_id'],'售后单 '+key,
            '件数 %s  费用承担 %s'%(package['cartons'],package['who_pays'])
        ]
        for row in doc['lines']:
            printout.append('%s  %g%s'%(row['name'],row['qty_milli']/1000,row['unit']))
        return {'id':package['id'],'text':'\n'.join(printout)}
    raise BusinessError('没有对应的回程单',404)


@get('/online/returns/<key>/receipt')
def receipt(ctx,key):
    doc=detail(ctx,key)
    if not doc.get('counter_ref'):
        raise BusinessError('此单还未办理门店退款')
    note=returns.show(ctx,doc['counter_ref'])
    credit=office(ctx,'orders/view',id=doc['order_id'])
    return {
        'case':key,'note':note,'order_id':doc['order_id'],'counter_total':note['amount'],
        'central_total':doc['settled'],'channel_total':credit['refunded'],
        'credited':sum(row['paid'] for row in doc['lines']),
        'reconciliation':note['amount']==doc['settled']==sum(row['paid'] for row in doc['lines'])
    }
