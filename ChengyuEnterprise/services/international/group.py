"""财务中台合并不同地区的月报。门店保留原签发记录，合并层另列调整。"""

from collections import defaultdict
from infrastructure.runtime import BusinessError
from infrastructure.regional import office
from infrastructure.transport import get,post
from services.international import rates,statements


def gather(ctx,period,zone=None):
    result=defaultdict(list)
    documents=ctx.rows(
        """SELECT * FROM fx_register WHERE month=? AND status!='cancelled'
           ORDER BY store_id,revision DESC""",(period,))
    for row in documents:
        outlet=ctx.site.stores[row['store_id']]
        if zone and zone not in ('*',outlet['region']):
            continue
        result[outlet['id']].append(row)
    return result


@get('/group/progress')
def schedule(ctx):
    month=ctx.data.get('month') or ctx.today[:7]
    area=ctx.data.get('region')
    summary=gather(ctx,month,area)
    rows=[]
    for key,branch in ctx.site.stores.items():
        if area and branch['region']!=area:
            continue
        reports=summary.get(key,[])
        item=reports[0] if reports else {}
        rows.append({
            'id':key,'name':branch['name'],'region':branch['region'],'currency':branch['currency'],
            'month':month,'register_id':item.get('id'),'method':item.get('method'),
            'status':item.get('status','not_started'),'cutoff':item.get('cutoff'),
            'confirmed':item.get('confirmed_at'),'exported':item.get('exported'),
            'tickets':item.get('tickets',0),'net':item.get('net',0),'cny_net':item.get('cny_net',0),
            'margin':item.get('cny_net',0)-item.get('cny_cost',0)-item.get('cny_tax',0)
        })
    signed=[r for r in rows if r['status']=='confirmed']
    return {
        'month':month,'shops':len(rows),'confirmed':len(signed),'outlets':rows,
        'outstanding':[r['id'] for r in rows if r['status']!='confirmed'],
        'transmitted':sum(bool(r['exported']) for r in signed),
        'cny_net':sum(r['cny_net'] for r in signed),'margin':sum(r['margin'] for r in signed),
        'tickets':sum(r['tickets'] for r in signed)
    }


def compile_lines(records):
    approach={r['method'] for r in records}
    values={
        'shops':len(records),'tickets':sum(r['tickets'] for r in records),
        'method':next(iter(approach)) if len(approach)==1 else 'mixed',
        'sales':sum(r['cny_sales'] for r in records),'credit':sum(r['cny_refunds'] for r in records),
        'net':sum(r['cny_net'] for r in records),'tax':sum(r['cny_tax'] for r in records),
        'cost':sum(r['cny_cost'] for r in records),'difference':sum(r['difference'] for r in records),
    }
    values['margin']=values['net']-values['tax']-values['cost']
    return values


@post('/group/preview')
def assemble(ctx):
    month,=ctx.fields('month')
    area=ctx.data.get('region') or '*'
    selected=ctx.data.get('branches')
    filings=gather(ctx,month,area)
    rows=[]
    rejected=[]
    for shop in selected or filings.keys():
        documents=filings.get(shop)
        if not documents:
            rejected.append({'store_id':shop,'reason':'尚未制作月结单'})
            continue
        row=documents[0]
        if row['status']!='confirmed':
            rejected.append({'store_id':shop,'reason':'尚未提交复核'})
        elif row['exported']:
            rejected.append({'store_id':shop,'reason':'已报送集团'})
        else:
            rows.append(row)
    return {'region':area,'month':month,'outlets':rows,'exceptions':rejected,**compile_lines(rows)}


@post('/group/consolidations')
def draw(ctx):
    plan=assemble(ctx)
    if not plan['outlets']:
        raise BusinessError('没有可以合并上报的月结单')
    key=ctx.serial('GC')
    ctx.db.execute(
        """INSERT INTO fx_consolidation(id,region,month,method,status,issued,author,shops,tickets,sales,
           credit,net,tax,cost,margin,difference,note) VALUES(:id,:region,:month,:method,'draft',:issued,
           :author,:shops,:tickets,:sales,:credit,:net,:tax,:cost,:margin,:difference,:note)""",
        {**plan,'id':key,'issued':ctx.now,'author':rates.user(ctx),'note':ctx.data.get('note')})
    ctx.db.executemany(
        '''INSERT INTO fx_consolidated(header,branch,register_id,currency,version,local_net,exchange_rate,
           cny_net,cny_tax,cny_cost) VALUES(:key,:store_id,:id,:currency,:revision,:net,:exchange_rate,
           :cny_net,:cny_tax,:cny_cost)''',
        ({'key':key,**record} for record in plan['outlets']))
    rates.note(ctx,'group',key,'create',data={'shops':plan['shops'],'margin':plan['margin']})
    return read(ctx,key)


