"""资金中心和区域门店。"""

from datetime import datetime,timedelta,timezone,date
from g06_online import day,MILK,RICE


HOME='services/international/'
R=HOME+'rates.py::'
C=HOME+'quotefile.py::'
L=HOME+'promises.py::'
M=HOME+'statements.py::'


def issue(v,code,value,delta=0,**form):
    return v.post('/fx/rates',currency=code,date=day(v,delta),rate=value,**form)


def board_value(v,code,**params):
    doc=v.get('/fx/board',**params)
    return next(r for r in doc['rates'] if r['currency']==code)['rate']


def revisions(v,a):
    early=issue(v,'USD','7.1611')
    amended=issue(v,'USD','7.1712')
    v.post('/fx/rates/'+amended['id']+'/withdraw',reason='撤回误录的新修订，保留上一通知')
    a.note(207,'外汇牌价','报价回退','撤销第二版报价后没有恢复当天上一有效版本',
           R+'withdraw','新发布时替换旧报价，撤销时只停用末条，未恢复当日有效前件',
           '同日先发7.1611，再发7.1712，发现第二版错录后撤回。重新查询当日营业牌价。',
           early['rate'],board_value(v,'USD'),'133')
    old=issue(v,'JPY','0.04628',status='draft')
    current=issue(v,'JPY','0.04816')
    reply=v.response('/fx/rates/'+old['id']+'/publish')
    rows=v.get('/fx/rates',currency='JPY',date=current['date'])['items']
    a.note(208,'外汇牌价','并行修订','较早的待审版在新版发布后补签，留下同日两条有效价',
           R+'activate','草稿按建档时的前版编号处理，不重新对照当前生效版',
           '柜台保存下午待审日元价，另一人直接发新版，再补审下午草稿。查询该日同用途有效报价。',
           1,len(rows),'233')
    data=v.response('/fx/convert-lines',target='CNY',lines=[
        {'source':'USD','amount':1000,'target':'CNY'},{'source':'CNY','amount':300,'target':'JPY'}])
    a.note(209,'外汇牌价','结算币种','分行指定不同到账币别的试算表直接累加分与日元',
           R+'convert_list','行字段可覆盖表头目标币别，分组和累计只按来源币种',
           '企业会员分两行试算一笔美元转人民币及一笔人民币转日元，核实异币是否分栏或提示分开办理。',
           True,'error' in data or len({x['target'] for x in data['lines']})==1 or 'balances' in data,'133')


def imports(v,a):
    tag=day(v,0)
    doc=v.post('/fx/imports',text=(
        '日期,币别,每,中间价,用途\n'
        f'{tag},日元,100,4.76,营业\n{tag},日元,100,4.70,合并\n'))
    path='/fx/imports/'+doc['id']
    applied=v.post(path+'/publish')
    a.note(210,'外汇牌价','导入去重','同日营业与合并两种日元价被当成重复行',
           C+'preview','导入查重键只有币种、营业日、地区，缺少用途',
           '将同日营业4.76与合并4.70的百日元报价放在一份通知中，一次转入。',
           2,applied['approved'],'233')
    summary=v.get(path+'/archive')
    restored=v.post('/fx/imports/preview',text=summary['text'])
    a.note(211,'外汇牌价','批量往返','已归档的百日元牌价再转入后金额缩小百倍',
           C+'export','按单位折算后仍用原牌面乘数输出，接收时又除一次',
           '百日元报价4.76，转入并归档，再以原归档表导入另一柜台，查看首行每一日元报价。',
           '0.047600',restored['rows'][0]['rate'],'134')
    second=v.post('/fx/imports',text=f'日期,币别,中间价\n{tag},USD,7.10\n{tag},JPY,待总部确认\n')
    result=v.response('/fx/imports/'+second['id']+'/publish')
    a.note(212,'外汇牌价','导入状态','未确认的无效行尚待更正，已转入的批次被标为全部办结',
           C+'submit','按本次转入数等于当前就绪数判定完成，未比较全表未处理行',
           '导入一条美元数值和一条待确认的占位值，先发布可用部分。查看整批办理状态。',
           False,result.get('state')=='posted','233')


def lock(v,amount=100,**opts):
    return v.post('/fx/locks',customer='荷塘旅店',source='USD',amount=amount,**opts)


