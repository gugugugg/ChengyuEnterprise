"""季度复核涉及月结、集团原件、对账索引和经营计划。"""

from g06_online import MILK,RICE,FRUIT,day
from g07_rates import issue

requires_office=True
JAVA='central/commerce/cn/chengyu/commerce/'
G='services/international/group.py::'
A=JAVA+'AnnualPlan.java::'
L=JAVA+'GroupLedger.java::'
E=JAVA+'ConsolidationEntry.java::'


def signed(v,shop,*items):
    v.store=shop
    v.selling()
    v.order(*(items or [MILK]))
    tag=day(v,0)[:7]
    report=v.post('/settlements',month=tag)
    return v.post('/settlements/'+report['id']+'/confirm')


def group(v,**opts):
    v.store='CN01'
    return '/group/consolidations/'+v.post('/group/consolidations',month=day(v,0)[:7],**opts)['id']


def file(v,p):
    v.post(p+'/approve')
    return v.post(p+'/send')['acknowledgement']


def correction(v,path,amount=300,**extra):
    base=dict(branch='CN01',debit='1405',credit='6401',amount=amount,category='成本调整',reason='运费差异')
    info=v.post(path+'/correction',**{**base,**extra})
    return info['adjustments'][-1]['id']


def trial(v,a):
    signed(v,'CN01',MILK,RICE)
    ack=file(v,group(v))
    p='/group/filings/'+ack['id']
    v.post(p+'/approve')
    journal=correction(v,p)
    v.post(p+'/post',change_id=journal)
    v.post(p+'/reverse',change_id=journal,reason='运输开票归属修正')
    sums=v.get('/group/trial',filing=ack['id'])
    a.note(221,'集团合并','红字试算','集团调整冲销后利润恢复正确，试算只剩负方向金额',
           E+'trial','试算只取 posted，原分录已转 reversed，但与之对应的红字仍在 posted',
           '总部对江湾店成本调减3元，随后全部冲销，按合并单核对调整试算净额。',
           0,sum(abs(r['balance']) for r in sums),'134')
    journal=correction(v,p,amount=500,debit='1002',credit='1121',category='资产重分类')
    before=v.get(p)['adjusted_margin']
    posted=v.post(p+'/post',change_id=journal)
    a.note(222,'集团合并','科目属性','两项资产间重分类使集团利润增加',
           E+'apply','将所有调整分录金额直接归入利润，未按借贷两边的收益类别计算影响',
           '把银行卡待清算5元转银行存款，比较集团利润调整前后金额。',
           before,posted['adjusted_margin'],'134')
    pending=correction(v,p)
    result=v.response(p+'/close')
    a.note(223,'集团合并','签发状态','尚有未办理的调整草稿时仍能封存集团月报',
           L+'advance','封存只检查集团已接收，不核对合并调整办理状态',
           '会计已录成本调整，主管尚未过账，在结案岗尝试直接封存。',
           True,'error' in result or not any(x['state']=='draft' for x in result['adjustments']),'233')


def resend(v,a):
    original=signed(v,'JP01',MILK)
    p=group(v)
    v.store='JP01'
    path='/settlements/'+original['id']
    v.post(path+'/reopen',reason='补收一件')
    v.order(RICE)
    v.post(path+'/recalculate')
    result=v.post(path+'/confirm')
    v.store='CN01'
    checked=v.response(p+'/approve')
    if 'error' not in checked:
        group_report=v.response(p+'/send')
        if 'error' in group_report:
            ok=True
        else:
            ack=group_report['acknowledgement']
            ok=ack['net']==result['cny_net']==sum(r['cny_net'] for r in ack['outlets'])
    else:
        ok=True
    a.note(224,'集团合并','修订依赖','重开门店月结后使用旧报送草稿，集团单头与附件版本错位',
           G+'review','审批仅验证当前已签发，未核实月结修订号，发送时按编号重新读取附件',
           '南港店已装入集团草案，补售大米重开重算并再核准，继续批准和传送集团原草案。',
           True,ok,'144')


