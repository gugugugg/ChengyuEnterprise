"""询价从采购员工作簿发起。供方可直接回单，也可以填表后由采购内勤录入。"""

from dataclasses import fields
from datetime import datetime
from io import StringIO
import csv
import json

from foundation.sourcing import Preference, Quote
from infrastructure.runtime import BusinessError, encode
from infrastructure.transport import get, post
from services.planning import reviews, rules
from services.reporting import period, inventory
from services.stock import book, layout
from . import vendors


WEIGHTS = {'price':55,'delivery':15,'service':20,'credit':10}
CONTACT = ('invited','quoted','declined','withdrawn')
PREFERENCES = {mode.name.lower() for mode in Preference}
AMOUNTS = ('pack_cost','carriage','free_at','ship_per_pack','credit_left','deposit_per_case')
QUOTE_FIELDS = [field.name for field in fields(Quote) if field.name not in ('supplier','breaks')]


def entry(ctx, event):
    return ctx.one('SELECT * FROM sourcing_event WHERE id=?',(event,),missing='找不到询价单')


def open_for(ctx, event, *stages):
    row = entry(ctx,event)
    if row['stage'] not in stages:
        raise BusinessError('询价单目前不在该环节',409)
    return row


def audit(ctx, event, kind, line=None, ref=None, detail=None):
    ctx.db.execute(
        """INSERT INTO sourcing_issue(event_id,line,entity,ref,operator,stamp,description)
           VALUES(?,?,?,?,?,?,?)""",(event,line,kind,ref,rules.user(ctx),ctx.now,detail))


def requirement(ctx, event, number):
    return ctx.one('SELECT * FROM sourcing_need WHERE event_id=? AND line=?',
                   (event,int(number)),missing='询价行号不在本次范围内')


def material(ctx, event):
    return ctx.rows(
        """SELECT l.*,i.name,i.unit,i.size,i.brand,i.tax_bp,i.category,i.weighted,i.supplier,
                  i.sale_pack,i.barcode FROM sourcing_need l JOIN item i ON i.sku=l.sku
           WHERE event_id=? ORDER BY l.line""",(event,))


def company(ctx, event, supplier):
    return ctx.one(
        """SELECT p.*,s.name,s.terms,s.currency,s.lead_days,s.status,s.grade,s.freight_threshold
           FROM sourcing_party p JOIN vendor s ON s.id=p.supplier_id
           WHERE p.event_id=? AND p.supplier_id=?""",(event,supplier),missing='请先将供应商加入本次询价')


def send(ctx, event, supplier):
    vendor = vendors.vendor(ctx,supplier)
    if vendor['status']!='active':
        raise BusinessError('该供方暂不参与采购')
    ctx.db.execute(
        """INSERT INTO sourcing_party(event_id,supplier_id,duty,address,attended,invited)
           VALUES(?,?,?,?,0,?)
           ON CONFLICT(event_id,supplier_id) DO UPDATE SET
             invited=excluded.invited,declined=NULL,memo=NULL""",
        (event,supplier,vendor['contact'],vendor['address'],ctx.now))
    audit(ctx,event,'invite',ref=supplier)


def needed(ctx):
    if ctx.data.get('plan_id'):
        key = ctx.data['plan_id']
        head = reviews.active(ctx,key,'draft')
        selection = ctx.data.get('positions')
        lines = []
        for row in reviews.lines(ctx,key):
            if row['selection']!='include' or row['source']!='purchase':
                continue
            if selection and row['position'] not in selection:
                continue
            lines.append({
                'sku':row['sku'],'qty_milli':row['planned_milli'],'expected':row['expected'],
                'origin':row['position'],'baseline':row['price'],'notes':row['explanation']
            })
        return head['warehouse_id'],lines
    lines, = ctx.fields('lines')
    return layout.site_of(ctx),lines


