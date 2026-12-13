"""客群维护与定向投放。只登记集团内部会籍权益。"""

import json
from datetime import date, timedelta
from infrastructure.runtime import BusinessError, encode
from infrastructure.transport import get, post
from services.marketing import campaigns


def construct(ctx, filters):
    clauses = ["c.status='active'"]
    params = []
    for field in ('tier', 'region', 'source', 'store_id', 'favorite_store'):
        if filters.get(field):
            clauses.append('c.' + field + '=?')
            params.append(filters[field])
    if filters.get('birthday_month'):
        clauses.append('substr(c.birthday,6,2)=?')
        params.append('%02d' % int(filters['birthday_month']))
    if filters.get('inactive_days'):
        cutoff = date.fromisoformat(ctx.today) - timedelta(days=int(filters['inactive_days']))
        clauses.append('coalesce(c.last_sale,c.joined_at)<?')
        params.append(cutoff.isoformat())
    if filters.get('joined_after'):
        clauses.append('c.joined_at>=?')
        params.append(filters['joined_after'])
    if filters.get('min_points'):
        clauses.append('c.points>=?')
        params.append(int(filters['min_points']))
    if filters.get('balance_below') is not None:
        clauses.append('c.balance<?')
        params.append(int(filters['balance_below']))
    if filters.get('min_spend'):
        clauses.append('c.lifetime_spend>=?')
        params.append(int(filters['min_spend']))
    if filters.get('visits'):
        clauses.append('c.lifetime_visits>=?')
        params.append(int(filters['visits']))
    if filters.get('category'):
        clauses.append(
            '''EXISTS (SELECT 1 FROM ticket t JOIN receipt_row r ON r.ticket_id=t.id
                       JOIN item i ON i.sku=r.sku WHERE t.member_id=c.id AND i.category=?)''')
        params.append(filters['category'])
    if filters.get('unused_coupons'):
        clauses.append(
            """EXISTS (SELECT 1 FROM coupon cp WHERE cp.member_id=c.id AND cp.status='issued')""")
    if filters.get('level_due'):
        clauses.append('EXISTS (SELECT 1 FROM grade_period g WHERE g.member_id=c.id AND g.until<=?)')
        params.append(filters['level_due'])
    if filters.get('ids'):
        clauses.append('c.id IN (SELECT value FROM json_each(?))')
        params.append(encode(filters['ids']))
    return 'SELECT c.* FROM customer c WHERE ' + ' AND '.join(clauses), params


def as_row(item):
    item['member_filter'] = json.loads(item['member_filter'])
    return item


def segment(ctx,key):
    return as_row(ctx.one('SELECT * FROM market_segment WHERE id=?', (key,), missing='客群不存在'))


@get('/segments')
def index(ctx):
    return ctx.page('SELECT * FROM market_segment WHERE store_id=?', (ctx.store_id,),
                    order='created_at DESC,id DESC',convert=as_row)


@post('/segments')
def create(ctx):
    title, = ctx.fields('title')
    key = ctx.serial('SG')
    ctx.db.execute(
        'INSERT INTO market_segment VALUES(?,?,?,?,?,?,?)',
        (key,title,ctx.store_id,encode(ctx.data.get('member_filter',{})),
         ctx.data.get('description'),ctx.data.get('operator','企划部'),ctx.now))
    return segment(ctx,key)


@get('/segments/<key>/members')
def contents(ctx,key):
    row = segment(ctx,key)
    query, params = construct(ctx,row['member_filter'])
    return ctx.page(query,params,order='id')


@post('/segments/preview')
def preview(ctx):
    query, params = construct(ctx,ctx.data.get('member_filter',{}))
    return ctx.one(
        '''SELECT COUNT(*) AS members,COUNT(DISTINCT store_id) AS stores,
                  SUM(lifetime_spend) AS lifetime_spend, SUM(points) AS points,
                  SUM(balance) AS balance, SUM(lifetime_visits) AS visits FROM (''' + query + ')',
        params
    )


@post('/segments/<key>/coupons')
def distribute(ctx,key):
    campaign_id, = ctx.fields('promotion_id')
    doc = segment(ctx,key)
    activity = campaigns.promotion(ctx,campaign_id)
    query, args = construct(ctx,doc['member_filter'])
    members = ctx.rows(query + ' ORDER BY id', args)
    if ctx.data.get('limit'):
        members = members[:int(ctx.data['limit'])]
    batch = ctx.serial('MD')
    sent = []
    skipped = []
    for person in members:
        try:
            cp = campaigns.issue(ctx,activity,person['id'],batch)
        except BusinessError as err:
            skipped.append({'member':person['id'],'reason':str(err)})
        else:
            sent.append(cp['code'])
    ctx.db.execute(
        'INSERT INTO market_delivery VALUES(?,?,?,?,?,?,?,?,?)',
        (batch,key,campaign_id,activity['name'],ctx.store_id,ctx.now,len(sent),len(skipped),'club'))
    return {'id':batch,'sent':sent,'skipped':skipped}


@get('/segments/<key>/history')
def deliveries(ctx,key):
    return ctx.page('SELECT * FROM market_delivery WHERE segment_id=?',(key,),
                    order='started_at DESC,id DESC')


@get('/segments/history/<key>')
def batch_stats(ctx,key):
    row = ctx.one('SELECT * FROM market_delivery WHERE id=?',(key,),missing='投放记录不存在')
    sales = ctx.one(
        '''SELECT count(*) AS used,COALESCE(SUM(t.net),0) AS sales,
           COALESCE(SUM(t.refunded),0) AS refunds
           FROM coupon c JOIN ticket t ON c.order_id=t.id WHERE c.source=?''',(key,))
    row.update(sales)
    row['use_bp'] = round(10000*row['used']/row['sent']) if row['sent'] else 0
    return row
