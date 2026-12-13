"""向集团中心移交已签收的存根。中心保留按原收银号查找的最小票头和日汇总。"""

import logging
from collections import Counter, defaultdict

from infrastructure.runtime import BusinessError, Request
from infrastructure.regional import office
from infrastructure.transport import get, post

from . import intake


logger = logging.getLogger('archive.center')


def tickets(ctx, daily):
    by_shop = defaultdict(list)
    for row in daily:
        by_shop[row['store_id']].append(row['business_date'])
    statements = []
    for key,days in by_shop.items():
        args = key,min(days),max(days)
        statements.extend(ctx.rows(
            """SELECT id,store_id,source,operator,member_id,currency,gross,discount,net,
                      tax,change,business_date,created_at FROM ticket
               WHERE store_id=? AND business_date BETWEEN ? AND ? AND id LIKE 'H%'
               ORDER BY created_at,id""",args))
        statements.extend(ctx.rows(
            """SELECT id,order_id,store_id,sale_store,operator,method,currency,amount,
                      tax,reason,business_date,created_at FROM refund
               WHERE store_id=? AND business_date BETWEEN ? AND ? AND id LIKE 'RH%'
               ORDER BY created_at,id""",args))
    return statements


def send(ctx, key):
    document = ctx.one(
        'SELECT * FROM intake_book WHERE id=?',(key,),missing='未收到该期交接册')
    rows = ctx.rows(
        'SELECT * FROM intake_day WHERE book_id=? ORDER BY store_id,business_date',(key,))
    result = office(ctx,'archive/accept',book_id=key,warehouse_id=document['warehouse_id'],
                    period=document['period'],currency=rows[0]['currency'],days=rows,
                    operator='区域档案室',items=tickets(ctx,rows))
    ctx.db.execute(
        'UPDATE intake_book SET office_ref=?,office_time=? WHERE id=?',
        (result['id'],result['stamp'],key))
    return result


def on_open(site):
    with site.connect('CN01') as db:
        packet = intake.header(db)
        if not packet:
            return
        ctx = Request(site,'CN01',{},db)
        count = ctx.value('SELECT count(*) FROM intake_book')
        if packet['central_at'] and office(ctx,'archive/status')['books']==count:
            return
        done = {r['id'] for r in office(ctx,'archive/books',limit=count)['items']}
        remaining = ctx.rows('SELECT * FROM intake_book ORDER BY period,warehouse_id')
        transferred = 0
        for record in remaining:
            if record['id'] in done and record['office_ref']:
                continue
            sent = send(ctx,record['id'])
            transferred += sent['tickets']
            if record['warehouse_id']=='WH04' and record['period'].endswith(('03','06','09','12')):
                logger.info('集团存根已收至 %s，本次接收 %s 张',record['period'],transferred)
        db.execute('UPDATE intake SET central_at=? WHERE id=?',(ctx.now,intake.PORTFOLIO))
        logger.info('已归档 %d 本地区交接簿',count)


@get('/archives/center')
def status(ctx):
    return office(ctx,'archive/status')


@get('/archives/center/books')
def catalog(ctx):
    return office(ctx,'archive/books',**ctx.data)


@get('/archives/center/books/<key>')
def read(ctx, key):
    return office(ctx,'archive/find',book_id=key)


@post('/archives/center/books/<key>/send')
def resend(ctx, key):
    return send(ctx,key)


@get('/archives/center/days')
def daily(ctx):
    return office(ctx,'archive/daily',**ctx.data)


@get('/archives/center/periods')
def monthly(ctx):
    return office(ctx,'archive/amounts',**ctx.data)


@get('/archives/center/reconcile')
def reconcile(ctx):
    items = office(ctx,'archive/check')
    local = {row['id']:row for row in ctx.rows('SELECT * FROM intake_book')}
    fields = ('ticket_gap','return_gap','difference','bank_gap','register_gap')
    differences = []
    for item in items:
        current = local.get(item['id'])
        item['bank_gap'] = item['bank']-item['ledger']
        item['register_gap'] = current['tickets']-item['tickets'] if current else None
        item['match'] = current is not None and not any(item.get(k) for k in fields)
        if not item['match']:
            differences.append(item)
    received = {row['id'] for row in items}
    absent = [key for key in local if key not in received]
    return {
        'books':len(local),'central':len(items),'missing':absent,'exceptions':differences,
        'matched':sum(1 for r in items if r['match']),'rows':items
    }
