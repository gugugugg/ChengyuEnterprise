"""热敏打印机及本地假脱机队列。

应用保存发往设备的任务。机器端按实际出纸次数保留存根。离线主机重新装载缓存后
可按工作编号查询处理进度，打印内容以任务入队时点为准。
"""

import unicodedata
from infrastructure.runtime import BusinessError
from infrastructure.transport import post,get
from services.devices import registry
from services.retail import trade
from services.orders import returns
from foundation import bridge


def preview_layout(text, width, encoding):
    lines=[]
    for line in text.splitlines():
        piece=''
        columns=0
        for c in line:
            advance=2 if unicodedata.east_asian_width(c) in ('F','W') else 1
            if columns+advance>width:
                lines.append(piece)
                piece=''
                columns=0
            piece+=c
            columns+=advance
        lines.append(piece)
    return lines


def printer(ctx):
    return registry.device(ctx,ctx.data.get('printer','printer'))


def roll(ctx,unit):
    return ctx.one(
        '''SELECT * FROM till.paper_roll WHERE serial=? AND replaced IS NULL
           ORDER BY installed DESC LIMIT 1''',(unit['serial'],))


def debit_paper(ctx,unit,needed):
    current=roll(ctx,unit)
    if not current or current['left_mm']<needed:
        ctx.db.execute("UPDATE till.peripheral SET status='paper_out' WHERE id=?",(unit['id'],))
        return False
    ctx.db.execute('UPDATE till.paper_roll SET left_mm=left_mm-? WHERE id=?',(needed,current['id']))
    return True


def number(ctx, cents):
    if ctx.store['currency']=='JPY':
        return '%d' % cents
    return '%.2f' % (cents/100)


def sale_copy(ctx, ref, options):
    original=trade.get_ticket(ctx,ref)
    row=trade.receipt_text(ctx,ref)
    text=row['text'].splitlines()
    text[0]=options['receipt_title']
    if not options['show_operator']:
        text=text[:-1]
    if options['show_tax']:
        text.append('其中税额  '+number(ctx,original['tax']))
    if original['member_id']:
        text.append('会籍  '+original['member_id'])
    if options.get('receipt_phone'):
        text.append('服务台  '+options['receipt_phone'])
    text.extend(['',options['footer']])
    return '\n'.join(text)


def shift_copy(ctx,ref):
    from services.retail.counter import accounts
    row=accounts(ctx,ref)
    labels=[('销售','sales'),('退款','refunds'),('净额','turnover'),('钱箱应有','expected_cash'),
            ('交接长短','difference')]
    text=[ctx.store['name']+' 交班记录',ref,row['opened_at'],row['operator'],'='*32]
    for title,key in labels:
        text.append('%s   %s' % (title,number(ctx,row[key])))
    text.extend(['复核人________________','交接人________________'])
    return '\n'.join(text)


def shelf_copy(ctx,ref):
    row=ctx.one(
        '''SELECT l.*,i.barcode,i.origin,i.size FROM labels l JOIN item i USING(sku)
           WHERE l.id=?''',(ref,),missing='没有这张价签')
    return '\n'.join([
        row['description'],row['size'] or '',row['origin'] or '',
        '%s / %s'%(number(ctx,row['price']),row['unit']), row['sku'], row['barcode']
    ])


def render(ctx,ref,mode,options):
    if mode=='sale':
        return sale_copy(ctx,ref,options)
    if mode=='refund':
        return returns.slip(ctx,ref)['text']
    if mode=='shift':
        return shift_copy(ctx,ref)
    if mode=='shelf':
        return shelf_copy(ctx,ref)
    if mode=='archive':
        from services.film.counter import letter
        return letter(ctx,ref)
    if mode=='scale':
        item=ctx.one('SELECT * FROM till.weight_slip WHERE id=?',(ref,),missing='秤签不存在')
        return '\n'.join([
            item['name'], '%d g' % item['qty_milli'], number(ctx,item['amount']),
            item['barcode'], item['created_at'][:10]
        ])
    raise BusinessError('没有该打印模板')


def job(ctx,key):
    return ctx.one('SELECT * FROM till.print_queue WHERE id=?',(key,),missing='打印任务不存在')


