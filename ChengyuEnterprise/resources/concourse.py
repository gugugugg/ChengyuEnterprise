"""各店招商登记卡。面积以百分之一平方米记录，门宽为厘米。"""

from infrastructure.runtime import encode


PARTNERS = {
    'CN':[
        ('麦香屋','麦香屋食品有限公司','烘焙','钱菁'),
        ('云间','云间咖啡商贸社','茶饮','江绍陶'),
        ('三秋纸事','三秋礼品与纸业有限公司','文具','彭小春'),
        ('北海良品','北海良品水产经营部','海味','余玥'),
        ('瓷与木','瓷与木生活用品有限公司','日用','李清川'),
        ('怀谷','怀谷农副产品合作社','生鲜','席秋实'),
        ('栖云茶社','岚岭栖云商贸有限公司','茶饮','徐川')
    ],
    'JP':[
        ('南町パン','南町製パン商会','烘焙','佐野 杏'),
        ('朝の庭','朝の庭珈琲社','茶饮','長谷 直'),
        ('水彩文具','水彩文具店','文具','竹中 海'),
        ('千浜','千浜物産','海味','森本 凪'),
        ('いとや','生活道具いとや','日用','吉田 青'),
        ('みのり市','みのり市協同組合','生鲜','近藤 陽'),
        ('谷の香','谷の香茶舗','茶饮','西野 雪')
    ],
    'US':[
        ('Mill Bakery','Mill Bread Co.','烘焙','Lilian Cole'),
        ('Park Coffee','Park Coffee Works','茶饮','Maggie Lin'),
        ('Pine Press','Pine Press Paper','文具','Andy Brook'),
        ('Pier Nine','Pier Nine Foods','海味','Sam Crane'),
        ('Clay & Oak','Clay & Oak Ware','日用','Leo Shaw'),
        ('The Row','The Row Growers','生鲜','Wendy Miller'),
        ('Lowhill','Lowhill Tea Merchants','茶饮','Wade Ray')
    ]
}


OCCUPIED = (
    ('B1-11','B1','早餐街','烘焙工坊',3650,475,'F01','category','现烤烘焙'),
    ('B1-12','B1','早餐街','咖啡档',1575,310,'F01','brand','云间'),
    ('1F-02','1F','连廊','手帐柜',2440,400,'C02','category','办公文具'),
    ('B1-18','B1','风土集','海味店',1800,350,'D20','brand','北海'),
    ('1F-05','1F','西厅','餐具馆',5400,550,'D20','category','厨房餐具'),
    ('B1-21','B1','风土集','果品直销',3200,460,'F01','brand','果园直采'),
    ('1F-09','1F','中庭','茶器厅',4350,460,'C02','category','茶叶茶具')
)
VACANT = (
    ('1F-07','1F','西厅','季节台',1500,250,'island'),
    ('2F-03','2F','南厅','成衣专柜',7800,635,'shop'),
    ('2F-08','2F','扶梯间','修理台',900,200,'service'),
    ('B1-15','B1','早餐街','档口',1830,310,'stall')
)
LEADERS = ('叶成','王桐','杨筱','吴天','窦文','周怀秋','冯佳')
FIRST_DAY = '2020-01-01'
STAMP = '2020-01-01T08:30:00+08:00'


def companies(db, region, currency):
    for k,(alias,name,kind,contact) in enumerate(PARTNERS[region],1):
        number = region+'-M%02d'%k
        group = region+'-FOOD' if k in (1,2) else number
        db.execute(
            '''INSERT INTO tenant(id,name,alias,registration,category,base_currency,group_code,
               legal_name,contact,opened,status,collector,minimum,combine,hold,operator,changed)
               VALUES(?,?,?,?,?,?,?,?,?,?,'active','bank',0,1,0,?,?)''',
            (number,name,alias,region+'Z-301%03d'%k,kind,currency,group,contact,contact,
             FIRST_DAY,'招商科',STAMP))
        db.execute(
            """INSERT INTO tenant_destination(id,tenant,currency,channel,account_name,
               reference,bank,valid_from,state,applicant,applied,signer,signed)
               VALUES(?,?,?,'bank',?,?,?,?,'valid',?,?,?,?)""",
            (number+'-ACC',number,currency,name,'SY-'+region+'-000%05d'%k,
             '地区结算行',FIRST_DAY,contact,STAMP,'会计室',STAMP))


def facilities(code, label):
    if label in ('烘焙工坊','咖啡档','果品直销','档口'):
        return ['电表','水表','新风','下水','卷闸']
    return ['电表','空调','照明'] if code.startswith('1F') else ['电表','照明']


def premises(db, shop, index, unit, kind):
    code,floor,zone,name,space,front = unit[:6]
    db.execute(
        '''INSERT INTO mall_unit(store_id,code,floor,zone,name,kind,area,frontage,location,
           line_leader,start_date,facilities) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)''',
        (shop,code,floor,zone,name,kind,space,front,zone+' '+code,
         LEADERS[index%len(LEADERS)],FIRST_DAY,encode(facilities(code,name))))


def network(db, stores):
    if db.execute('SELECT count(*) FROM mall_unit').fetchone()[0]:
        return
    installed = set()
    for key,shop in stores.items():
        region = shop['region']
        currency = shop['currency']
        if region not in installed:
            companies(db,region,currency)
            installed.add(region)
        for i,unit in enumerate(OCCUPIED,1):
            code,floor,zone,name,area,width,plan,axis,selection = unit
            premises(db,key,i,unit,'stall' if floor=='B1' else 'shop')
            if shop['format']=='社区店' and i in (3,5):
                continue
            tenant = region+'-M%02d'%i
            brand = PARTNERS[region][i-1][0]
            lease = key+'-L%02d'%i
            old = key in ('CN05','CN06')
            alias = ('柜%02d'%i) if old else code
            contract = key+'-Y%02d'%i
            db.execute(
                """INSERT INTO counter_right(id,store_id,unit,tenant,trade_name,external_code,
                   starts,space,status,countersign,agreement,handler,modified)
                   VALUES(?,?,?,?,?,?,?,?,'operating',?,?,?,?)""",
                (lease,key,code,tenant,brand,alias,FIRST_DAY,area,'营业部',contract,'招商科',STAMP))
            terms = {
                'billing_group':tenant+'-S' if i in (1,2,6) else lease,
                'monthly_fee':(1500 if currency!='JPY' else 350) if i in (1,2,6) else 0,
                'minimum_sales':25000 if i==2 else 0,'top_up_bp':1000 if i==2 else 0
            }
            db.execute(
                """INSERT INTO mall_contract(id,lease,revision,reference,starts,plan,currency,profile,
                    terms,status,prepared,created,approved,signed,note)
                    VALUES(?,?,1,?,?,?,?,?,?,'signed',?,?,?,?,?)""",
                (contract,lease,'YL-'+key+'-%02d'%i,FIRST_DAY,plan,currency,
                 'classic' if old else 'current',encode(terms),'招商科',STAMP,'区域营运',STAMP,'进场合同'))
            db.execute(
                """INSERT INTO counter_use(id,lease,store_id,effective,kind,value,priority,
                   share_bp,status,operator,created)
                   VALUES(?,?,?,?,?,?,?,10000,'valid',?,?)""",
                (key+'-U%02d'%i,lease,key,FIRST_DAY,axis,selection,
                 40 if axis=='brand' else 30,'商品部',STAMP))
        for i,unit in enumerate(VACANT):
            premises(db,key,i,unit,unit[-1])