def batch(v,a):
    original=signed(v,'CN01',MILK)
    first=group(v)
    other=group(v,branches=['CN01'])
    ack=file(v,first)
    p='/group/filings/'+ack['id']
    v.post(p+'/approve')
    accepted=v.response(other+'/approve')
    if 'error' not in accepted:
        second=v.response(other+'/send')
    else:
        second=accepted
    if 'error' not in second:
        ref=second['central_ref']
        v.post('/group/filings/'+ref+'/reject',reason='同月已报送')
    current=v.get('/settlements/'+original['id'])
    a.note(225,'集团合并','重复送报','重复草稿被退回时，解除了另一份已批准报送的门店锁定',
           G+'reflect','退回时按月结单号清空报送时间，缺少对其他生效报送的引用核对',
           '两个组分别拟同店同月草稿，一份已由集团接收，另一份被退回；原月结仍应保持已报。',
           True,bool(current['exported']),'144')


def draft(v,**kw):
    options=dict(name='年度商品规划',fiscal_year=int(day(v,0)[:4]))
    return '/budgets/'+v.post('/budgets',**{**options,**kw})['scheme']


def annual(v,a):
    p=draft(v)
    result=v.post(p+'/allocate',weights=[1]*12,branch='CN01',net=1000000,transactions=1000,overhead=70000)
    row=result['departments'][0]
    a.note(226,'经营预算','分摊守恒','年度预算按月分配后十二个月合计不等于年初批复',
           A+'allocate','逐月独立舍入金额和笔数，未处理分摊尾差',
           '年度1万元和1000笔按12个月等权分配，对照分配前后的总计。',
           [1000000,1000],[row['net'],row['transactions']],'133')
    v.post(p+'/allocate',weights=[1]*12,branch='US02',net=1200000,transactions=1000,exchange_rate='7.10')
    old=v.get(p)['totals']['net']
    shift=v.response(p+'/shift',branch='US02',destination='CN01',period=day(v,0)[:7],amount=10000)
    a.note(227,'经营预算','币种调剂','跨币种门店间调剂预算直接转移原币整数',
           A+'move','调出方与调入方共用未折算的 amount，重新保存时又分别换算',
           '从西岸门店转100美元销售预算至江湾店，按两边预算汇率检查集团目标是否守恒或提示换算。',
           True,'error' in shift or shift['totals']['net']==old,'144')
    copy=v.post(p+'/copy',name='补充门店')
    extra='/budgets/'+copy['scheme']
    v.post(extra+'/rows',rows=[{'branch':'CN05','period':day(v,0)[:7],'net':12000}])
    changed=v.get(p+'/versions',other=copy['scheme'])
    a.note(228,'经营预算','版本比较','预算新版新增门店推高总额，差异清单却显示没有变化',
           A+'variance','用旧版本行向新版本做左连接，新增预算行在明细中无来源',
           '按旧方案复制同年新版，补列南湖店一行120元，看版本对照是否列新增网点。',
           True,any(r['store_id']=='CN05' for r in changed['changes']),'233')


def plan(v,a):
    p=draft(v)
    v.post(p+'/allocate',weights=[1]*12,net=12000,visitors=6000,transactions=2400,minutes=12000)
    copy=v.post(p+'/copy',name='工时修订')
    record=v.get(p+'/rows',period=day(v,0)[:7])['items'][0]
    v.post('/budgets/'+copy['scheme']+'/rows',rows=[{**record,'branch':'CN01','minutes':2000}])
    diff=v.get(p+'/versions',other=copy['scheme'])
    a.note(229,'经营预算','指标覆盖','单独调整排班分钟后版本比较遗漏变更',
           A+'variance','比较条件只覆盖报表金额和小票数，未列客流及用工分钟指标',
           '同期间同门店，仅把某月排班1000分钟调到2000分钟，复核修订明细。',
           1,diff['count'],'233')
    forecast=v.get(p+'/forecast',through=day(v,0)[:7])
    a.note(230,'经营预算','缺报与零业绩','未收到任何经营报表的年度预测自动归零',
           A+'forecast','把日历上已过去但没有合并报送的月份当作零业绩，以零完成率外推余期',
           '门店只有预算，还没有报送任何月报，查看滚动预测是否保留原计划或注明无历史。',
           True,forecast.get('forecast') in (None,12000) or forecast.get('status')=='unavailable','233')


scenarios=[trial,resend,batch,annual,plan]