def machine_copy(ctx,unit,doc,index,*,second=False):
    profile=unit['profile']
    output=bridge.print_layout(doc['text'],int(profile['width']),profile['encoding'])
    if second or doc['source']=='reprint':
        output.insert(0,'     * 补打 *')
    if doc['copies']>1:
        output.append('联次 %d / %d'%(index,doc['copies']))
    feed=int(profile['line_mm'])*len(output)+int(profile['feed_mm'])
    if not debit_paper(ctx,unit,feed):
        return None
    cursor=ctx.db.execute(
        '''INSERT INTO till.paper_log(print_id,printer,copy_index,receipt,body,
           at_time,length_mm,serial,state,reprint) VALUES(?,?,?,?,?,?,?,?,'printed',?)''',
        (doc['id'],unit['id'],index,doc['order_id'],'\n'.join(output),ctx.now,
         feed,unit['serial'],int(second)))
    return cursor.lastrowid


def run_job(ctx,doc, *, reply=True):
    unit=registry.device(ctx,doc['printer'])
    if unit['status']!='ready':
        registry.event(ctx,unit,'dispatch','deferred',doc['id'])
        return doc
    printed=0
    sent=0
    failure=None
    for number_ in range(1,doc['copies']+1):
        seq=machine_copy(ctx,unit,doc,number_,second=bool(doc['attempts']))
        if not seq:
            failure='请更换纸卷'
            break
        sent+=1
        if reply:
            printed+=1
        else:
            failure='回执待取'
    done=printed==doc['copies']
    state='printed' if done else 'queued' if failure=='请更换纸卷' else 'sent'
    ctx.db.execute(
        '''UPDATE till.print_queue SET printed=printed+?,status=?,attempts=attempts+1,
           sends=sends+?,completed_at=?,last_error=? WHERE id=?''',
        (printed,state,sent,ctx.now if done else None,failure,doc['id']))
    registry.event(ctx,unit,'dispatch',state,doc['id'],detail={'printed':printed,'sent':sent})
    return job(ctx,doc['id'])


def stage(ctx,ref,kind='sale',copies=None,operator=None,source='counter',reason=None,reply=True):
    unit=printer(ctx)
    options=registry.settings(ctx)
    text=render(ctx,ref,kind,options)
    count=int(copies or options.get('receipt_copies') or unit['profile']['copies'])
    if count<=0:
        raise BusinessError('请指定打印份数')
    key=ctx.serial('PJ')
    ctx.db.execute(
        '''INSERT INTO till.print_queue(id,store_id,printer,order_id,template,source,
           copies,status,text,reason,created_at,due_at,operator)
           VALUES(?,?,?,?,?,?,?,'queued',?,?,?,?,?)''',
        (key,ctx.store_id,unit['id'],ref,kind,source,count,text,reason,ctx.now,ctx.now,
         operator or ctx.data.get('operator','收银员'))
    )
    return run_job(ctx,job(ctx,key),reply=reply)


def automatic(ctx,invoice):
    options=registry.settings(ctx)
    if options['auto_print']:
        record=stage(ctx,invoice['id'],operator=invoice['operator'],source='auto')
        invoice['print_job']=record['id']


@post('/devices/print')
def issue(ctx):
    ref,=ctx.fields('order_id')
    return stage(ctx,ref,ctx.data.get('template','sale'),ctx.data.get('copies'),
                 source=ctx.data.get('source','counter'),reason=ctx.data.get('reason'),
                 reply=ctx.data.get('ack','direct')!='later')


@get('/devices/jobs/<key>/preview')
def preview(ctx,key):
    doc=job(ctx,key)
    unit=registry.device(ctx,doc['printer'])
    fmt=unit['profile']
    lines=preview_layout(doc['text'],int(fmt['width']),fmt['encoding'])
    return {'id':key,'title':unit['name'],'lines':lines,
            'length_mm':len(lines)*int(fmt['line_mm'])+int(fmt['feed_mm'])}


@get('/devices/jobs')
def index(ctx):
    sql='SELECT * FROM till.print_queue WHERE 1=1'
    args=[]
    for key in ('printer','order_id','template','status','source'):
        if ctx.data.get(key):
            sql+=' AND '+key+'=?'
            args.append(ctx.data[key])
    return ctx.page(sql,args,order='created_at DESC,id DESC')


@get('/devices/jobs/<key>')
def print_detail(ctx,key):
    record=job(ctx,key)
    record['stubs']=ctx.rows(
        'SELECT * FROM till.paper_log WHERE print_id=? ORDER BY seq',(key,))
    return record


