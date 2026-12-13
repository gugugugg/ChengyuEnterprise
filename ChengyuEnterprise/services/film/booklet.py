"""营业资料交接册及借阅存根。"""

from base64 import b64encode

from infrastructure.runtime import BusinessError
from infrastructure.transport import get
from services.forms import publisher
from services.forms.layouts import column,money,count,units
from services.reporting import period
from services.work.documents import Sheet
from . import circulation,counting,inspection,shelf,storage


ASPECTS={'selected':'选定','prepared':'成片','sealed':'封卷','shelved':'在柜','out':'借出','withdrawn':'撤卷'}
LOANS={'requested':'请阅','issued':'可阅','returned':'交还','withdrawn':'撤销','declined':'退回'}
EVENTS={
    'assemble':'选卷','prepare':'缩印','rescan':'重取','seal':'封卷','withdraw':'撤卷',
    'store':'上架','unfile':'移出','transfer':'移柜','lend':'外借','return':'归还','extend':'续借',
    'request':'申请','issue':'出借副联','decline':'退回','cancel_request':'撤回','return_issue':'副联收回',
    'publish':'送总目','location':'交位置','acknowledge':'收批复','capture':'采集','retain':'加期',
    'release':'解除','evidence':'补证','assess':'复阅',
}


def page(code,title,subtitle,columns,rows,**values):
    return dict(code=code,name=title,subtitle=subtitle,columns=columns,rows=rows,**values)


def particulars(volume):
    machine=shelf.MODELS[volume['template']]['name']
    heading=volume['id']+' / '+volume['label']+' / '+machine
    rows=[
        {'name':'卷面日期','content':volume['start_date']+' 至 '+volume['end_date'],
         'caption':'编卷部门','note':volume['section']},
        {'name':'制卷','content':volume['creator'],'caption':'登记','note':volume['created']},
        {'name':'留存联次','content':shelf.PURPOSES[volume['purpose']],
         'caption':'编排次序','note':shelf.ORDER[volume['order_by']]},
        {'name':'缩印','content':volume['prepared'],'caption':'封卷','note':volume['sealed']},
        {'name':'底片制式','content':'JB '+str(volume['edition']),
         'caption':'字库','note':volume['encoding']},
        {'name':'保管','content':volume['keeper'],'caption':'期限','note':volume['hold_until']},
        {'name':'资料柜','content':volume['box'],'caption':'位置','note':volume['box_slot']},
        {'name':'底片页','content':volume['leaves'],'caption':'分段','note':volume['frames']},
        {'name':'原始单据','content':volume['originals'],'caption':'正文长度','note':volume['payload_bytes']},
    ]
    if volume['catalogue']:
        desk=volume['catalogue']
        rows.extend([
            dict(name='登记号码',content=desk['issue_no'],caption='批次',note=desk['edition']),
            dict(name='总目接收',content=desk['transmitted'],caption='门店确认',note=desk['confirmed']),
            dict(name='复核人',content=desk['summary']['signed_by'],caption='意见',note=desk['notes'])])
    return page('JB','卷内登记',heading,[
        column('name','项目',width=14),column('content','登记事项',width=38),
        column('caption','项目',width=14),column('note','补充登记',width=40)
    ],rows,caption='接卷人 ___________      点交人 ___________      交接日期 ______________')


def departments(volume):
    groups=[]
    for category in volume['categories']:
        flow=category['kind'] in ('sale','refund')
        groups.append(dict(category,
                           turnover=category['amount'] if flow else 0,
                           included=category['tax'] if flow else 0))
    return page('DP','分类数',volume['label'],[
        column('title','资料种类',width=18),column('first_day','起日','date'),column('last_day','讫日','date'),
        count('documents','件数'),units('qty_milli','数量'),column('amount','单据金额','money'),
        column('tax','税额','money'),money('turnover','营业额'),money('included','营业税额')
    ],groups,caption='单据金额按类别列示，正退凭单按原方向合计。')


def directory(ctx,key):
    rows=ctx.rows(
        '''SELECT s.serial,s.kind,s.reference,s.parent,s.day,s.occurred,s.operator,s.title,
                  s.status,s.amount,s.tax,s.qty_milli,s.subject,o.leaf,o.span,o.row_count,o.caption
             FROM film_source s JOIN film_original o ON s.volume=o.volume AND s.serial=o.serial
            WHERE s.volume=? ORDER BY s.serial''',(key,))
    for row in rows:
        row['clock']=row['occurred'][11:19]
        row['end']=row['leaf']+row['span']-1
    return page('RC','原件检索',key+' · 按卷内编号排列',[
        column('serial','编号','integer'),column('day','营业日','date'),column('clock','时间'),
        column('title','类别'),column('reference','单据号',width=23),column('parent','原业务号',width=23),
        column('operator','经办人'),column('status','票面状态'),column('amount','金额','money'),
        column('tax','税','money'),column('qty_milli','数量','quantity'),
        column('leaf','始页','integer'),column('end','末页','integer'),count('row_count','行数'),
        column('subject','事由',width=26)
    ],rows)


