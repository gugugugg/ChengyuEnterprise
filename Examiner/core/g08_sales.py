"""经营分析、营业员交接和按原单回看。"""

from datetime import datetime,timedelta
from g06_online import day,MILK,FRUIT,RICE
from g03_finance import refund,item


ROOT='services/reporting/'
S=ROOT+'sales.py::'
D=ROOT+'dimensions.py::'
N=ROOT+'network.py::'
BASE='/reports/sales'


def trading(v,start,operator='方晴'):
    if v.app:
        from infrastructure.runtime import Clock
        v.app.clock=Clock(start+'T10:00:00+08:00')
    v.selling(operator=operator)


def next_day(v):
    last=v.get('/shift')
    v.post('/shift/close',actual_cash=last['expected_cash'])
    trading(v,day(v,1))


def staff(v,a):
    v.selling(operator='张琳')
    ticket=v.order(MILK)
    cells=v.get(BASE,group='hour')['rows']
    a.note(252,'营业分析','营业时段','营业小时图将本地上午交易算入凌晨',
           D+'BILLING','对带时差的营业时间直接用 SQLite strftime 提取小时，自动归入通用时',
           '江湾柜台上午开班销售一瓶奶，按营业时段查交易在当日的分组。',
           ticket['created_at'][11:13],cells[0]['code'],'233')
    before=v.get('/shift')
    v.post('/shift/close',actual_cash=before['expected_cash'])
    v.selling(operator='庄彤')
    refund(v,ticket['id'],item())
    by_person=v.get(BASE,group='operator')['rows']
    amount=sum(r['refunds'] for r in by_person if r['code']=='庄彤')
    a.note(253,'营业分析','退货经办','交班后办理退回，退款被记给了原售货人',
           D+'BILLING','经办人维度未使用退款业务单的实际操作人，继续套用原小票',
           '张琳收款后交班，庄彤开班办理退款，对照营业员退货统计。',
           ticket['net'],amount,'233')


def dimension(v,a):
    v.selling()
    v.order(MILK,RICE)
    table=v.get(BASE+'/matrix',columns='category',rows='operator',measure='tickets')
    a.note(254,'营业分析','交叉表','跨部门小票在交叉表行合计重复计数',
           S+'matrix','交叉格子已按单号去重，行列小计又把各部门的不同单数相加',
           '一张小票购买牛奶和大米，按营业员和部门交叉计票，核对营业员行合计。',
           1,table['rows'][0]['total'],'233')
    prior=v.order(MILK,RICE,payments=[{'method':'cash','amount':1280},{'method':'card','amount':7000}])
    detail=v.get(BASE+'/detail',group='method',code='cash')
    total=sum(r['amount'] for r in detail['items'] if r['id']==prior['id'])
    a.note(255,'营业分析','支付穿透','混合支付从现金渠道下钻得到商品全额，超过现金实收',
           S+'drill_down','付款明细只用于选单，明细金额使用未按该付款渠道分配的商品销售额',
           '现金12.80元和银行卡70元付同单，从支付渠道点入现金明细，汇总该单分摊值。',
           1280,total,'134')


def visitors(v,a):
    v.selling()
    member='M000001'
    v.order(MILK,member_id=member)
    next_day(v)
    v.order(RICE,member_id=member)
    report=v.get(BASE,group='day')
    a.note(256,'营业分析','会员实人数','同一位顾客连续两日购物被当作两位不同会员',
           S+'collect','跨日合计会员数沿用每天去重人数的加总值，未按整段期间去重',
           '同一位会员周末每天来店购物一次，按日打印两日实际会员数合计。',
           1,report['totals']['members'],'233')
    form=v.get(BASE+'/comparison',group='sku',range='today')
    old=next((r for r in form['rows'] if r['code']==MILK),None)
    a.note(257,'营业分析','同环比','上期动销、本期停销的商品从环比明细消失',
           S+'compare','以上本期商品集为查询主表，未并入只有比较期数据的货号',
           '昨日只售鲜奶，今日只售大米，查询两日货号环比中鲜奶的下降额。',
           -1290,old and old['measures']['net']['variance'],'233')


def volume(v,a):
    v.selling()
    v.order(MILK)
    next_day(v)
    v.order(MILK)
    v.order(MILK)
    result=v.get('/reports/network/contribution',branches='CN01',range='today')
    row=result['rows'][0]
    a.note(258,'营业分析','增长归因','单价不变只增加一笔客流，约半数被归因为价格上涨',
           N+'contribution','基期客单价用基期收入除以当期票数，数量变动与价格变动同时失真',
           '上期一瓶牛奶，本期两张同价牛奶小票，比较量价和汇率分别贡献多少。',
           [1290,0,0],[row['volume'],row['price'],row['exchange']],'234')


scenarios=[staff,dimension,visitors,volume]
