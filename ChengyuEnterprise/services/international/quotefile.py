"""区域资金站的外汇通知表和收单室价牌。"""

from __future__ import annotations

import csv
from decimal import Decimal, InvalidOperation
from io import StringIO

from foundation.forex import spread
from infrastructure.runtime import BusinessError
from infrastructure.transport import get, post
from services.international import rates


COLUMNS={
    '日期':'date','营业日':'date','Day':'date','币别':'currency','外币':'currency','CCY':'currency',
    '中间价':'rate','兑换价':'rate','Rate':'rate','每':'scale','牌面':'scale','Per':'scale',
    '地区':'region','用途':'stream','编号':'ref','状态':'status','基准':'base'
}
NAMES={'人民币':'CNY','美元':'USD','日元':'JPY','日圆':'JPY','RMB':'CNY','US$':'USD','JP¥':'JPY'}
ALIASES={'合并':'report','营业':'retail','资金':'treasury','采购':'buying'}


def upload(ctx,key):
    return ctx.one('SELECT * FROM fx_upload WHERE id=?',(key,),missing='未找到汇率导入批次')


def unpack(raw,form):
    content=raw.lstrip('\ufeff')
    separator=form.get('separator') or ('\t' if '\t' in content.partition('\n')[0] else ',')
    sheet=csv.DictReader(StringIO(content),delimiter=separator)
    for pos,row in enumerate(sheet,1):
        values={COLUMNS.get(k.strip(),k.strip()):v.strip() for k,v in row.items() if k and v}
        yield {'pos':pos,'values':values,'text':separator.join(v or '' for v in row.values() if isinstance(v,str))}


def convert(form,values):
    key=values.get('currency','').upper()
    code=rates.notation(NAMES.get(key,key))
    day=values.get('date') or form.get('date')
    if day and '/' in day:
        y,m,d=day.split('/')
        day='%04d-%02d-%02d'%(int(y),int(m),int(d))
    else:
        day=rates.as_day(day)
    stream=values.get('stream') or form.get('stream','retail')
    stream=ALIASES.get(stream,stream)
    region=values.get('region') or form.get('region','*')
    other=NAMES.get(values.get('base'),values.get('base','CNY'))
    scale=int(values.get('scale') or form.get('scale',1))
    digits=Decimal(values['rate'].replace(',',''))
    if other==code:
        price=Decimal(scale)/digits
    else:
        price=digits/scale
    return {
        'date':day,'currency':code,'region':region,'stream':stream,'rate':rates.amount(price),
        'scale':scale,'base':other,'reference':values.get('ref')
    }


@post('/fx/imports/preview')
def preview(ctx):
    raw,=ctx.fields('text')
    rows=[]
    seen=set()
    for item in unpack(raw,ctx.data):
        line={'position':item['pos'],'original':item['text'],'status':'ready','message':''}
        try:
            entry=convert(ctx.data,item['values'])
            line.update(entry)
            rates.market(entry)
            key=(entry['currency'],entry['date'],entry['region'])
            if key in seen:
                line.update(status='repeat',message='本表已有同日同地区报价')
            seen.add(key)
        except (ValueError,TypeError,KeyError,InvalidOperation,ArithmeticError,BusinessError) as error:
            line.update(status='invalid',message='无法转入 '+str(error))
        rows.append(line)
    return {'source':ctx.data.get('source','区域资金站'),'rows':rows,
            'valid':sum(r['status']=='ready' for r in rows),'count':len(rows)}