def leaves(ctx,key):
    pages=ctx.rows('SELECT * FROM film_page WHERE volume=? ORDER BY leaf',(key,))
    return page('PG','缩印页',key+' · 页尾结算',[
        column('leaf','底片','integer'),column('first_day','最早日','date'),column('last_day','最晚日','date'),
        column('entries','本页件数','integer'),count('starts','首段'),count('continued','接续'),
        count('ends','尾段'),count('lines','占行'),count('blank','空行'),
        units('qty_milli','件数'),money('net','净额'),money('tax','含税额'),money('refunded','退回款')
    ],pages,caption='多段单据在末段所在页结算。已作废记录留有原号。')


def trail(volume):
    rows=[]
    for item in reversed(volume['events']):
        row=dict(item,action=EVENTS.get(item['event'],item['event']),
                 previous=ASPECTS.get(item['before_state']),status=ASPECTS.get(item['after_state']))
        rows.append(row)
    return page('TR','流转簿',volume['id'],[
        column('occurred','时间',width=31),column('branch','经办网点'),column('actor','经手人'),
        column('action','办理'),column('reference','参照号',width=23),column('previous','办理前'),
        column('status','办理后'),column('notes','附注',width=35)
    ],rows)


def findings(ctx,number):
    assessment=inspection.detail(ctx,number)
    rows=ctx.rows('SELECT * FROM film_variance WHERE comparison=? ORDER BY position',(number,))
    for row in rows:
        row['group']=inspection.HEADINGS[row['category']]
    return page('RV','复阅记要',number+' · '+assessment['observed']+' · '+assessment['clerk'],[
        column('position','项','integer'),column('serial','编号','integer'),column('reference','参照号',width=23),
        column('group','项目'),column('field','栏目'),column('recorded','原记录',width=46),
        column('actual','复阅',width=46)
    ],rows,caption=assessment['remarks'])


def use_log(ctx,key):
    rows=ctx.rows(
        """SELECT r.*,c.edition,c.acknowledged,
           (SELECT count(*) FROM film_selection s WHERE s.request=r.id) AS documents
            FROM film_request r LEFT JOIN film_circulation c ON c.request=r.id
           WHERE r.volume=? ORDER BY r.opened""",(key,))
    for row in rows:
        row['state']=LOANS[row['status']]
        row['mode']=circulation.MEDIA.get(row['source'],row['source'])
    return page('BR','调阅存根',key,[
        column('id','调阅编号',width=23),column('opened','申请',width=28),column('store_id','申请店'),
        column('reader','申请人'),column('mode','来源'),column('related','关联单据',width=22),
        column('reviewer','核发'),column('issued','签发',width=28),column('expires','限阅至','date'),
        column('state','进度'),column('returned','交回',width=28),count('documents','单据'),
        count('view_count','翻阅'),count('print_count','打印联'),column('reason','事由',width=25)
    ],rows)

def cabinet(ctx,box):
    data=storage.describe(ctx,box)
    origin=' · '.join([data['title'],data['location'],data['custodian']])
    index={r['slot']:r for r in data['items']}
    rows=[]
    for number in range(1,data['current_limit']+1):
        item=index.get(number)
        if item:
            state=ASPECTS.get(item['state'],item['state'])
            rows.append(dict(item,state=state,kind=shelf.PURPOSES[item['purpose']]))
        else:
            rows.append(dict(slot=number,state='空位'))
    return page('SL','柜格登记',origin,[
        column('slot','序号','integer'),column('state','状态'),column('id','卷号',width=24),
        column('label','名称',width=26),column('kind','联种'),
        column('start_date','起日','date'),column('end_date','讫日','date'),count('originals','单据'),
        count('leaves','片数'),column('borrower','在借人'),column('due','借至','date'),
        column('hold_until','保管至','date'),column('issue_no','总目号',width=23)
    ],rows,caption='在柜 '+str(data['in_stock'])+'    借出 '+str(data['issued'])+'    空位 '+str(data['available']))


