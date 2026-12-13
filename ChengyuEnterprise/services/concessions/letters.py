"""商户往来核对单。财务联、商户联可分别补印。"""

from base64 import b64encode
from collections import Counter, defaultdict
from datetime import timedelta
import json
from zlib import compress, decompress

from infrastructure.runtime import BusinessError, encode
from infrastructure.transport import get, post
from integrations.legacy.depstore import seller_report
from services.reporting import period
from services.work import documents
from . import office, payables, daily, closing


INDEX = '''id,store_id,start_date,through,due,currency,count,total,creator,created,title,encoding'''


def source_rows(ctx, period, tenant):
    args = [ctx.store_id,*period.values]
    query = """SELECT DISTINCT h.id FROM mall.mall_folio h JOIN mall.mall_day l ON l.folio=h.id
            WHERE h.store_id=? AND h.status='approved' AND h.business_date BETWEEN ? AND ?"""
    if tenant:
        query += ' AND l.tenant=?'
        args.append(tenant)
    posted = ctx.rows(query+' ORDER BY h.business_date,h.id',args)
    for paper in posted:
        document = daily.show(ctx,paper['id'])
        summary = closing.calculation(ctx,document)
        for record,line in zip(summary['lines'],document['rows']):
            if tenant and tenant!=line['tenant']:
                continue
            yield {
                **record['estimate'],'sheet':paper['id'],'serial':line['seq'],
                'invoice':paper['id'],'reported_payable':line['payable'],'seller':line['tenant'],
                'currency':document['currency'],'tax':line['tax'],'store':ctx.store_id,
                'variance':any(record['difference'].values())
            }


def ledger(ctx, options):
    span = period.selection(ctx,options)
    tenant = options.get('tenant')
    issued = payables.compile_book(ctx,{'as_of':span.end,'tenant':tenant})
    lines = list(source_rows(ctx,span,tenant))
    months = ctx.rows(
        """SELECT schedule FROM mall.mall_rent WHERE state='approved'
           AND month BETWEEN ? AND ? AND id IN (SELECT rent FROM mall.mall_share WHERE store_id=?)""",
        (span.start[:7],span.end[:7],ctx.store_id))
    intake = {
        **issued['posting'],'details':lines,'month_close':[json.loads(item['schedule']) for item in months]
    }
    profiles = list(issued['sellers'])
    known = {row['seller'] for row in profiles}
    for code in {line['seller'] for line in lines}-known:
        profiles.append(office.creditor(ctx,code))
    return seller_report.merchant_statement(intake,issued['settlement'],profiles,span.start)


def print_set(overview, key, options):
    printer = {
        'name':options.get('printer','商场会计室'),'columns':int(options.get('width',96)),
        'rows':int(options.get('lines',48)),'encoding':options.get('encoding','gb18030'),'feed':0
    }
    return seller_report.merchant_forms(
        overview,key,printer,options.get('copies'),options.get('show_source',False),options.get('footer'))


def contents(forms, encoding, tenant=None, copy=None):
    pages = []
    for record in forms['forms']:
        if tenant and record['seller']!=tenant:
            continue
        for page in record['pages']:
            if not copy or page['copy']==copy:
                pages.extend(page['rows'])
    return ('\r\n'.join(pages)+'\r\n').encode(encoding)


def report(ctx):
    statements = ledger(ctx,ctx.data)
    data = print_set(statements,ctx.store_id+'-'+ctx.today,ctx.data)
    raw = contents(data,ctx.data.get('encoding','gb18030'),ctx.data.get('tenant'),ctx.data.get('copy'))
    return documents.Sheet([
        ('seller','商户'),('title','名称'),('opening','期初'),('credit','增加'),('debit','抵减'),
        ('closing','期末'),('due','到期可付'),('restricted','暂缓')
    ],statements['summary'],{'count':data['count'],'pages':data['pages'],
                             'through':statements['through'],'totals':statements['totals']},raw,'prn')


@get('/mall/letters/preview')
def preview(ctx):
    return ledger(ctx,ctx.data)