@get('/group/consolidations')
def list_files(ctx):
    condition='SELECT * FROM fx_consolidation WHERE 1=1'
    values=[]
    for name in ('month','status','region','method','author','owner','central_ref'):
        if ctx.data.get(name):
            condition+=' AND '+name+'=?'
            values.append(ctx.data[name])
    return ctx.page(condition,values,order='month DESC,issued DESC,id DESC')


def header(ctx,key,*states):
    form=ctx.one('SELECT * FROM fx_consolidation WHERE id=?',(key,),missing='合并报送单不存在')
    if states and form['status'] not in states:
        raise BusinessError('请根据报送单当前状态办理')
    return form


def rows(ctx,key):
    return ctx.rows(
        '''SELECT c.*,r.status,r.revision,r.tickets,r.sales,r.refunds,r.cny_sales,r.cny_refunds,
                  r.difference,r.confirmed_at,r.method,r.net AS current_net,r.cutoff FROM fx_consolidated c
           JOIN fx_register r ON c.register_id=r.id WHERE c.header=? ORDER BY c.branch''',(key,))


@get('/group/consolidations/<key>')
def read(ctx,key):
    doc=header(ctx,key)
    doc['outlets']=rows(ctx,key)
    doc['history']=ctx.rows("SELECT * FROM fx_log WHERE ref=? AND entity='group' ORDER BY seq",(key,))
    regions={}
    for r in doc['outlets']:
        shop=ctx.site.stores[r['branch']]
        r['name']=shop['name']
        r['region']=shop['region']
        subtotal=regions.setdefault(r['region'],{
            'region':r['region'],'currency':r['currency'],'shops':0,'net':0,'cny_net':0,'cost':0,'margin':0
        })
        subtotal['shops']+=1
        subtotal['net']+=r['local_net']
        subtotal['cny_net']+=r['cny_net']
        subtotal['cost']+=r['cny_cost']
        subtotal['margin']+=r['cny_net']-r['cny_tax']-r['cny_cost']
    doc['regions']=list(regions.values())
    return doc


@post('/group/consolidations/<key>/omit')
def remove(ctx,key):
    header(ctx,key,'draft')
    shop,reason=ctx.fields('branch','reason')
    ctx.db.execute('DELETE FROM fx_consolidated WHERE header=? AND branch=?',(key,shop))
    remaining=rows(ctx,key)
    if not remaining:
        raise BusinessError('整批作废请办理取消')
    values=compile_lines(remaining)
    ctx.db.execute(
        '''UPDATE fx_consolidation SET shops=:shops,tickets=:tickets,sales=:sales,credit=:credit,
           net=:net,cost=:cost,tax=:tax,margin=:margin,method=:method WHERE id=:id''',{**values,'id':key})
    rates.note(ctx,'group',key,'omit',reason,{'branch':shop})
    return read(ctx,key)


@post('/group/consolidations/<key>/approve')
def review(ctx,key):
    header(ctx,key,'draft')
    for row in rows(ctx,key):
        if row['status']!='confirmed':
            raise BusinessError(row['branch']+' 尚未完成月结审批')
    ctx.db.execute("UPDATE fx_consolidation SET status='approved',reviewed=?,owner=? WHERE id=?",
                   (ctx.now,rates.user(ctx),key))
    rates.note(ctx,'group',key,'approve',ctx.data.get('note'))
    return read(ctx,key)


@post('/group/consolidations/<key>/cancel')
def cancel(ctx,key):
    header(ctx,key,'draft','approved')
    reason,=ctx.fields('reason')
    ctx.db.execute("UPDATE fx_consolidation SET status='cancelled',note=? WHERE id=?",(reason,key))
    rates.note(ctx,'group',key,'cancel',reason)
    return read(ctx,key)