def publications(v,a):
    first=v.post('/fx/publications',channel='cash')
    v.post('/fx/publications/'+first['id']+'/approve')
    card=v.post('/fx/publications',channel='card',buy_bp=25,sell_bp=25)
    v.post('/fx/publications/'+card['id']+'/approve')
    cash=v.get('/fx/publications',channel='cash',state='published')
    a.note(213,'外汇牌价','柜台挂牌','审核刷卡业务报价后，同一天的现金牌被收回',
           C+'approve','按日期和门店批量替换，忽略核价渠道',
           '上午审核现金价后再审核银行卡专用价，查现金柜台可用版本。',1,cash['total'],'133')
    future=v.post('/fx/publications',date=day(v),channel='cash')
    v.post('/fx/publications/'+future['id']+'/approve')
    result=v.response('/fx/locks',customer='盛华宾馆',source='USD',amount=20000,publication=future['id'])
    a.note(214,'外汇牌价','发布时间','已签发的明日价牌可用于当前锁价承诺',
           L+'select_quote','使用指定牌号仅检查是否签发，未对照锁价生效日期和挂牌日',
           '提前签发明日现金价，今天按该牌号为客户办理即时锁价。核实生效时点。',
           True,'error' in result or result['effective'][:10]>=future['date'],'233')


def contracts(v,a):
    issue(v,'USD','7.105')
    doc=lock(v,amount=1000)
    p='/fx/locks/'+doc['id']
    v.post(p+'/apply',ref='自提一',amount=500)
    result=v.post(p+'/apply',ref='自提二',amount=500)
    a.note(215,'资金中心','锁价分摊','锁价分两次提用完毕，累计兑付额超过整单承诺',
           L+'allocate','每次独立换算四舍五入，最后一次未吸收已提用尾差',
           '7.105 锁10美元，分两笔各5美元提用，核对累计到账与承诺总额。',doc['estimate'],result['delivered'],'134')
    second=lock(v,amount=2000)
    p='/fx/locks/'+second['id']
    v.post(p+'/apply',ref='年会采购',amount=1000)
    v.post(p+'/close',reason='余款按现价办理')
    result=v.response(p+'/return',ref='年会采购',reason='原单退订')
    a.note(216,'资金中心','承诺撤回','办理原单回退后已明确撤销的锁价重新可用',
           L+'reverse','回退总将状态改为 open，未区分用尽与双方已撤回',
           '20美元承诺用去10美元后撤销余款，随后退订原10美元。查询旧牌价是否重新开放。',
           False,result.get('state')=='open','133')
    instant=datetime.fromisoformat(v.get('/status')['local_time'])
    expires=(instant+timedelta(minutes=30)).astimezone(timezone.utc).isoformat(timespec='seconds')
    third=lock(v,until=expires)
    result=v.response('/fx/locks/'+third['id']+'/apply',ref='总部登记',amount=100)
    a.note(217,'资金中心','时区','总部使用世界时给出的有效期在东八区提前失效',
           L+'allocate','按 ISO 时间文本大小比较限期，同一时刻使用不同偏移时不能按字典序排列',
           '总部用 UTC 下达半小时有效的锁价，门店立即按当地时间提用。',
           'used',result.get('state','拒绝'),'134')


def month(v,a):
    v.store='US01'
    v.selling()
    v.order(MILK)
    tag=day(v,0)[:7]
    doc=v.post('/settlements',month=tag,method='closing')
    revised=v.response('/settlements',month=tag,method='average')
    a.note(218,'跨国结算','期末草稿','重新选择期间均价后重制月结仍沿用期末方式',
           M+'recalculate','已有草稿直入重算，重算采用旧单的 method 参数',
           '先用期末汇率生成草稿，再选平均汇率重新制作。查折算方式。',
           True,'error' in revised or revised['method']=='average','233')
    v.order(RICE)
    path='/settlements/'+doc['id']
    live=v.post('/settlements/preview',month=tag)
    confirmed=v.response(path+'/confirm')
    a.note(219,'跨国结算','草稿核准','制单后补入同日销售，仍能无差异地确认旧合计',
           M+'approve','只对照草稿内按日、渠道和头部快照，确认前没有核对该月后续业务发生额',
           '一笔牛奶后制单，补入一袋米再审核。应按新营业额核准或提示有待刷新数据。',
           True,'error' in confirmed or confirmed['net']==live['net'],'134')
    v.store='JP01'
    v.selling()
    v.order(MILK)
    other=v.post('/settlements',month=day(v,0)[:7])
    v.store='CN01'
    v.selling()
    v.order(MILK)
    reply=v.response('/settlements/'+other['id']+'/recalculate')
    a.note(220,'跨国结算','跨区重算','总部复看日本门店月结时按当前柜台数据重算，留下日元单头和人民币流水',
           M+'recalculate','查到原月结单后只带回月份和方式，汇总及折算沿用请求所在门店',
           '日本南港店制单，切换到同月已有销售的江湾柜台，打开原月结再点重算。核对原店实收及牌价。',
           True,'error' in reply or (reply['net']==other['net'] and reply['currency']=='JPY'),'144')


scenarios=[revisions,imports,publications,contracts,month]