@post('/mall/letters')
def compile(ctx):
    overview = ledger(ctx,ctx.data)
    key = ctx.serial('MLT')
    forms = print_set(overview,key,ctx.data)
    if not forms['count']:
        raise BusinessError('该期间没有商户往来')
    total = sum(row['closing'] for row in overview['summary'])
    title = ctx.data.get('title') or ctx.store['name']+' · 商户往来核对单'
    due = ctx.data.get('due') or (period.date_of(ctx.today)+timedelta(days=10)).isoformat()
    data = {'statement':overview,'forms':forms}
    ctx.db.execute(
        '''INSERT INTO mall.merchant_notice(id,store_id,start_date,through,due,currency,count,total,
           creator,created,title,encoding,selection,snapshot) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
        (key,ctx.store_id,overview['first'],overview['through'],due,ctx.store['currency'],forms['count'],
         total,office.clerk(ctx),ctx.now,title,ctx.data.get('encoding','gb18030'),
         encode(ctx.data),compress(encode(data).encode('utf-8'))))
    for index,(letter,summary) in enumerate(zip(forms['forms'],overview['summary']),1):
        ctx.db.execute(
            """INSERT INTO mall.merchant_letter(id,notice,tenant,opening,credit,debit,closing,
               due,held,sequence,pages,address,state) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,'made')""",
            (letter['ref'],key,summary['seller'],summary['opening'],summary['credit'],summary['debit'],
             summary['closing'],summary['due'],summary['restricted'],index,len(letter['pages']),
             summary['office']))
    office.log(ctx,'letters',key,'compile',title,body={'count':forms['count'],'ending':total})
    return batch(ctx,key)


@get('/mall/letters')
def register(ctx):
    query = 'SELECT '+INDEX+' FROM mall.merchant_notice WHERE store_id=?'
    args = [ctx.store_id]
    for name in ('creator','through','currency'):
        if ctx.data.get(name):
            query += ' AND '+name+'=?'
            args.append(ctx.data[name])
    if ctx.data.get('tenant'):
        query += ' AND id IN (SELECT notice FROM mall.merchant_letter WHERE tenant=?)'
        args.append(ctx.data['tenant'])
    return ctx.page(query,args,order='created DESC,id DESC')


def notice(ctx, key):
    return ctx.one('SELECT '+INDEX+' FROM mall.merchant_notice WHERE id=? AND store_id=?',
                   (key,ctx.store_id),missing='未登记这批对账函')


def original(ctx, key):
    value = ctx.value('SELECT snapshot FROM mall.merchant_notice WHERE id=?',(key,))
    return json.loads(decompress(value))


def replies(ctx, key):
    return ctx.rows(
        """SELECT a.letter AS ref,a.arrived AS day,a.signed,a.contact AS 'by',a.total AS amount,
                  a.dissent AS dispute,a.notes FROM mall.merchant_answer a
           JOIN mall.merchant_letter l ON a.letter=l.id WHERE l.notice=? ORDER BY a.arrived,a.id""",(key,))


@get('/mall/letters/<key>')
def batch(ctx, key):
    head = notice(ctx,key)
    dispatch = ctx.rows(
        'SELECT * FROM mall.merchant_letter WHERE notice=? ORDER BY sequence',(key,))
    letters = original(ctx,key)['forms']
    follow_up = seller_report.signed_returns(letters,replies(ctx,key),head['due'],
                                             ctx.data.get('as_of',ctx.today))
    states = {row['ref']:row for row in follow_up['details']}
    for letter in dispatch:
        letter['receipt'] = states[letter['id']]
    return {**head,'stats':follow_up['states'],'items':dispatch,'printed':letters['pages']}


@get('/mall/letters/<key>/download')
def download(ctx, key):
    head = notice(ctx,key)
    data = original(ctx,key)['forms']
    raw = contents(data,head['encoding'],ctx.data.get('tenant'),ctx.data.get('copy'))
    return {'name':key+'.prn','content':b64encode(raw).decode('ascii'),
            'encoding':head['encoding'],'bytes':len(raw)}


@get('/mall/letter/<key>')
def letter(ctx, key):
    form = ctx.one('SELECT * FROM mall.merchant_letter WHERE id=?',(key,),missing='未找到商户联')
    packet = original(ctx,form['notice'])
    form['overview'] = packet['statement']['accounts'][form['sequence']-1]
    form['pages'] = packet['forms']['forms'][form['sequence']-1]['pages']
    form['responses'] = ctx.rows(
        'SELECT * FROM mall.merchant_answer WHERE letter=? ORDER BY arrived,id',(key,))
    return form


@post('/mall/letter/<key>/mail')
def dispatch(ctx, key):
    carrier, = ctx.fields('carrier')
    record = letter(ctx,key)
    ctx.db.execute(
        """UPDATE mall.merchant_letter SET state='sent',postmark=?,address=?,carrier=? WHERE id=?""",
        (ctx.now,ctx.data.get('address',record['address']),carrier,key))
    office.log(ctx,'letter',key,'send','寄出商户联',tenant=record['tenant'],body={'delivery':carrier})
    return letter(ctx,key)


@post('/mall/letter/<key>/sign')
def receipt(ctx, key):
    signed,contact = ctx.fields('signed','contact')
    entry = letter(ctx,key)
    number = ctx.serial('MLR')
    total = ctx.data.get('amount')
    comment = ctx.data.get('dissent')
    state = 'received' if signed else 'unsigned'
    if signed and (comment or total is not None and total!=entry['closing']):
        state = 'question'
    ctx.db.execute(
        'INSERT INTO mall.merchant_answer VALUES(?,?,?,?,?,?,?,?,?,?)',
        (number,key,ctx.data.get('date',ctx.today),office.clerk(ctx),int(signed),contact,total,
         comment,ctx.data.get('memo'),ctx.data.get('signature')))
    ctx.db.execute('UPDATE mall.merchant_letter SET state=? WHERE id=?',(state,key))
    office.log(ctx,'letter',key,state,'商户回签',tenant=entry['tenant'],body={'amount':total})
    return letter(ctx,key)


@get('/mall/letter/<key>/difference')
def refresh(ctx, key):
    result = letter(ctx,key)
    scope = notice(ctx,result['notice'])
    values = {'tenant':result['tenant'],'from':scope['start_date'],'to':scope['through']}
    mailed = result['overview']
    fresh = ledger(ctx,values)
    current = next(iter(fresh['accounts']),{'journal':[],'overview':{}})
    def identify(sheet):
        return {(r['ref'],r['code'],r['source']):r for r in sheet['journal']}
    first = identify(mailed)
    second = identify(current)
    rows = []
    for tag in dict.fromkeys([*first,*second]):
        one = first.get(tag,{})
        two = second.get(tag,{})
        if one.get('change')!=two.get('change'):
            rows.append({'ref':tag[0],'kind':tag[1],'source':tag[2],
                         'earlier':one.get('change'),'later':two.get('change')})
    return {'id':key,'tenant':result['tenant'],'original':mailed['overview'],
            'current':current['overview'],'changes':rows}
