"""集团牌价簿。每一条报价表示一个外币主单位可兑换的人民币元数。"""

from __future__ import annotations

from contextlib import closing
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from zoneinfo import ZoneInfo
import json

from foundation import bridge, forex
from resources.exchange import TENDER, DISPLAY, PER_UNIT, UNITS
from infrastructure.runtime import BusinessError, open_database, install, encode
from infrastructure.transport import get,post


MARKETS={'retail':'营业牌价','treasury':'资金清算','buying':'采购订货','report':'合并报表'}
SIX=Decimal('0.000001')
UNIT=Decimal('1.000000')
BASE='CNY'
BASE_QUOTE={'id':'P00','date':'1999-01-01','market':'local','currency':BASE,'version':1,
            'base':BASE,'source':'集团本位币','rate':'1.000000','bid':'1.000000','ask':'1.000000'}


def amount(raw):
    try:
        value=Decimal(str(raw)).quantize(SIX,rounding=ROUND_HALF_UP)
    except (ValueError,InvalidOperation) as failure:
        raise BusinessError('汇率应填写数字') from failure
    if value<=0:
        raise BusinessError('汇率应为正数')
    return format(value,'f')


def as_day(value):
    try:
        return date.fromisoformat(value).isoformat()
    except (TypeError,ValueError) as failure:
        raise BusinessError('请按年、月、日填写生效日期') from failure


def user(ctx):
    return ctx.data.get('operator','资金中心')


def note(ctx,entity,key,action,memo=None,data=None):
    ctx.db.execute(
        '''INSERT INTO fx_log(store_id,entity,moment,operator,action,ref,memo,payload)
           VALUES(?,?,?,?,?,?,?,?)''',(ctx.store_id,entity,ctx.now,user(ctx),action,key,memo,encode(data or {})))


def notation(code):
    code=str(code).strip().upper()
    if code not in UNITS:
        raise BusinessError('本公司未开通 '+code+' 结算')
    return code


def pair(currency,source,target):
    if currency not in (source,target):
        raise BusinessError('请按本次交易的付款、收款币别办理')


def opening(date,year,month,code):
    shift=12*(year-date.year)+month-date.month
    if shift==0:
        return PER_UNIT[code]
    if code=='JPY':
        change=Decimal((shift*67+month*31)%870-460)/100000
    else:
        change=Decimal((shift*11+month*17)%67-31)/100
    return amount(Decimal(PER_UNIT[code])+change)


def defaults(db,site):
    today=site.clock.local().date()
    if db.execute("SELECT 1 FROM fx_quote WHERE source='开账汇率簿'").fetchone():
        return
    series=[]
    for code in ('USD','JPY'):
        for n in range(38,-1,-1):
            year,month=divmod(today.year*12+today.month-1-n,12)
            first=date(year,month+1,1).isoformat()
            mid=opening(today,year,month+1,code)
            series.append(('OPN'+first.replace('-','')+code,code,first,mid,mid,mid,first+'T00:00:00+08:00'))
    db.executemany(
        """INSERT INTO fx_quote(id,currency,date,region,stream,source,rate,bid,ask,issued,author,version,status)
           VALUES(?,?,?,'*','retail','开账汇率簿',?,?,?,?,'集团资金处',1,'published')""",series)


def setup(site):
    with closing(open_database(site.master)) as db:
        install(db,'exchange_rates.sql')
        install(db,'currency_desk.sql')
        install(db,'cross_region.sql')
        from . import partners
        with db:
            db.execute('BEGIN')
            defaults(db,site)
            partners.open_accounts(db,site)


def item(ctx,key):
    if key==BASE_QUOTE['id']:
        return BASE_QUOTE.copy()
    return ctx.one('SELECT * FROM fx_quote WHERE id=?',(key,),missing='没有这份汇率通知')


def board(ctx,currency,on=None,region=None,stream='retail'):
    key=notation(currency)
    if key==BASE:
        return BASE_QUOTE.copy()
    day=on or ctx.today
    region=region or ctx.store['region']
    quote=ctx.one(
        """SELECT * FROM fx_quote WHERE currency=? AND date<=? AND status='published'
           AND region IN (?, '*') AND stream IN (?, 'retail')
           ORDER BY (stream=?) DESC,(region=?) DESC,date DESC,seq DESC LIMIT 1""",
        (key,day,region,stream,stream,region))
    if not quote:
        raise BusinessError('未找到 '+day+' 可用的 '+key+' 牌价')
    return quote


