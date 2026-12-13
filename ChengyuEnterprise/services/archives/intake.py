"""区域开账。留存册按仓区、营业月入账，附带各店的盘点与终端日结。"""

import contextlib
import logging
from collections import Counter
from datetime import date

from infrastructure.runtime import install, open_database
from infrastructure.transport import get
from . import assortment, books, calendar, receiving, till


logger = logging.getLogger('intake')
PORTFOLIO = 'CY-REGIONAL'


def header(db):
    return db.execute('SELECT * FROM intake WHERE id=?',(PORTFOLIO,)).fetchone()


def initial(db, site):
    period = calendar.trading_span(site)
    with db:
        db.execute('BEGIN')
        db.execute(
            """INSERT INTO intake(id,start_date,finish_date,outlet_count,target,state,posted_at)
               VALUES(?,?,?,?,?,'receiving',?)""",
            (PORTFOLIO,period.start,period.end,len(site.stores),calendar.SIZE,site.clock.iso()))
        calendar.register(db,site,period.start)
        assortment.seed_campaigns(db,site,period)
    return header(db)


def interval(row):
    return calendar.Interval(date.fromisoformat(row['start_date']),date.fromisoformat(row['finish_date']))


def open_intake(site):
    with contextlib.closing(open_database(site.master)) as db:
        install(db,'archive.sql')
        record = header(db)
        if not record and site.profile!='full':
            return
        record = record or initial(db,site)
        if record['state']=='stored':
            return
        period = interval(record)
        directory = assortment.Directory(db,site,period)
        quotas = calendar.schedule(site,period,record['target'])
        stored = set(r[0] for r in db.execute('SELECT id FROM intake_book'))
    groups = calendar.catchment(site)
    logger.info('地区开业凭证 %s 至 %s，%d 张',period.start,period.end,record['target'])
    total = record['received']
    for zone,branches in groups.items():
        with site.connect(branches[0]['id']) as db:
            for idx,outlet in enumerate(branches[1:],1):
                db.execute(f'ATTACH DATABASE ? AS shop{idx}',(str(site.local_file(outlet['id'])),))
            for schema in ('main','wh','hub'):
                db.execute(f'PRAGMA {schema}.cache_size=-98304')
                db.execute(f'PRAGMA {schema}.synchronous=NORMAL')
            for seq,month in enumerate(period.parts('month'),1):
                key = zone+'-'+month.start[:7]
                if key in stored:
                    continue
                with db:
                    db.execute('BEGIN')
                    count = post(db,site,period,directory,quotas,zone,branches,month,key)
                total += count
                if seq%3==0 or month.last==period.last:
                    logger.info('已签收 %s，累计营业小票 %s',key,total)
    with site.connect('CN01') as db,db:
        db.execute('BEGIN')
        receiving.sign_opening(db,period.end)
        db.execute(
            """UPDATE intake SET approved_at=?,state='stored' WHERE id=?""",
            (site.clock.iso(),PORTFOLIO))
        logger.info('完成仓区交接，结转 %d 张营业凭证',total)


def post(db, site, period, directory, quotas, zone, branches, month, key):
    pages = books.Pages()
    membership = books.Membership()
    warehouse = receiving.WarehouseDaybook(db,month.first,month.last,branches[0],period.last,directory,key)
    for day in month:
        for seq,outlet in enumerate(branches):
            alias = 'till' if not seq else 'shop'+str(seq)
            work = calendar.Workday(outlet,day)
            amount = quotas[outlet['id'],day]
            till.receive_day(work,amount,directory,warehouse,membership,pages,key,alias)
    warehouse.write(pages)
    totals = {name:len(rows) for name,(query,rows) in pages.groups.items()}
    shifts = sum(amount for name,amount in totals.items() if name.endswith('.shift'))
    tickets = totals.get('ticket',0)
    db.execute(
        """INSERT INTO intake_book(id,intake_id,warehouse_id,period,tickets,refunds,shifts,customers,
                          positions,notes,accepted_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
        (key,PORTFOLIO,zone,month.start[:7],tickets,totals.get('refund',0),shifts,len(membership.monthly),
         totals.get('receipt_row',0),totals.get('goods_note',0),site.clock.iso()))
    pages.finish(db)
    membership.post(db)
    db.execute('UPDATE intake SET received=received+? WHERE id=?',(tickets,PORTFOLIO))
    return tickets


@get('/archives')
def status(ctx):
    row = ctx.one('SELECT * FROM intake ORDER BY posted_at DESC LIMIT 1')
    if not row:
        return {'profile':'sample','books':0,'state':'empty'}
    totals = ctx.one(
        """SELECT COUNT(*) AS books,SUM(tickets) AS tickets,SUM(shifts) AS shifts,
                  SUM(refunds) AS refunds,SUM(positions) AS positions,SUM(notes) AS receipts,
                  SUM(office_ref IS NOT NULL) AS transmitted FROM intake_book WHERE intake_id=?""",(row['id'],))
    return {'profile':'full',**row,**totals}


@get('/archives/books')
def books_list(ctx):
    sql = 'SELECT * FROM intake_book WHERE 1'
    args = []
    for option in ('warehouse_id','period'):
        if ctx.data.get(option):
            sql += ' AND '+option+'=?'
            args.append(ctx.data[option])
    return ctx.page(sql,args,order='period DESC,warehouse_id')


@get('/archives/books/<key>')
def read(ctx, key):
    book = ctx.one('SELECT * FROM intake_book WHERE id=?',(key,),missing='未找到交接簿')
    book['shops'] = ctx.rows(
        """SELECT store_id,currency,MIN(business_date) AS first,MAX(business_date) AS last,
             COUNT(*) AS days,SUM(tickets) AS tickets,SUM(refund_count) AS refunds,
             SUM(sales) AS sales,SUM(refunds) AS credits,SUM(tax) AS tax,SUM(cost) AS cost,
             SUM(sales-refunds) AS net,SUM(visits) AS visits
           FROM intake_day WHERE book_id=? GROUP BY store_id,currency ORDER BY store_id""",(key,))
    return book


@get('/archives/days')
def days(ctx):
    query = """SELECT *,sales-refunds AS net FROM intake_day WHERE store_id=?"""
    params = [ctx.store_id]
    for field,fragment in (('from','business_date>=?'),('to','business_date<=?'),('book_id','book_id=?')):
        if ctx.data.get(field):
            query += ' AND '+fragment
            params.append(ctx.data[field])
    return ctx.page(query,params,order='business_date DESC')


@get('/archives/shift-totals')
def slips(ctx):
    query = """SELECT t.*,t.incoming-t.outgoing-t.change AS net,
              s.operator,s.opened_at,s.closed_at FROM terminal_total t
              JOIN till.shift s ON s.id=t.shift_id WHERE t.store_id=?"""
    params = [ctx.store_id]
    for column in ('business_date','shift_id','method'):
        if ctx.data.get(column):
            query += ' AND t.'+column+'=?'
            params.append(ctx.data[column])
    return ctx.page(query,params,order='t.business_date DESC,t.shift_id,t.method')