@post('/group/consolidations/<key>/send')
def send(ctx,key):
    doc=header(ctx,key,'approved')
    filings=rows(ctx,key)
    documents=[statements.detail(ctx,r['register_id']) for r in filings]
    packet={**doc,'client_ref':key,'period':doc['month'],'operator':rates.user(ctx),'outlets':documents}
    result=office(ctx,'group/receive',**packet)
    ctx.db.execute(
        "UPDATE fx_consolidation SET status='sent',transmitted=?,central_ref=? WHERE id=?",
        (ctx.now,result['id'],key))
    ctx.db.executemany(
        'UPDATE fx_register SET exported=? WHERE id=?',[(ctx.now,r['register_id']) for r in filings])
    rates.note(ctx,'group',key,'send',data={'central':result['id'],'state':result['state']})
    return {**read(ctx,key),'acknowledgement':result}


def reflect(ctx,doc):
    key=doc['client_ref']
    status=doc['state']
    if status=='rejected':
        ctx.db.execute(
            'UPDATE fx_register SET exported=NULL WHERE id IN (SELECT register_id FROM fx_consolidated WHERE header=?)',
            (key,))
    ctx.db.execute('UPDATE fx_consolidation SET status=?,settled=? WHERE id=?',
                   (status,1 if status=='closed' else 0,key))
    rates.note(ctx,'group',key,'record',doc.get('memo'),{'state':status,'id':doc['id']})


@post('/group/consolidations/<key>/sync')
def poll(ctx,key):
    record=header(ctx,key)
    if not record['central_ref']:
        raise BusinessError('此单尚未发送')
    answer=office(ctx,'group/view',id=record['central_ref'])
    reflect(ctx,answer)
    return read(ctx,key)


@get('/group/consolidations/<key>/compare')
def compare(ctx,key):
    record=header(ctx,key)
    central=office(ctx,'group/view',id=record['central_ref'])
    expected=read(ctx,key)
    differences=[]
    for field in ('tickets','net','margin','shops','sales','tax','cost'):
        if expected[field]!=central[field]:
            differences.append({'field':field,'local':expected[field],'remote':central[field]})
    areas={r['branch']:r for r in expected['outlets']}
    for row in central['outlets']:
        original=areas.pop(row['store_id'],{})
        for field in ('cny_net','cny_tax','cny_cost','register_id','currency'):
            if original.get(field)!=row[field]:
                differences.append({'branch':row['store_id'],'field':field,
                                    'local':original.get(field),'remote':row[field]})
    for branch in areas:
        differences.append({'branch':branch,'field':'missing'})
    return {'id':key,'central_ref':central['id'],'differences':differences,'agrees':not differences}


def query(ctx,endpoint,**form):
    return office(ctx,'group/'+endpoint,**{**ctx.data,**form})


@get('/group/filings')
def filings(ctx):
    return query(ctx,'list')


@get('/group/outlets')
def stores(ctx):
    return query(ctx,'outlets')


@get('/group/totals')
def totals(ctx):
    return query(ctx,'totals')


@get('/group/channels')
def channels(ctx):
    return query(ctx,'channel')


@get('/group/adjustments')
def entries(ctx):
    return query(ctx,'ledger')


@get('/group/trial')
def trial(ctx):
    return query(ctx,'trial')


@get('/group/filings/<ref>')
def original(ctx,ref):
    return query(ctx,'view',id=ref)


@post('/group/filings/<ref>/<action>')
def work(ctx,ref,action):
    if action not in ('compare','answer','approve','reject','open','close','correction','post','discard','reverse'):
        raise BusinessError('未在集团工作台设置该操作')
    result=query(ctx,action,id=ref)
    if action in ('approve','close','reject','open'):
        reflect(ctx,result)
    return result


@get('/group/filings/<ref>/summary')
def brief(ctx,ref):
    doc=original(ctx,ref)
    total=doc['net']
    points=[]
    for row in doc['outlets']:
        income=row['cny_net']-row['cny_tax']
        earned=income-row['cny_cost']
        points.append({
            'store_id':row['store_id'],'name':row['name'],'currency':row['currency'],
            'local':row['net'],'net':row['cny_net'],'margin':earned,'income':income,
            'tickets':row['tickets'],'margin_bp':10000*earned//income if income else None,
            'mix':10000*row['cny_net']//total if total else None
        })
    by_type=defaultdict(int)
    for row in doc['adjustments']:
        if row['state'] in ('posted','reversed'):
            by_type[row['category']]+=row['effect']
    return {
        'id':ref,'month':doc['period'],'turnover':total,'margin':doc['margin'],
        'adjusted':doc['adjusted_margin'],'branch_performance':sorted(points,key=lambda r:-r['net']),
        'categories':[{'category':k,'amount':v} for k,v in by_type.items()]
    }
