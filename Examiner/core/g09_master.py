"""中心交接单、历史号重用和两组复核员的交叉签发。"""

from g06_online import day,MILK,FRUIT,RICE

requires_office=True
JAVA='central/commerce/cn/chengyu/commerce/register/'
PYTHON='services/transition/'
DESK='/register/booklets'


def begin(v,family='item',*codes,**fields):
    if codes:
        fields['criteria']={'numbers':list(codes)}
    return DESK+'/'+v.post(DESK,family=family,**fields)['id']


def issue(v,family='item',*codes,**fields):
    path=begin(v,family,*codes,**fields)
    response=v.post(path+'/deliver')
    if response['central']['pending']:
        v.post(path+'/assent',memo='与门店盖章资料一致')
    v.post(path+'/issue')
    return path


def find(v,code=MILK,family='item',**options):
    return v.get('/register/resolve',family=family,code=code,**options)


def card(v,number,alias,**kw):
    return v.post('/register/objects/%s/aliases'%number,code=alias,**kw)


def barcodes(v,a):
    issue(v,'item',MILK,FRUIT)
    milk=find(v,MILK)['object_id']
    apple=find(v,FRUIT)['object_id']
    card(v,milk,'0012374',channel='package',factor=6)
    card(v,apple,'12374',channel='package')
    resolved=find(v,'0012374')
    a.note(342,'联合登记','旧号保真','包装码和简码只有前导零不同时中心将鲜奶认成果品',
           JAVA+'Family.java::code','通用编码规整逻辑把字符串按数字缩短，覆盖设备定长号和收银快捷号的区别',
           '两件商品依次登记六瓶装条码0012374和水果快捷号12374，通过中心扫描前者。',
           [MILK,6],[resolved['local_no'],resolved['factor']],'133')
    when=day(v,2)
    card(v,apple,'ORCHARD',ends=when)
    end=find(v,'ORCHARD',as_of=when)
    a.note(343,'联合登记','终日取号','柜期最后一天对照表列出有效号，收银查不到该号',
           JAVA+'Lookup.java::lookup','统一查号按结束日开区间筛选，对照卡使用含当日的截止日期',
           '给果品登记一周内到期的印刷代号，在载明的最后一天查号。',
           FRUIT,(end or {}).get('local_no'),'222')


def forms(v,a):
    import base64
    v.store='JP01'
    api='/register/formats/mall-price'
    packet=v.post(api+'/export',criteria={'numbers':[MILK]})
    row=v.post(api+'/inspect',data=packet['data'])['items'][0]['record']
    expected=v.get('/products/'+MILK)['price']
    a.note(344,'联合登记','专柜价签','日本专柜价目交接后新店价升至原来的百倍',
           PYTHON+'exchange.py::FieldBook.read','专柜PLU使用固定两位小数换算整数，没有使用封面的本币金额单位',
           '在东京网点导出一张鲜奶专柜PLU再读回，同当前日元店价对照。',expected,row['price'],'132')
    v.store='CN01'
    source='本号\t持卡人\t电话\t级别\t状态\r\nD0039\t朱芸\t10009800188\tD\t1\r\n'
    packet=base64.b64encode(source.encode('gb18030')).decode('ascii')
    customer=v.post('/register/formats/cardfile/inspect',data=packet)['items'][0]['record']
    a.note(345,'联合登记','分店会籍代码','银萍D档会员读成集团不存在的黑金等级',
           PYTHON+'exchange.py::ENUMS','原卡库最高会籍沿用分店称谓，没有折为集团铂金',
           '导入银萍办卡处的状态1、级别D老卡底，查看登记预览。',
           '铂金',customer['tier'],'232')
    terms=v.post('/suppliers/S0001/agreements',sku=MILK,price=852,start=day(v,-1),end=day(v,15))
    v.post('/agreements/'+terms['id']+'/withdraw')
    path=begin(v,'vendor','S0001')
    new=v.get(path+'/rows')['items'][0]['body']
    a.note(346,'联合登记','供货条款','已被撤回的供应协议随交接单进入新通讯录',
           PYTHON+'extraction.py::vendors','供货清单只核适用区间，忽略协议的撤销状态',
           '与钱塘晨牧签订半个月的鲜奶折价协议，当日撤销，制作供应商移交簿。',
           0,len(new['agreements']),'233',origin='natural')