def market(form):
    code=notation(form['currency'])
    if code==BASE:
        raise BusinessError('本位币不需要单独维护牌价')
    stream=form.get('stream','retail')
    if stream not in MARKETS:
        raise BusinessError('请选择可用的汇率用途')
    day=as_day(form['date'])
    region=form.get('region') or '*'
    if region!='*' and region not in TENDER:
        raise BusinessError('请选择发布地区')
    return code,day,region,stream


def publish(ctx,form,*,upload=None):
    code,day,region,stream=market(form)
    rate=amount(form['rate'])
    previous=ctx.one(
        '''SELECT * FROM fx_quote WHERE currency=? AND date=? AND region=? AND stream=?
           ORDER BY version DESC LIMIT 1''',(code,day,region,stream))
    number=previous['version']+1 if previous else 1
    key=ctx.serial('FX')
    if form.get('status')=='draft':
        status='draft'
    else:
        status='published'
    if status=='published' and previous and previous['status']=='published':
        ctx.db.execute(
            "UPDATE fx_quote SET status='superseded',retired=? WHERE id=?",(ctx.now,previous['id']))
    ctx.db.execute(
        '''INSERT INTO fx_quote(id,currency,date,region,stream,source,source_ref,rate,bid,ask,
           issued,author,version,status,batch,supersedes,reason)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
        (key,code,day,region,stream,form.get('source','柜台录入'),form.get('reference'),rate,
         amount(form.get('bid') or rate),amount(form.get('ask') or rate),
         ctx.now,user(ctx),number,status,upload,previous and previous['id'],form.get('reason')))
    note(ctx,'rate',key,status,form.get('reason'),{'date':day,'currency':code,'rate':rate})
    return item(ctx,key)


@get('/fx/rates')
def rates(ctx):
    sql='SELECT * FROM fx_quote WHERE 1=1'
    args=[]
    for column in ('currency','date','source','region','stream','batch','status','base'):
        if ctx.data.get(column):
            sql+=' AND '+column+'=?'
            args.append(ctx.data[column])
    if not ctx.data.get('status') and not ctx.data.get('history'):
        sql+=" AND status='published'"
    if ctx.data.get('from'):
        sql+=' AND date>=?'
        args.append(ctx.data['from'])
    if ctx.data.get('to'):
        sql+=' AND date<=?'
        args.append(ctx.data['to'])
    return ctx.page(sql,args,order='date DESC,seq DESC')


@post('/fx/rates')
def issue(ctx):
    ctx.fields('currency','date','rate')
    return publish(ctx,ctx.data)


@get('/fx/rates/<key>')
def detail(ctx,key):
    row=item(ctx,key)
    row['history']=ctx.rows(
        '''SELECT id,date,version,source,issued,author,rate,reason,status FROM fx_quote
           WHERE currency=? AND region=? AND date=? AND stream=? ORDER BY seq''',
        (row['currency'],row.get('region','*'),row['date'],row.get('stream','retail')))
    row['documents']=ctx.rows(
        'SELECT id,store_id,month,status,net,cny_net FROM fx_register WHERE rate_id=? ORDER BY created_at',(key,))
    return row


@post('/fx/rates/<key>/publish')
def activate(ctx,key):
    row=item(ctx,key)
    if row['status']!='draft':
        raise BusinessError('该报价不是草稿')
    if row['supersedes']:
        ctx.db.execute("UPDATE fx_quote SET status='superseded',retired=? WHERE id=?",(ctx.now,row['supersedes']))
    ctx.db.execute("UPDATE fx_quote SET status='published',issued=? WHERE id=?",(ctx.now,key))
    note(ctx,'rate',key,'publish',ctx.data.get('reason'))
    return item(ctx,key)


@post('/fx/rates/<key>/withdraw')
def withdraw(ctx,key):
    reason,=ctx.fields('reason')
    row=item(ctx,key)
    if row['status'] not in ('draft','published'):
        raise BusinessError('旧版本请在修订台查询')
    ctx.db.execute("UPDATE fx_quote SET status='withdrawn',retired=?,reason=? WHERE id=?",(ctx.now,reason,key))
    note(ctx,'rate',key,'withdraw',reason)
    return item(ctx,key)


@get('/fx/board')
def daily(ctx):
    day=as_day(ctx.data.get('date') or ctx.today)
    region=ctx.data.get('region',ctx.store['region'])
    stream=ctx.data.get('stream','retail')
    rows=[]
    for code,name in DISPLAY.items():
        row=board(ctx,code,day,region,stream)
        rows.append({**row,'name':name,'minor':UNITS[code],'carried':code!=BASE and row['date']<day})
    return {'date':day,'region':region,'stream':stream,'currency':TENDER[region],'base':BASE,'rates':rows}


@get('/fx/log')
def log(ctx):
    sql='SELECT * FROM fx_log WHERE 1=1'
    args=[]
    for col in ('ref','entity','operator','store_id','action'):
        if ctx.data.get(col):
            sql+=' AND '+col+'=?'
            args.append(ctx.data[col])
    return ctx.page(sql,args,order='seq DESC',convert=lambda r:{**r,'payload':json.loads(r['payload'])})
def pair_rates(ctx,form):
    source=notation(form['source'])
    target=notation(form.get('target',ctx.store['currency']))
    stream=form.get('stream','retail')
    on=as_day(form.get('date') or ctx.today)
    region=form.get('region') or ctx.store['region']
    left=board(ctx,source,on,region,stream)
    right=board(ctx,target,on,region,stream)
    side=form.get('side','mid')
    if side=='mid' or source==target:
        x,y=left['rate'],right['rate']
    elif side=='buy':
        x,y=left['bid'],right['ask']
    elif side=='sell':
        x,y=left['ask'],right['bid']
    else:
        raise BusinessError('请选择买入、卖出或中间价')
    return {
        'source':source,'target':target,'source_rate':x,'target_rate':y,
        'source_ref':left['id'],'target_ref':right['id'],'date':on,'side':side,
        'market':stream,'rate':amount(Decimal(x)/Decimal(y))
    }


def quote(ctx,form):
    pricing=pair_rates(ctx,form)
    terms={key:pricing[key] for key in ('source','target','source_rate','target_rate')}
    params={name:int(form[name]) for name in ('fee_bp','minimum','maximum','fixed','cash_step','recovery_bp')
            if form.get(name) is not None}
    params.update({k:form[k] for k in ('rounding','inclusive','refund') if k in form})
    details=forex.fee_quote(int(form['amount']),**terms,**params)
    return {**pricing,**details}


@post('/fx/convert')
def convert(ctx):
    ctx.fields('source','amount')
    return quote(ctx,ctx.data)


@post('/fx/convert-lines')
def convert_list(ctx):
    rows,=ctx.fields('lines')
    total=int(ctx.data.get('opening',0))
    summaries={}
    statements=[]
    for i,line in enumerate(rows,1):
        form={**ctx.data,**line}
        result=quote(ctx,form)
        key=result['source']
        entry=summaries.setdefault(key,{'currency':key,'amount':0,'rows':0,'credited':0,'fees':0})
        entry['rows']+=1
        entry['amount']+=result['amount']
        entry['fees']+=result['fee']
        entry['credited']+=result['credited']
        total+=result['credited']
        statements.append({**result,'line':i,'ref':line.get('ref'),'balance':total})
    return {
        'currency':ctx.data.get('target',ctx.store['currency']),'summary':list(summaries.values()),
        'lines':statements,'balance':total,'fees':sum(x['fee'] for x in statements)
    }


@get('/fx/trend')
def trend(ctx):
    source,=ctx.fields('currency')
    currency=notation(source)
    region=ctx.data.get('region',ctx.store['region'])
    end=date.fromisoformat(ctx.data.get('to',ctx.today))
    first=date.fromisoformat(ctx.data['from']) if ctx.data.get('from') else end-timedelta(days=29)
    on=first
    values=[]
    prior=None
    while on<=end:
        day=on.isoformat()
        row=board(ctx,currency,day,region,ctx.data.get('stream','retail'))
        rate=Decimal(row['rate'])
        movements={
            'change':f'{rate-prior:.6f}' if prior else None,
            'change_bp':int((rate/prior-1)*10000) if prior else None
        }
        values.append({'day':day,'id':row['id'],'rate':row['rate'],'quoted':row['date'],**movements})
        prior=rate
        on+=timedelta(days=1)
    if not values:
        raise BusinessError('请选择有报价的日期范围')
    levels=[Decimal(v['rate']) for v in values]
    return {
        'currency':currency,'start':values[0]['rate'],'end':values[-1]['rate'],
        'highest':str(max(levels)),'lowest':str(min(levels)),
        'average':amount(sum(levels)/len(values)),'days':len(values),'quotes':values
    }


def native_quotes(ctx,end,region=None,stream='retail'):
    rows=ctx.rows(
        """SELECT currency,region,rate,bid,ask,date,stream,version,id FROM fx_quote
           WHERE date<=? AND region IN (?, '*') AND stream IN (?, 'retail') AND status='published'
           ORDER BY date,seq""",(end[:10],region or ctx.store['region'],stream))
    return [{'currency':r['currency'],'mid':r['rate'],'buy':r['bid'],'sell':r['ask'],'source':r['id'],
             'effective':r['date'],'revision':r['version']} for r in rows]
