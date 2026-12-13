"""底稿套印。归档联保留原次核对口径，传阅联可只列待复核项。"""

from base64 import b64encode
from decimal import Decimal
import json

from infrastructure.transport import get
from services.forms import publisher
from services.forms.layouts import column,count
from services.handoff.registry import BOOKS
from services.reporting import period
from services.work.documents import Sheet
from . import series,followup


RESULTS={
    'match':'相符','accepted':'容许尾差','left':'地区未到','right':'门店未列',
    'different':'数值不同','repeated':'重号'
}
PROGRESS={
    'new':'未接','working':'经办','answered':'已答复','returned':'已退回',
    'checked':'已复查','accepted':'记录原因','closed':'办结'
}
STATUS={'open':'待复阅','follow':'跟踪','returned':'退回','confirmed':'确认'}
MOTION={'pending':'未消除','new':'本次新增','settled':'已消除','omitted':'本次未查'}


def page(key,name,cols,rows,heading,**style):
    return dict(code=key,name=name,columns=cols,rows=rows,subtitle=heading,**style)


def label(key,items):
    return items.get(key,key)


def cover(header):
    data=[]
    for sheet in header['sheets']:
        line={k[2:]:v for k,v in sheet.items() if k.startswith('n_')}
        line['group_name']=BOOKS[sheet['book']]
        line['sheet_name']=sheet['heading']
        line['open']=sum(line[k] for k in ('changed','repeated','added','missing'))
        data.append(line)
    columns=[
        column('group_name','业务册'),column('sheet_name','分表',width=18),count('source','左表'),
        count('target','右表'),count('compared','比较组'),count('agreed','相符'),count('allowed','容许'),
        count('missing','仅左'),count('added','仅右'),count('changed','差异'),count('repeated','重号'),
        count('open','待查',alert='[open]>0')
    ]
    sign='初核 '+header['operator']+'    编号 '+header['id']+'    '+label(header['state'],STATUS)
    if header['reviewed_by']:
        sign+=' · '+header['reviewed_by']+'    '+header['decision']
    return page('BC','会核总表',columns,data,sign,
                caption='组数按各表核对项统计。原表的记录数可以因分组合计方式而不同。')


def origin(header):
    entries=[]
    for item in header['sheets']:
        control=item['controls']
        entries.append(dict(
            code=item['id'],name=item['heading'],purpose=item['basis'],local=item['premises'],
            other=item['opposing'],keys=' · '.join(x['label'] for x in control['keys']),
            way='按键累计' if control['paired']=='sum' else '逐项核对'
        ))
    return page('RG','取数依据',[
        column('code','分表号',width=22),column('name','核对项'),column('local','左表',width=20),
        column('other','右表',width=20),column('keys','合并依据',width=24),column('way','方式'),
        column('purpose','会核说明',width=44)
    ],entries,'营业交接 '+header['run_id'])


def formatted(value,style,currency):
    if value is None:
        return ''
    if style=='money':
        if currency=='JPY':
            return '{:,.0f}'.format(value)
        return '{:,.2f}'.format(Decimal(str(value))/100)
    if style=='quantity':
        return '{:,.3f}'.format(Decimal(str(value))/1000)
    if style=='integer':
        return '{:,.0f}'.format(value)
    return str(value)


def distinct(ctx,header,options):
    command="""
        SELECT t.heading,t.currency,t.book,t.kind,c.case_id,c.local_key,c.situation,c.position,c.sheet,
               c.branch_count,c.center_count,d.format,d.title,d.source_value,d.center_value,
               d.amount,d.allowance,d.accepted
        FROM comparison_sheet t JOIN comparison_item c ON c.sheet=t.id
        LEFT JOIN comparison_difference d ON d.sheet=c.sheet AND d.position=c.position
        WHERE t.series=? AND c.situation<>'match'"""
    params=[header['id']]
    if options.get('pending'):
        command+=" AND c.situation<>'accepted' AND COALESCE(d.accepted,0)=0"
        command+=" AND NOT EXISTS (SELECT 1 FROM settlement_case b WHERE b.id=c.case_id AND b.state IN ('closed','accepted'))"
    if options.get('department'):
        command+=' AND t.book=?'
        params.append(options['department'])
    if options.get('case'):
        command+=' AND c.case_id=?'
        params.append(options['case'])
    if options.get('table'):
        command+=' AND t.kind=?'
        params.append(options['table'])
    rows=ctx.rows(command+' ORDER BY t.sequence,c.position,d.key_name',params)
    entries=[]
    for row in rows:
        line=dict(sheet=row['heading'],code=row['local_key'],case=row['case_id'],
                  result=label(row['situation'],RESULTS),subject=row['title'])
        if row['title']:
            style=row['format']
            currency=row['currency']
            line['left']=formatted(json.loads(row['source_value']),style,currency)
            line['right']=formatted(json.loads(row['center_value']),style,currency)
            line['gap']=formatted(row['amount'],style,currency)
            if row['accepted']:
                line['result']=RESULTS['accepted']
        else:
            line['subject']='来源笔数'
            line['left']=str(row['branch_count'])
            line['right']=str(row['center_count'])
        entries.append(line)
    return page('DF','项目差异',[
        column('sheet','分表'),column('code','原始编号',width=30),column('result','核对'),
        column('subject','栏目'),column('left','左表',width=18),column('right','右表',width=18),
        column('gap','右减左',width=16),column('case','差异单',width=22)
    ],entries,'差额以原币或销售单位列示。缺整笔时列示两侧的来源笔数。')