def cards(ctx,box):
    registry=storage.describe(ctx,box)
    rows=[]
    for r in registry['items']:
        term=r['hold_until'] or '常年'
        header=registry['title']+'   '+str(r['slot']).zfill(2)+' 格'
        period_text=r['start_date']+' — '+r['end_date']
        rows.append(dict(title=r['label'],subtitle=header,period=period_text,number=r['id'],
                         genre=shelf.PURPOSES[r['purpose']],count=r['originals'],leaves=r['leaves'],
                         keeper=r['keeper'],term=term))
    return page('LS','封面签',registry['location'],[
        column('subtitle','归位',width=24),column('number','卷袋号',width=23),
        column('title','品名',width=28),column('period','范围',width=26),
        column('genre','联别'),column('count','单据','integer'),column('leaves','页','integer'),
        column('keeper','保管人'),column('term','期限')
    ],rows)


def box_ledger(ctx,box):
    rows=ctx.rows(
        """SELECT t.*,v.label,v.box_slot FROM film_leave t JOIN film_volume v ON t.volume=v.id
           WHERE v.box=? ORDER BY t.left_at,t.id""",(box,))
    return page('BL','卷袋借据',box+' 在册卷号全部借据',[
        column('box_slot','格','integer'),column('id','借据号',width=23),column('volume','卷号',width=23),
        column('label','名称',width=24),column('authorized_by','签发'),column('receiving','领用处'),
        column('borrower','借卷人'),column('purpose','用途',width=22),column('left_at','外借',width=28),
        column('due','到期','date'),column('returned','归还',width=28),column('checked_in','收卷人'),
        column('condition','验还情况')
    ],rows)


def counting_copy(ctx,box,receipt):
    record=counting.detail(ctx,receipt)
    if record['cabinet']!=box:
        raise BusinessError('点交单所属柜号不一致')
    for row in record['items']:
        row['result']=counting.RESULTS[row['status']]
    return page('PC','实点单',receipt+' · '+record['carried_out']+' · '+record['clerk'],[
        column('slot','柜格','integer'),column('expected','应有卷号',width=24),
        column('expected_label','登记名',width=24),column('placed','实点卷号',width=24),
        column('placed_label','实点名',width=24),column('result','清点情况'),
        column('comment','备注',width=25)
    ],record['items'],caption=record['notes'])


def stock(ctx,box):
    data=storage.cabinet(ctx,box)
    pages=[cabinet(ctx,box),cards(ctx,box),box_ledger(ctx,box)]
    item=ctx.data.get('counting') or ctx.value(
        'SELECT id FROM film_check WHERE cabinet=? ORDER BY carried_out DESC,id DESC LIMIT 1',(box,))
    if item:
        pages.append(counting_copy(ctx,box,item))
    span=period.selection(ctx,{'from':data['created_at'][:10],'to':ctx.today})
    return publisher.book(ctx,data['title']+' · 资料交接',span,pages,shelf.clerk(ctx),data['notes'])


def manuscript(ctx,key):
    volume=shelf.detail(ctx,key)
    pages=[particulars(volume),departments(volume)]
    if not ctx.data.get('brief'):
        pages.extend([directory(ctx,key),leaves(ctx,key)])
    pages.extend([trail(volume),use_log(ctx,key)])
    if volume['assessments']:
        pages.append(findings(ctx,volume['assessments'][0]['id']))
    span=period.selection(ctx,{'from':volume['start_date'],'to':volume['end_date']})
    book=publisher.book(ctx,volume['label']+' · 档案交接',span,pages,shelf.clerk(ctx),volume['notes'])
    book['currency']=volume['currency']
    return book


def issue(ctx,key,book):
    fmt=ctx.data.get('format','preview')
    result=publisher.produce(book,fmt)
    if fmt=='preview':
        return result
    return dict(name=key+'.'+fmt,mime=publisher.TYPES[fmt],content=b64encode(result).decode('ascii'))


@get('/films/<key>/book')
def proof(ctx,key):
    return issue(ctx,key,manuscript(ctx,key))


@get('/film-boxes/<box>/book')
def delivery(ctx,box):
    return issue(ctx,box,stock(ctx,box))


def scheduled(ctx):
    box=ctx.data.get('box')
    if box:
        key=box
        source=stock(ctx,box)
    else:
        key,=ctx.fields('volume')
        source=manuscript(ctx,key)
    sample=source['sheets'][0]
    data=publisher.produce(source,'xlsx')
    return Sheet([(c['key'],c['label']) for c in sample['columns']],sample['rows'],
                 dict(count=len(source['sheets']),reference=key,period=source['period']),data,'xlsx')
