"""作业台调用各业务科室的既有入口。"""

from __future__ import annotations

import json
from infrastructure.runtime import BusinessError
from services.work import records, reports, documents
from services.devices import printer, registry, scales, terminal
from services.commerce import gateway, mirror
from services.retail import catalog
from services.membership import points
from services.replication import station, stockcopy
from services.stock import reservations
from services.roster import collections as gate_readings
from services.finance import closing
from services.switchover import install as catalogues
from services.assistance import requests as joint_returns, remittance as return_mail
from services.handoff import mail as district_mail
from services.film import bindery
from services.placards import workshop
from services.balancing import series as comparisons


class LinkWaiting(Exception):
    pass


def send_labels(ctx):
    requested=ctx.data.get('labels')
    if not requested:
        requested=[r['id'] for r in ctx.rows(
            '''SELECT id FROM labels WHERE store_id=? AND printed_at IS NULL
               ORDER BY created_at,id LIMIT ?''',(ctx.store_id,int(ctx.data.get('limit',50))))]
    sent=[]
    for key in requested:
        info=ctx.one('SELECT * FROM labels WHERE id=?',(key,),missing='价签单据不存在')
        job=printer.stage(ctx,key,'shelf',copies=info['quantity'],source='dispatch')
        if job['status']=='printed':
            catalog.print_label(ctx,key)
        sent.append({'label':key,'status':job['status'],'job':job['id'],'copies':info['quantity']})
    return {'requests':sent,'count':len(sent),'finished':sum(r['status']=='printed' for r in sent)}


def notices(ctx):
    ctx.data['status']='queued'
    queue=gateway.messages(ctx)
    sent=[]
    failed=[]
    for row in queue['items']:
        try:
            reply=gateway.send(ctx,row['id'])
            sent.append(reply['id'])
        except BusinessError as error:
            failed.append({'id':row['id'],'message':str(error)})
    return {'count':len(sent),'sent':sent,'failed':failed,'queued':queue['total']-len(sent)}


def dispatch_network(ctx):
    if not station.online(ctx) and ctx.data.get('mode')=='reconnect':
        raise LinkWaiting('等待交换线路')
    result=station.cycle(ctx)
    result['count']=result['sent']
    return result


def move_prices(ctx):
    ctx.data['direction']='down'
    return dispatch_network(ctx)


def price_edits(ctx):
    changes,=ctx.fields('items')
    approvals=[]
    header=ctx.data
    try:
        for line in changes:
            ctx.data={**header,**line}
            if 'price' not in line:
                item=catalog.lookup(ctx,line['sku'])
                ctx.data['price']=item['price']+int(line['adjust'])
            doc=catalog.adjust_price(ctx,line['sku'])
            approvals.append(doc)
    finally:
        ctx.data=header
    return {'count':len(approvals),'price_changes':approvals}


def clear_expired(ctx):
    rows=reservations.expire(ctx)
    return {'count':len(rows),'qty_milli':sum(r['released_milli'] for r in rows),
            'reservations':[r['id'] for r in rows]}


def close_day(ctx):
    ctx.data.setdefault('date',ctx.today)
    ctx.data.setdefault('period','day')
    return closing.close(ctx)


def post_batch(ctx):
    outlook=terminal.batch(ctx)
    summary=terminal.forward(ctx,outlook['id'])
    return {**outlook,'statement_id':summary['id'],'count':outlook['payment_count']+outlook['reverse_count']}


OPERATIONS = {
    'gate_readings':gate_readings.night,
    'rail_prepare':workshop.open_market, 'rail_receipts':workshop.letters,
    'rail_inspect':workshop.walk,
    'film_prepare':bindery.assemble, 'film_review':bindery.examine,
    'film_send':bindery.send, 'film_sign':bindery.signatures, 'film_service':bindery.despatch,
    'agency_mail':return_mail.cycle,'agency_delivery':joint_returns.delivery,'agency_expire':joint_returns.expire,
    'district_reconcile':comparisons.scheduled,
    'district_cycle':district_mail.scheduled, 'district_ack':district_mail.scheduled_confirm,
    'edition_update':catalogues.update, 'edition_receipts':catalogues.settle,
    'sync':dispatch_network, 'label_run':send_labels, 'paper_queue':printer.flush,
    'points_expire':points.expire,'reserve_expire':clear_expired,'online_close':gateway.expire,
    'online_notice':notices,'network_upload':mirror.put,'inventory_publish':stockcopy.checkpoint,
    'price_receive':move_prices,'price_change':price_edits,'counter_post':post_batch,
    'statement_close':close_day,'scale_download':scales.update_prices
}


def prepare(site,job):
    site_request=dict(job['params'])
    target=reports.PUBLISHERS.get(job['kind'])
    if target:
        with site.connect(job['store_id']) as db:
            from infrastructure.runtime import Request
            req=Request(site,job['store_id'],site_request,db)
            sheet=target(req)
        with records.transaction(site,job['store_id'],site_request) as ctx:
            return documents.save(ctx,job,sheet)
    site_request.setdefault('operator',job['operator'])
    operation=OPERATIONS[job['kind']]
    with records.transaction(site,job['store_id'],site_request) as ctx:
        output=operation(ctx)
        return output


def distribute(site,job,content):
    key=content.get('document_id')
    if key and job['params'].get('publish',True):
        with records.transaction(site,job['store_id']) as ctx:
            documents.publish(ctx,key,job['operator'])
            if job['kind']=='form_report':
                from services.forms.circulation import deliver
                deliver(ctx,job,content)
    return content


def duplicate(site,job,content):
    if not content.get('document_id'):
        raise BusinessError('该类任务无可分送的附件')
    with records.transaction(site,job['store_id']) as ctx:
        unit=registry.device(ctx,'printer',True)
        doc=documents.header(ctx,content['document_id'])
        registry.event(ctx,unit,'copy-attachment','complete',doc['id'],
                       {'job':job['id'],'recipient':job['params'].get('desk')})
        return {'sent':True,'ref':doc['id']}