def history(ctx,header):
    command="""SELECT a.*,c.title,c.department FROM case_history a
               JOIN settlement_case c ON c.id=a.case_id WHERE c.series=? ORDER BY a.seq"""
    events=ctx.rows(command,(header['id'],))
    for event in events:
        event['title']=event['title'].strip()
        event['source']=label(event['original_state'],PROGRESS)
        event['target']=label(event['current_state'],PROGRESS)
    return page('LG','办理意见',[
        column('case_id','差异单',width=22),column('title','事项',width=28),
        column('changed_at','办理时刻',width=26),column('operator','经办'),
        column('source','原环节'),column('target','现环节'),
        column('note','办理意见',width=38),column('reference','据以办理',width=22)
    ],events,'按会核室收件次序排列')


def assignments(ctx,header):
    command="""SELECT c.id,c.title,c.state,c.responsible,c.department,c.due_date,c.remedy,c.reason,
               count(x.sheet) AS items,
               (SELECT count(*) FROM settlement_attachment a WHERE a.case_id=c.id) AS attachments
               FROM settlement_case c LEFT JOIN comparison_item x ON c.id=x.case_id
               WHERE c.series=? GROUP BY c.id ORDER BY c.department,c.id"""
    queue=ctx.rows(command,(header['id'],))
    for row in queue:
        row['state']=label(row['state'],PROGRESS)
        row['department']=label(row['department'],BOOKS)
    return page('CA','转办清册',[
        column('department','业务册'),column('id','差异单',width=22),column('title','事项',width=28),
        column('responsible','经办'),column('due_date','复核日','date'),column('state','进度'),
        count('items','关联项'),count('attachments','附件'),column('reason','处理情况',width=35)
    ],queue,'分单及合并的原单仍保留在本次清册中')


def movements(ctx,header):
    results=followup.evolution(ctx,header['id'])
    rows=[]
    for item in results['items']:
        before=item['previous'] or {}
        after=item['current'] or {}
        rows.append(dict(
            heading=before.get('heading') or after.get('heading'),key=item['key'],
            movement=MOTION[item['status']],before=label(before.get('situation'),RESULTS),
            prior=before.get('summary'),after=label(after.get('situation'),RESULTS),now=after.get('summary')
        ))
    return page('MO','两次差异',[
        column('heading','核对项'),column('key','原始编号',width=30),column('movement','复查进展'),
        column('before','原次结果'),column('prior','原次有差栏目',width=30),
        column('after','本次结果'),column('now','本次有差栏目',width=30)
    ],rows,results['previous']+'   →   '+results['comparison'])


def manuscript(ctx,key):
    header=series.detail(ctx,key)
    components=[cover(header),origin(header),distinct(ctx,header,ctx.data)]
    if ctx.data.get('previous') or header['previous']:
        components.append(movements(ctx,header))
    if not ctx.data.get('brief'):
        components.extend([assignments(ctx,header),history(ctx,header)])
    span=period.selection(ctx,{'from':header['first_day'],'to':header['last_day']})
    title=header['heading']+' · '+header['id']
    return publisher.book(ctx,title,span,components,series.editor(ctx),header['notes'])


@get('/balance/<key>/print')
def proof(ctx,key):
    book=manuscript(ctx,key)
    fmt=ctx.data.get('format','preview')
    result=publisher.produce(book,fmt)
    if fmt=='preview':
        return result
    return dict(name=key+'.'+fmt,mime=publisher.TYPES[fmt],content=b64encode(result).decode('ascii'))


def export(ctx):
    key,=ctx.fields('comparison')
    book=manuscript(ctx,key)
    first=book['sheets'][0]
    raw=publisher.produce(book,'xlsx')
    return Sheet([(c['key'],c['label']) for c in first['columns']],first['rows'],
                 dict(count=len(book['sheets']),comparison=key,period=book['period']),raw,'xlsx')