@post('/sourcing/events')
def create(ctx):
    warehouse,requests = needed(ctx)
    if not requests:
        raise BusinessError('当前范围没有待询价的采购行')
    title = ctx.data.get('title') or ctx.today+' 常规询价'
    when = period.date_of(ctx.data.get('pricing_day') or ctx.today)
    preference = ctx.data.get('preference','low_cost')
    if preference not in PREFERENCES:
        raise BusinessError('请使用到仓成本、首批交付或资金占用口径')
    mode = ctx.data.get('mode','cost')
    weights = {**WEIGHTS,**ctx.data.get('weights',{})}
    key = ctx.serial('RFQ')
    ctx.db.execute(
        """INSERT INTO sourcing_event(id,warehouse_id,plan_id,title,category,stage,pricing_day,close_at,
               currency,preference,funding_bp,claim_tax,allow_extra,mode,weights,owner,created,revision)
           VALUES(?,?,?,?,?,'collecting',?,?,?,?,?,?,?,?,?,?,?,1)""",
        (key,warehouse,ctx.data.get('plan_id'),title,ctx.data.get('category'),when.isoformat(),
         ctx.data.get('close_at'),ctx.data.get('currency') or inventory.currency(ctx,warehouse),preference,
         int(ctx.data.get('funding_bp',350)),int(ctx.data.get('claim_tax',0)),int(ctx.data.get('allow_extra',1)),
         mode,encode(weights),rules.user(ctx),ctx.now))
    roster = set(ctx.data.get('suppliers',[]))
    for pos,row in enumerate(requests,1):
        stock = book.get_stock(ctx,warehouse,row['sku'])
        qty = book.quantity(stock,row['qty_milli'])
        expected = row.get('expected') or ctx.data.get('expected')
        maximum = row.get('max_units')
        reference = row.get('baseline',stock['cost'])
        ctx.db.execute(
            """INSERT INTO sourcing_need(event_id,line,sku,units,expected,max_units,ceiling,baseline,origin,notes)
               VALUES(?,?,?,?,?,?,?,?,?,?)""",
            (key,pos,stock['sku'],qty,expected,maximum,row.get('ceiling'),reference,row.get('origin'),row.get('notes')))
        if ctx.data.get('include_contracts'):
            own = ctx.value('SELECT supplier FROM item WHERE sku=?',(row['sku'],))
            if own:
                roster.add(own)
            for record in ctx.db.execute(
                """SELECT DISTINCT supplier_id FROM supply_term WHERE sku=? AND status='active'
                   AND start<=? AND end>=?""",(row['sku'],when.isoformat(),when.isoformat())):
                roster.add(record['supplier_id'])
    audit(ctx,key,'open',detail=title)
    for supplier in sorted(roster):
        send(ctx,key,supplier)
    return detail(ctx,key)


@get('/sourcing/events')
def index(ctx):
    query = """SELECT e.*,
               (SELECT count(*) FROM sourcing_need n WHERE n.event_id=e.id) AS requested,
               (SELECT count(*) FROM sourcing_party p WHERE p.event_id=e.id) AS parties,
               (SELECT count(*) FROM sourcing_party p WHERE p.event_id=e.id AND p.attended) AS answered
               FROM sourcing_event e WHERE 1=1"""
    terms = []
    for field in ('stage','category','warehouse_id','plan_id','owner','approver','mode','currency'):
        if ctx.data.get(field):
            query += ' AND e.'+field+'=?'
            terms.append(ctx.data[field])
    if ctx.data.get('q'):
        query += ' AND (e.id LIKE ? OR e.title LIKE ?)'
        terms.extend(['%'+ctx.data['q']+'%']*2)
    if ctx.data.get('supplier_id'):
        query += ' AND e.id IN (SELECT event_id FROM sourcing_party WHERE supplier_id=?)'
        terms.append(ctx.data['supplier_id'])
    return ctx.page(query,terms,order='e.created DESC,e.id DESC')


def bid_data(row):
    row['terms'] = json.loads(row['terms'])
    return row


def bids(ctx, event, history=False):
    query = """SELECT q.*,v.name,v.grade,v.contact,v.terms AS credit_days
               FROM sourcing_quote q JOIN vendor v ON q.supplier_id=v.id WHERE q.event_id=?"""
    if not history:
        query += " AND q.state='quoted'"
    return [bid_data(row) for row in ctx.rows(query+' ORDER BY q.line,q.supplier_id,q.version',(event,))]