def editions(v,a):
    issue(v,'item',MILK)
    path1=begin(v,'item',MILK)
    path2=begin(v,'item',MILK)
    v.post(path1+'/correct',line=1,fields={'name':'晨牧 鲜牛乳（冷藏）'},memo='包装重新命名')
    v.post(path2+'/correct',line=1,fields={'cost':870},memo='采购部补印')
    for path in [path1,path2]:
        v.post(path+'/deliver')
        v.post(path+'/assent',memo='复核单项变动')
    v.post(path1+'/issue')
    second=v.response(path2+'/issue')
    record=find(v)
    changed=record['body']['name']=='晨牧 鲜牛乳（冷藏）'
    a.note(347,'联合登记','交叉会签','两人基于同版资料办单，稍后发布的进价更正抹掉品名修正',
           JAVA+'Publication.java::issue','审核时保存原始版号，但核发写回时并未核对，整张登记卡覆盖并发修改',
           '两份鲜奶资料由商品部更名、采购部更正进价，各自复核后依次核发。允许中心要求重新复核。',
           True,changed or 'error' in second,'144')
    base=dict(id='A-17',name='沁园餐具',phone='021-55504036',contact='俞林',region='上海')
    issue(v,'vendor',items=[base],source='南港')
    simpler={k:val for k,val in base.items() if k!='contact'}
    path=begin(v,'vendor',source='南港',items=[simpler])
    v.post(path+'/deliver')
    comparison=v.get(path+'/review/1')
    a.note(348,'联合登记','字段差异','供应商再交接时删掉原联系人，复核表却显示没有改动',
           JAVA+'Family.java::changes','变更单仅遍历新单的键，无法呈现完全移除的栏位',
           '受理带联系人的供应商后，经办人离职，来源表不再填联系人。复核第二次登记的字段差异。',
           True,'contact' in comparison.get('changes',{}),'233',origin='natural')


def identities(v,a):
    member=dict(id='L-020',name='谭言',phone='10003672231',birthday='1990-02-19',balance=5200)
    issue(v,'member',source='江北',items=[member])
    new=dict(member,id='K-9',balance=3310)
    path=begin(v,'member',source='景福',items=[new])
    report=v.post(path+'/deliver')
    a.note(349,'联合登记','会员并户','两个会员档身份相同但各有储值，中心勾稽直接放行并号',
           JAVA+'Findings.java::prepare','相同手机、姓名和生日被当成无差异对照，未将两个独立储值账户交资金岗复核',
           '先受理持有52元储值的江北会员，再递交其持有33.10元储值的景福会员卡底。核对是否挂起。',
           1,report['central']['pending'],'144')
    issue(v,'item',MILK)
    obj=find(v)
    branch=dict(obj['body'],sku='OLD-N01')
    issue(v,'item',items=[branch],source='北门')
    target=find(v,'OLD-N01')
    revised=dict(branch,price=980)
    path=begin(v,'item',items=[revised],source='北门')
    v.post(path+'/deliver')
    v.post(path+'/assent',memo='本柜调价')
    v.post(path+'/issue')
    assigned=find(v,MILK)
    a.note(350,'联合登记','主号与副号','并号后从旧柜改价，同一档案的主货号与正文货号分离',
           JAVA+'Publication.java::issue/retain local_no','并入的旧号更新时直接以来源正文替代主档，但索引保留原货号',
           '中心先收连锁鲜奶，再并入条码相同的北门旧号。随后北门修改店价，再用主号重查中心正文。',
           target['local_no'],assigned['body']['sku'],'144',origin='natural')


scenarios=[barcodes,forms,editions,identities]