@post('/devices/jobs/<key>/confirm')
def retrieve(ctx,key):
    doc=job(ctx,key)
    if doc['status']!='sent':
        raise BusinessError('该任务没有待取回执')
    total=ctx.value("SELECT count(*) FROM till.paper_log WHERE print_id=? AND state='printed'",(key,))
    ctx.db.execute(
        '''UPDATE till.print_queue SET printed=?,status=?,completed_at=?,last_error=NULL WHERE id=?''',
        (total,'printed' if total>=doc['copies'] else 'queued',ctx.now,key))
    return job(ctx,key)


@post('/devices/jobs/<key>/cancel')
def cancel(ctx,key):
    doc=job(ctx,key)
    if doc['status']=='printed':
        raise BusinessError('已打印的单据请办理存根作废')
    ctx.db.execute("UPDATE till.print_queue SET status='cancelled',completed_at=? WHERE id=?",
                   (ctx.now,key))
    return job(ctx,key)


@post('/devices/jobs/<key>/retry')
def retry(ctx,key):
    doc=job(ctx,key)
    if doc['status']=='cancelled':
        raise BusinessError('已取消的单据不能重送')
    if doc['status']=='printed':
        return stage(ctx,doc['order_id'],doc['template'],copies=ctx.data.get('copies',1),
                     source='reprint',reason=ctx.data.get('reason'))
    return run_job(ctx,doc)


@post('/devices/print-queue')
def flush(ctx):
    unit=registry.device(ctx,'printer',True)
    rows=ctx.rows(
        """SELECT * FROM till.print_queue WHERE printer=? AND status='queued'
           ORDER BY created_at,id LIMIT ?""",(unit['id'],int(ctx.data.get('limit',80))))
    complete=[]
    for row in rows:
        finished=run_job(ctx,row)
        if finished['status']!='printed':
            break
        complete.append(finished['id'])
    return {'printed':complete,'deferred':len(rows)-len(complete)}


@get('/devices/paper')
def remaining(ctx):
    device=printer(ctx)
    current=roll(ctx,device)
    if not current:
        return {'status':'paper_out','left_mm':0}
    current['status']=device['status']
    current['consumed']=current['length_mm']-current['left_mm']
    current['jobs']=ctx.value(
        '''SELECT COUNT(DISTINCT print_id) FROM till.paper_log
           WHERE serial=? AND at_time>=?''',(device['serial'],current['installed']))
    return current


@post('/devices/paper')
def load_paper(ctx):
    unit=printer(ctx)
    previous=roll(ctx,unit)
    if previous:
        ctx.db.execute('UPDATE till.paper_roll SET replaced=?,reason=? WHERE id=?',
                       (ctx.now,ctx.data.get('reason','用尽'),previous['id']))
    length=int(ctx.data.get('length_mm',60000))
    if length<=0:
        raise BusinessError('纸卷长度应为正数')
    key=ctx.serial('RO')
    ctx.db.execute(
        '''INSERT INTO till.paper_roll(id,serial,installed,length_mm,left_mm,name)
           VALUES(?,?,?,?,?,?)''',
        (key,unit['serial'],ctx.now,length,length,ctx.data.get('name','白色80mm')))
    ctx.db.execute("UPDATE till.peripheral SET status='ready' WHERE id=?",(unit['id'],))
    registry.event(ctx,unit,'load-roll','ready',key)
    return remaining(ctx)


@get('/devices/stubs')
def stubs(ctx):
    sql='SELECT * FROM till.paper_log WHERE 1=1'
    args=[]
    for k in ('receipt','printer','print_id','state','serial'):
        if ctx.data.get(k):
            sql+=' AND '+k+'=?'
            args.append(ctx.data[k])
    return ctx.page(sql,args,order='seq DESC')


@post('/devices/stubs/<key>/void')
def spoil(ctx,key):
    reason,=ctx.fields('reason')
    paper=ctx.one('SELECT * FROM till.paper_log WHERE seq=?',(key,),missing='设备存根不存在')
    ctx.db.execute("UPDATE till.paper_log SET state='void' WHERE seq=?",(key,))
    registry.event(ctx,registry.device(ctx,paper['printer']),'spoil','void',paper['print_id'],
                   {'seq':key,'reason':reason})
    return {**paper,'state':'void'}