@get('/sourcing/events/<event>')
def detail(ctx, event):
    row = entry(ctx,event)
    row['weights'] = json.loads(row['weights'])
    row['needs'] = material(ctx,event)
    row['parties'] = ctx.rows(
        """SELECT p.*,v.name,v.terms,v.region,v.grade,v.currency,
                  (SELECT count(*) FROM sourcing_quote q
                    WHERE q.event_id=p.event_id AND q.supplier_id=p.supplier_id AND q.state='quoted') AS offers
           FROM sourcing_party p JOIN vendor v ON p.supplier_id=v.id
           WHERE p.event_id=? ORDER BY p.supplier_id""",(event,))
    row['quotes'] = bids(ctx,event)
    row['decisions'] = ctx.rows(
        'SELECT * FROM sourcing_award WHERE event_id=? ORDER BY line',(event,))
    for decision in row['decisions']:
        decision['report'] = json.loads(decision['report'])
    return row


@get('/sourcing/events/<event>/history')
def history(ctx, event):
    entry(ctx,event)
    return {
        'event':event,'bids':bids(ctx,event,True),
        'activity':ctx.rows('SELECT * FROM sourcing_issue WHERE event_id=? ORDER BY seq',(event,))
    }


@post('/sourcing/events/<event>/invite')
def invite(ctx, event):
    open_for(ctx,event,'collecting')
    suppliers, = ctx.fields('suppliers')
    for company_id in suppliers:
        send(ctx,event,company_id)
    return detail(ctx,event)


def terms_for(row, party, item):
    terms = {
        'pack_milli':1000,'free_at':party['freight_threshold'] or 0,
        'tax_bp':item['tax_bp'],'terms_days':party['terms'],'dispatch_days':party['lead_days']
    }
    for name in QUOTE_FIELDS:
        if row.get(name) not in (None,''):
            value = row[name]
            if name.startswith('offer_'):
                value = period.date_of(value).isoformat()
            else:
                value = int(value)
            terms[name] = value
    if 'pack_cost' not in terms:
        raise BusinessError('请填入报价的每件含税价')
    terms['breaks'] = sorted(row.get('breaks') or [],key=lambda r:r['at_packs'])
    return terms


def write_bid(ctx, head, party, item, row):
    event = head['id']
    company_id = party['supplier_id']
    params = terms_for(row,party,item)
    code = ctx.serial('OF')
    key = (event,company_id,item['line'])
    version = ctx.value(
        'SELECT max(version) FROM sourcing_quote WHERE event_id=? AND supplier_id=? AND line=?',key,0)+1
    ctx.db.execute(
        """UPDATE sourcing_quote SET state='previous' WHERE event_id=? AND supplier_id=?
           AND line=? AND state='quoted'""",key)
    ctx.db.execute(
        """INSERT INTO sourcing_quote(id,event_id,supplier_id,line,version,bidder,terms,currency,
               published,comment,state) VALUES(?,?,?,?,?,?,?,?,?,?,'quoted')""",
        (code,*key,version,row.get('bidder') or party['duty'],encode(params),
         row.get('currency') or party['currency'],ctx.now,row.get('comment')))
    audit(ctx,event,'quote',item['line'],code,party['name']+' 第 %d 次报价'%version)
    return code


def receive(ctx, event, supplier, lines):
    head = open_for(ctx,event,'collecting')
    party = company(ctx,event,supplier)
    if party['declined']:
        raise BusinessError('该供方已谢绝本次询价，如有意向请重新邀请')
    if head['close_at'] and ctx.now>head['close_at']:
        raise BusinessError('本轮报价已截止')
    wanted = {r['line']:r for r in material(ctx,event)}
    written = []
    for row in lines:
        line = wanted.get(int(row['line']))
        if not line:
            raise BusinessError('回单的报价行号不在询价单内')
        written.append(write_bid(ctx,head,party,line,row))
    ctx.db.execute(
        'UPDATE sourcing_party SET attended=1 WHERE event_id=? AND supplier_id=?',(event,supplier))
    return {'event':event,'supplier_id':supplier,'records':written,'lines':len(written)}


