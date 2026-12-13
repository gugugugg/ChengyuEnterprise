"""商品月评改动、目标分解与完成口径。"""

from g06_online import day,MILK,RICE
from g03_finance import BREAD
from g08_sales import trading,next_day

MERCH='services/merchandise/'
T=MERCH+'targets.py::'
B=MERCH+'scorecard.py::'
BASE='/targets'
REV='/range/reviews'
SUB='/submit'
OK='/approve'


def range_change(v,sku,decision,**options):
    bill=v.post(REV,skus=[sku],title='按店调整')
    url=REV+'/'+bill['id']
    v.post(url+'/decide',lines=[dict(sku=sku,choice=decision,**options)])
    v.post(url+SUB)
    v.post(url+OK)
    return v.post(url+'/apply')


def listing(v,a):
    range_change(v,BREAD,'remove',remarks='外包柜台供应同款')
    found=v.get('/products',q=BREAD,active='1')
    a.note(303,'商品月评','本店目录','已在本店停售的吐司仍留在仅售卖中商品的筛选结果',
           'services/retail/catalog.py::search','分页时仅按总部的启用标志过滤，店内月评的停销要等分页完成才体现',
           '签发门店吐司退市决定。回柜台选在售商品，输入吐司货号并核对商品数。',
           0,found['total'],'233',origin='natural')


def reserve(v,a):
    draft=range_change(v,MILK,'reduce',face=2,remarks='新品增加冷柜排面')
    shelves=v.get('/floor/find',sku=MILK)['items']
    a.note(304,'商品月评','借用排面','缩减排面后冷柜商品原有的固定陈列属性消失',
           MERCH+'review.py::space','按月评重建货位时只传排面和进深，未带入冷柜原固定属性',
           '压缩冷藏鲜奶排面给新品试卖。完成月评后，检查鲜奶原冷柜固定要求。',
           True,bool(shelves[0]['pinned']),'233',origin='natural')


def participation(v,a):
    v.selling()
    first=v.order(MILK,RICE)
    report=v.get('/reports/range/portfolio',group_by='category',skus=MILK+','+RICE)
    shares=sorted(r['sales_bp'] for r in report['rows'])
    expected=sorted(round(x*10000/first['net']) for x in (1290,6990))
    a.note(305,'商品月评','销售贡献','两种贡献不同的类别在商品组合表里都占全店销售百分之百',
           MERCH+'assortment.py::matrix','划组后把各分类自身合计当作全表销售额分母',
           '只销售一瓶奶和一袋米。选两货号，按类别查看在本次评审范围中的销售构成。',
           expected,shares,'223',origin='natural')


def target(v,**values):
    settings={'name':'门店营业目标','method':'flat','amount':120000,'from':day(v,0),'to':day(v,1)}
    plan=v.post(BASE,**{**settings,**values})
    return BASE+'/'+plan['id']


def publish(v,path):
    v.post(path+SUB)
    return v.post(path+OK)


def approval(v,a):
    path=target(v)
    publish(v,path)
    plans=[v.post(path+'/revise',adjustments={'T01':value}) for value in (128000,135000)]
    for doc in plans:
        ref=BASE+'/'+doc['id']
        v.response(ref+SUB)
        v.response(ref+OK)
    active=v.get(BASE,stage='approved')
    a.note(306,'营业目标','重复改版','同一已下达计划的两份后继草稿都被签发为当前有效版',
           T+'approve','签发只改旧单记号，未核对审批时上版是否仍然有效',
           '两个业务经理分别起草同一目标的修订，先后交店长批复，查当前有效计划数。',
           1,active['total'],'134')


def account(v,a):
    v.selling()
    sale=v.order(MILK,RICE)
    path=target(v,targets=[dict(ref='全店',amount=100000),
                           dict(ref='乳品',amount=15000,department='冷藏乳品')])
    metrics=v.get(path+'/board',group='store',metric='net')['rows'][0]
    a.note(307,'营业目标','门店上卷','全店销售目标和重点乳品子目标同时下达，门店实绩出现重复销售',
           B+'dashboard','先把同一小票映射到总目标与部门目标，再不分覆盖关系直接累加到门店实绩',
           '网点同步下达全店和冷藏乳品目标。一单买一瓶鲜奶和一袋米，查看门店级净销售实绩。',
           sale['net'],metrics['posted'],'134',origin='natural')


def yesterday(v,a):
    v.selling()
    v.order(MILK)
    next_day(v)
    v.order(MILK)
    next_day(v)
    v.order(RICE)
    first=day(v,-2)
    last=day(v,0)
    path=target(v,method='history',history_from=first,history_to=last,
                targets=[dict(ref='奶',department='冷藏乳品',amount=3000,method='history'),
                         dict(ref='粮',department='粮油调味',amount=3000,method='history')],
                **{'from':day(v,5),'to':day(v,7)})
    lines=v.get(path)['items']
    expected=sum(1 for r in lines if r['ref']=='粮' and r['day']==day(v,7))
    amount=sum(r['amount'] for r in lines if r['ref']=='粮' and r['day']==day(v,7))
    a.note(308,'营业目标','分品类历史','分解粮油指标时把只售乳品的前两天也当成了粮油需求',
           T+'book','整张目标单共用一次历史取数，各目标行自己的部门和指标未进入历史切片',
           '连续两天只卖奶、第三天只卖米。用这三天的门店记录按品类和星期安排下周同三天的两个目标。',
           3000,amount,'234',origin='natural')


def closure(v,a):
    path=target(v)
    v.post(path+SUB)
    v.post('/roster/notices',action='close',day=day(v,1),reason='次日停电检修')
    current=v.response(path+OK)
    posted=any(r['day']==day(v,1) and r['amount'] and current.get('stage')=='approved'
               for r in current.get('items',[]))
    a.note(309,'营业目标','经营日变更','待签目标单在检修停业通知下达后仍可无提示地派给停业日',
           T+'approve','签批未复用日历差异检查，继续将草稿时的营业状态作为下达依据',
           '先送审批两日计划，接到明日全店停电通知，发布歇业安排后直接签批原单。',
           False,posted,'233')


scenarios=[listing,reserve,participation,approval,account,yesterday,closure]
