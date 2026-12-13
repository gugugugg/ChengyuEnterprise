"""前台册页。生效日期、包装号与店面价均以当地营业日为准。"""

import json
import unicodedata

from infrastructure.transport import get
from services.stock.book import available
from services.switchover.inbox import address


def code(value):
    return unicodedata.normalize('NFKC',str(value)).strip().upper()


def as_day(row,day):
    body=json.loads(row['body'])
    if row['family']=='item':
        for change in body.get('scheduled',[]):
            if change['effective']<day:
                body['price']=change['price']
                body['price_id']=change.get('id')
    elif row['family']=='campaign' and body['status']!='paused':
        body['status']='active'
        if day<body['starts']:
            body['status']='scheduled'
        if day>body['ends']:
            body['status']='expired'
    row['body']=body
    return row


def publication(ctx,desk,family,token,day,channel=None):
    sql='''SELECT c.*,t.channel,t.printed,t.factor,t.origin,t.assignment
           FROM till.reading_token t JOIN till.reading_card c
             ON c.desk=t.desk AND c.family=t.family AND c.object_id=t.object_id
           WHERE t.desk=? AND t.family=? AND t.token=? AND t.starts<=?
             AND (t.ends IS NULL OR t.ends>=?) AND c.starts<=?'''
    params=[desk,family,code(token),day,day,day]
    if channel:
        sql+=' AND t.channel=?'
        params.append(channel)
    sql+=' ORDER BY t.starts DESC,t.assignment DESC,c.starts DESC,c.revision DESC LIMIT 1'
    row=ctx.one(sql,params)
    if not row:
        return None
    row['factor']=float(row['factor'])
    return as_day(row,day)


def as_item(ctx,card):
    article=card['body'].copy()
    sku=card['local_no']
    article.update(
        id=sku,sku=sku,stock_milli=available(ctx,ctx.store['warehouse_id'],sku),
        scan_pack=float(card['factor']),edition=card['pack'],object_id=card['object_id'],
        local_revision=card['revision'],currency=article.get('currency') or ctx.store['currency'],
        active=bool(article.get('active',True)),weighted=bool(article.get('weighted')),
    )
    article.setdefault('cost',0)
    article.setdefault('list_price',article['price'])
    article.setdefault('tax_bp',0)
    return article


def issued(ctx,desk,family,day,numbers=None):
    sql='''SELECT c.* FROM till.reading_card c WHERE c.desk=? AND c.family=? AND c.starts<=?
           AND c.revision=(SELECT revision FROM till.reading_card v
             WHERE v.desk=c.desk AND v.family=c.family AND v.object_id=c.object_id AND v.starts<=?
             ORDER BY v.starts DESC,v.revision DESC LIMIT 1)'''
    values=[desk,family,day,day]
    if numbers:
        sql+=' AND c.local_no IN (SELECT value FROM json_each(?))'
        values.append(json.dumps(numbers))
    return sql,values


@get('/editions/cards')
def cards(ctx):
    desk,family=address(ctx)
    day=ctx.data.get('as_of',ctx.today)
    sql,args=issued(ctx,desk,family,day)
    for field in ('local_no','section','state','object_id','pack'):
        if ctx.data.get(field):
            sql+=' AND c.'+field+'=?'
            args.append(ctx.data[field])
    if ctx.data.get('q'):
        term='%'+ctx.data['q']+'%'
        sql+=' AND (c.local_no LIKE ? OR c.name LIKE ? OR c.object_id IN '
        sql+='(SELECT object_id FROM till.reading_token WHERE desk=? AND family=? AND token=?))'
        args.extend([term,term,desk,family,code(ctx.data['q'])])
    return ctx.page(sql,args,order='c.local_no,c.object_id',convert=lambda r:as_day(r,day))


@get('/editions/cards/<object_id>')
def archived(ctx,object_id):
    desk,family=address(ctx)
    args=(desk,family,object_id)
    editions=ctx.rows(
        '''SELECT * FROM till.reading_card WHERE desk=? AND family=? AND object_id=?
           ORDER BY starts DESC,revision DESC''',args)
    aliases=ctx.rows(
        '''SELECT * FROM till.reading_token WHERE desk=? AND family=? AND object_id=?
           ORDER BY channel,starts,assignment''',args)
    for item in editions:
        item['body']=json.loads(item['body'])
    return dict(object_id=object_id,editions=editions,aliases=aliases)


@get('/editions/lookup')
def query(ctx):
    token,=ctx.fields('code')
    desk,family=address(ctx)
    day=ctx.data.get('as_of',ctx.today)
    return publication(ctx,desk,family,token,day,ctx.data.get('channel'))


@get('/editions/validity')
def expiring(ctx):
    desk,family=address(ctx)
    start=ctx.data.get('from',ctx.today)
    end=ctx.data.get('to',start)
    sql='''SELECT t.*,c.local_no,c.name FROM till.reading_token t
           JOIN till.reading_card c ON c.desk=t.desk AND c.family=t.family AND c.object_id=t.object_id
           WHERE t.desk=? AND t.family=? AND t.ends BETWEEN ? AND ?
           AND c.revision=(SELECT max(revision) FROM till.reading_card v
               WHERE v.desk=c.desk AND v.family=c.family AND v.object_id=c.object_id)'''
    return ctx.page(sql,(desk,family,start,end),order='t.ends,t.token')