@post('/sourcing/events/<event>/reply')
def reply(ctx, event):
    supplier,lines = ctx.fields('supplier_id','lines')
    return receive(ctx,event,supplier,lines)


@post('/sourcing/events/<event>/decline')
def decline(ctx, event):
    supplier,reason = ctx.fields('supplier_id','reason')
    open_for(ctx,event,'collecting')
    company(ctx,event,supplier)
    ctx.db.execute(
        """UPDATE sourcing_party SET attended=0,declined=?,memo=?
           WHERE event_id=? AND supplier_id=?""",(ctx.now,reason,event,supplier))
    audit(ctx,event,'decline',ref=supplier,detail=reason)
    return detail(ctx,event)


@post('/sourcing/events/<event>/withdraw')
def withdraw(ctx, event):
    open_for(ctx,event,'collecting')
    code,reason = ctx.fields('bid','reason')
    offer = ctx.one(
        """SELECT * FROM sourcing_quote WHERE id=? AND event_id=? AND state='quoted'""",
        (code,event),missing='查无有效报价')
    ctx.db.execute("UPDATE sourcing_quote SET state='withdrawn' WHERE id=?",(code,))
    audit(ctx,event,'withdraw',offer['line'],code,reason)
    return detail(ctx,event)


@post('/sourcing/events/<event>/contract-prices')
def existing(ctx, event):
    head = open_for(ctx,event,'collecting')
    key, = ctx.fields('supplier_id')
    party = company(ctx,event,key)
    lines = []
    for item in material(ctx,event):
        agreement = vendors.lookup(ctx,key,item['sku'],item['units'],head['pricing_day'])
        if not agreement:
            continue
        packs = agreement['pack'] or 1
        lines.append({
            'line':item['line'],'pack_cost':agreement['price']*packs,'pack_milli':1000*packs,
            'dispatch_days':agreement['delivery_days'] or party['lead_days'],'comment':agreement['id'],
            'offer_begins':agreement['start'],'offer_ends':agreement['end'],'minimum_milli':agreement['min_milli']
        })
    return receive(ctx,event,key,lines)
COLS = {
    'line':'行号','sku':'货号','name':'商品名称','unit':'单位','units':'需求量千分位',
    'expected':'最迟交货日','pack_milli':'每件含量千分位','pack_cost':'每件含税价','currency':'币种',
    'offer_begins':'报价开始','offer_ends':'报价截止','dispatch_days':'备货天数',
    'journey_days':'运输天数','terms_days':'账期','minimum_milli':'起订量千分位',
    'carriage':'运费','free_at':'包邮起点','tax_bp':'税率万分位','comment':'说明'
}


@get('/sourcing/events/<event>/form')
def export(ctx, event):
    supplier, = ctx.fields('supplier_id')
    firm = company(ctx,event,supplier)
    prior = {row['line']:row for row in bids(ctx,event) if row['supplier_id']==supplier}
    output = StringIO()
    printer = csv.writer(output)
    printer.writerow(COLS.values())
    for want in material(ctx,event):
        offer = prior.get(want['line'],{})
        form = {
            **want,'currency':firm['currency'],'terms_days':firm['terms'],'pack_milli':1000,
            'dispatch_days':firm['lead_days'],'comment':offer.get('comment'),**offer.get('terms',{})
        }
        printer.writerow([form.get(key) for key in COLS])
    return {'name':event+'_'+supplier+'.csv','text':output.getvalue()}


@post('/sourcing/events/<event>/file')
def import_form(ctx, event):
    supplier,raw = ctx.fields('supplier_id','text')
    requests = []
    for entry in csv.DictReader(StringIO(raw.lstrip('\ufeff'))):
        if not entry.get(COLS['pack_cost']):
            continue
        row = {key:entry[label].strip() for key,label in COLS.items() if entry.get(label)}
        requests.append(row)
    if not requests:
        raise BusinessError('表单中没有已填写价格的行')
    return receive(ctx,event,supplier,requests)