@post('/fx/imports')
def receive(ctx):
    sheet=preview(ctx)
    key=ctx.serial('IMX')
    ctx.db.execute(
        """INSERT INTO fx_upload(id,source,recorded,actor,filename,received,approved,memo,state)
           VALUES(?,?,?,?,?,?,0,?,'draft')""",
        (key,sheet['source'],ctx.now,rates.user(ctx),ctx.data.get('filename'),sheet['count'],ctx.data.get('note')))
    ctx.db.executemany(
        """INSERT INTO fx_upload_row(upload,position,original,day,currency,region,base,stream,scale,
           market,status,explanation) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
        [(key,row['position'],row['original'],row.get('date'),row.get('currency'),row.get('region'),
          row.get('base'),row.get('stream'),row.get('scale'),row.get('rate'),row['status'],row['message'])
         for row in sheet['rows']])
    rates.note(ctx,'import',key,'receive',data={'rows':sheet['count'],'valid':sheet['valid']})
    return detail(ctx,key)


@get('/fx/imports')
def history(ctx):
    sql='SELECT * FROM fx_upload WHERE 1=1'
    args=[]
    for field in ('state','source','actor'):
        if ctx.data.get(field):
            sql+=' AND '+field+'=?'
            args.append(ctx.data[field])
    return ctx.page(sql,args,order='recorded DESC,id')


@get('/fx/imports/<key>')
def detail(ctx,key):
    doc=upload(ctx,key)
    doc['rows']=ctx.rows('SELECT * FROM fx_upload_row WHERE upload=? ORDER BY position',(key,))
    doc['pending']=sum(row['status']=='ready' for row in doc['rows'])
    return doc


@post('/fx/imports/<key>/correct')
def correct(ctx,key):
    upload(ctx,key)
    pos,=ctx.fields('position')
    row=ctx.one('SELECT * FROM fx_upload_row WHERE upload=? AND position=?',(key,pos),missing='没有该行')
    if row['assigned']:
        raise BusinessError('已发布的报价请通过新通知修订')
    if ctx.data.get('skip'):
        ctx.db.execute("UPDATE fx_upload_row SET status='skipped' WHERE upload=? AND position=?",(key,pos))
    else:
        entry={**row,'date':row['day'],**ctx.data}
        code,day,region,stream=rates.market(entry)
        price=rates.amount(entry.get('rate',row['market']))
        ctx.db.execute(
            """UPDATE fx_upload_row SET day=?,currency=?,region=?,stream=?,market=?,
               status='ready',explanation=NULL WHERE upload=? AND position=?""",
            (day,code,region,stream,price,key,pos))
    rates.note(ctx,'import',key,'correct',ctx.data.get('note'),{'row':pos})
    return detail(ctx,key)


@post('/fx/imports/<key>/publish')
def submit(ctx,key):
    document=detail(ctx,key)
    picked=ctx.data.get('positions')
    n=0
    for item in document['rows']:
        if item['status']!='ready' or (picked and item['position'] not in picked):
            continue
        record=rates.publish(ctx,{
            'currency':item['currency'],'rate':item['market'],'region':item['region'],'stream':item['stream'],
            'date':item['day'],'source':document['source'],'reference':key+'-'+str(item['position'])
        },upload=key)
        ctx.db.execute(
            "UPDATE fx_upload_row SET assigned=?,status='published' WHERE upload=? AND position=?",
            (record['id'],key,item['position']))
        n+=1
    count=document['approved']+n
    ctx.db.execute('UPDATE fx_upload SET approved=?,posted=?,state=? WHERE id=?',
                   (count,ctx.now,'posted' if n==document['pending'] else 'partial',key))
    rates.note(ctx,'import',key,'publish',data={'count':n,'approved':count})
    return detail(ctx,key)


@get('/fx/imports/<key>/archive')
def export(ctx,key):
    doc=detail(ctx,key)
    output=StringIO()
    writer=csv.writer(output)
    # 「每」只管印在牌头。下一站的柜员照着牌头读，进账不再动小数点。
    writer.writerow(['日期','币别','地区','用途','每','中间价','状态','编号'])
    for row in doc['rows']:
        if row['assigned']:
            writer.writerow([row['day'],row['currency'],row['region'],row['stream'],row['scale'],
                             row['market'],row['status'],row['assigned']])
    return {'name':key+'.csv','text':output.getvalue(),'source':doc['source'],'rows':doc['approved']}
def dealer_row(ctx,code,day,buy,sell):
    quote=rates.board(ctx,code,day)
    current=rates.board(ctx,ctx.store['currency'],day)
    if code==ctx.store['currency']:
        board={'buy':'1.000000','sell':'1.000000','mid':'1.000000'}
    else:
        cross=rates.amount(Decimal(quote['rate'])/Decimal(current['rate']))
        board=spread(cross,buy,sell)
    size=100 if code=='JPY' else 1
    return {
        'currency':code,'unit':size,'quote_id':quote['id'],'valid_from':quote['date'],'mid':board['mid'],
        'bid':board['buy'],'ask':board['sell'],'customer_buy':rates.amount(Decimal(board['sell'])*size),
        'customer_sell':rates.amount(Decimal(board['buy'])*size)
    }


@post('/fx/publications/preview')
def price_card(ctx):
    day=rates.as_day(ctx.data.get('date') or ctx.today)
    buy=int(ctx.data.get('buy_bp',35))
    sell=int(ctx.data.get('sell_bp',45))
    channel=ctx.data.get('channel','cash')
    return {
        'store_id':ctx.store_id,'date':day,'currency':ctx.store['currency'],
        'channel':channel,'buy_bp':buy,'sell_bp':sell,'source':ctx.data.get('source','门店外币牌'),
        'lines':[dealer_row(ctx,code,day,buy,sell) for code in rates.DISPLAY]
    }


@post('/fx/publications')
def write(ctx):
    card=price_card(ctx)
    newest=ctx.value(
        'SELECT MAX(version) FROM fx_publication WHERE store_id=? AND date=? AND channel=?',
        (ctx.store_id,card['date'],card['channel']),0)
    key=ctx.serial('PB')
    ctx.db.execute(
        """INSERT INTO fx_publication(id,store_id,date,currency,version,source,channel,buy_bp,sell_bp,
           state,operator,created) VALUES(:id,:store_id,:date,:currency,:version,:source,:channel,
           :buy_bp,:sell_bp,'draft',:operator,:created)""",
        {**card,'id':key,'version':newest+1,'operator':rates.user(ctx),'created':ctx.now})
    ctx.db.executemany(
        """INSERT INTO fx_board_entry(publication,currency,quote_id,mid,bid,ask,unit,customer_buy,
           customer_sell,valid_from) VALUES(:key,:currency,:quote_id,:mid,:bid,:ask,:unit,
           :customer_buy,:customer_sell,:valid_from)""",({'key':key,**r} for r in card['lines']))
    rates.note(ctx,'publication',key,'print',data={'version':newest+1})
    return read(ctx,key)


@get('/fx/publications')
def issues(ctx):
    sql='SELECT * FROM fx_publication WHERE store_id=?'
    args=[ctx.store_id]
    for column in ('date','state','channel'):
        if ctx.data.get(column):
            sql+=' AND '+column+'=?'
            args.append(ctx.data[column])
    return ctx.page(sql,args,order='date DESC,version DESC,created DESC')


@get('/fx/publications/<key>')
def read(ctx,key):
    card=ctx.one('SELECT * FROM fx_publication WHERE id=?',(key,),missing='找不到这张门店牌')
    card['lines']=ctx.rows('SELECT * FROM fx_board_entry WHERE publication=? ORDER BY currency',(key,))
    title=[
        ctx.site.stores[card['store_id']]['name']+'  外币服务',
        card['date']+'  第'+str(card['version'])+'版',
        '外币单位      会员卖出     会员买入      结算币种'
    ]
    for row in card['lines']:
        if row['currency']!=card['currency']:
            title.append('%3d %s   %12s  %12s  %s'%(
                row['unit'],row['currency'],row['customer_sell'],row['customer_buy'],card['currency']))
    title+=['经办 '+card['operator'],'复核 '+(card['reviewer'] or '____________')]
    card['text']='\n'.join(title)
    return card


@post('/fx/publications/<key>/approve')
def approve(ctx,key):
    card=read(ctx,key)
    if card['state']!='draft':
        raise BusinessError('请选取待复核牌价')
    ctx.db.execute(
        """UPDATE fx_publication SET state='archived',retired=? WHERE store_id=? AND date=?
           AND state='published'""",(ctx.now,card['store_id'],card['date']))
    ctx.db.execute(
        "UPDATE fx_publication SET state='published',reviewed=?,reviewer=? WHERE id=?",
        (ctx.now,rates.user(ctx),key))
    rates.note(ctx,'publication',key,'approve',ctx.data.get('note'))
    return read(ctx,key)


@post('/fx/publications/<key>/withdraw')
def stop(ctx,key):
    reason,=ctx.fields('reason')
    card=read(ctx,key)
    ctx.db.execute(
        "UPDATE fx_publication SET state='withdrawn',retired=?,reason=? WHERE id=?",(ctx.now,reason,key))
    rates.note(ctx,'publication',key,'withdraw',reason)
    return read(ctx,key)


@get('/fx/display')
def current(ctx):
    day=ctx.data.get('date',ctx.today)
    kind=ctx.data.get('channel','cash')
    row=ctx.one(
        """SELECT * FROM fx_publication WHERE store_id=? AND channel=? AND date<=?
           AND state='published' ORDER BY date DESC,version DESC LIMIT 1""",
        (ctx.store_id,kind,day),missing='该柜台尚未挂牌')
    return read(ctx,row['id'])
