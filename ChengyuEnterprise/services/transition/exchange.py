"""转换分店的商品快照、卡底和协议价簿。"""

import base64
import csv
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP, InvalidOperation
import io

from infrastructure.runtime import BusinessError
from infrastructure.transport import get,post
from resources.exchange import UNITS
from services.transition.extraction import Listing


@dataclass(frozen=True)
class Format:
    name: str
    family: str
    encoding: str
    dialect: str
    columns: tuple
    dates: str = '%Y%m%d'
    prefix: str = ''


FORMATS = {
    'jf-goods': Format('景福商品卡','item','gb18030','excel',(
        ('货号','sku'),('条码','barcode'),('品名','name'),('部组','category'),
        ('规格','size'),('单位','unit'),('称重','weighted'),('牌价','price'),('进价','cost'),
        ('税点','tax_bp'),('箱规','sale_pack'),('品牌','brand'),('产地','origin'),
        ('供应商号','supplier'),('停售','active'),('副码','codes'),
    )),
    'mall-price': Format('专柜 PLU','item','gb18030','excel-tab',(
        ('PLU','sku'),('EAN','barcode'),('TITLE','name'),('DPT','category'),
        ('SPEC','size'),('UNIT','unit'),('PRICE','price'),('BASE','cost'),
        ('VAT','tax_bp'),('STATE','active'),('STYLE','style'),('COLOR','color'),
    ),prefix='@PLU'),
    'osaka': Format('西区商品部','item','cp932','excel',(
        ('商品番号','sku'),('JAN','barcode'),('名称','name'),('分類','category'),
        ('単位','unit'),('価格','price'),('原価','cost'),('税率','tax_bp'),
        ('入数','sale_pack'),('取引先','supplier'),('取扱','active'),
    )),
    'cardfile': Format('银萍卡库','member','gb18030','excel-tab',(
        ('本号','id'),('持卡人','name'),('电话','phone'),('原卡号','card'),
        ('生日','birthday'),('级别','tier'),('办卡日','joined_at'),('状态','status'),
        ('总积分','points'),('储值','balance'),('接收通知','opt_in'),('附言','note'),
    ),dates='%Y/%m/%d'),
    'trade': Format('采供通讯录','vendor','utf-8-sig','excel',(
        ('供应商','id'),('抬头','name'),('税务登记','tax_no'),('地区','region'),
        ('联系人','contact'),('业务电话','phone'),('地址','address'),('付款条件','terms'),
        ('到货期','lead_days'),('级别','grade'),('免运费起算','freight_threshold'),
        ('起订金额','minimum_order'),('本币','currency'),('供货','status'),
    )),
    'event': Format('市调室活动清单','campaign','utf-8-sig','excel',(
        ('案号','id'),('主题','name'),('方式','kind'),('开始','starts'),('结束','ends'),
        ('门槛','threshold'),('优惠','amount'),('比例','rate_bp'),('柜组','category'),
        ('指定货号','sku'),('会籍','tier'),('可合并','stackable'),('级次','priority'),
        ('总预算','budget'),('票根字头','coupon_series'),
    ),dates='%Y-%m-%d'),
}

ENUMS={
    'cardfile':{'status':{'1':'active','2':'frozen','9':'closed'},
                'tier':{'A':'普通','B':'银卡','C':'金卡','D':'黑金'}},
    'trade':{'status':{'是':'active','否':'inactive'}},
    'event':{'kind':{'减额':'minus','扣率':'rate','发券':'coupon','商品组':'bundle',
                     '阶梯':'ladder','对折':'pair','返分':'points','到手价':'price'}},
    'osaka':{'unit':{'本':'瓶','個':'件','枚':'片','箱':'箱','袋':'袋','kg':'kg'}},
}
MONEY={'cost','price','balance','freight_threshold','minimum_order','threshold','amount','budget'}
COUNTS={'points','priority','terms','lead_days','sale_pack'}
RATES={'tax_bp','rate_bp'}
FLAGS={'weighted','opt_in','stackable','active'}
DATES={'starts','ends','birthday','joined_at'}


def fmt(key):
    if key not in FORMATS:
        raise BusinessError('未知的资料交换格式')
    return FORMATS[key]


def number(text):
    return Decimal(text.strip().replace(',','').replace('，','').strip('%％'))


def keytext(value):
    return '' if value is None else str(value).strip()


class FieldBook:
    def __init__(self,ctx,key):
        self.key=key
        self.sheet=fmt(key)
        self.currency=ctx.store['currency']
        self.region=ctx.store['region']
        self.rules={key:dict(pairs) for key,pairs in ENUMS.get(self.key,{}).items()}
        for row in dictionary(ctx,key):
            self.rules.setdefault(row['field'],{})[row['source_value']]=row['value']

    def parse(self,entry):
        raw={field:keytext(entry.get(title)) for title,field in self.sheet.columns}
        currency=raw.get('currency') or self.currency
        row={'currency':currency}
        for field,value in raw.items():
            if value=='':
                continue
            try:
                row[field]=self.read(field,value,currency)
            except (InvalidOperation,ValueError,KeyError) as ex:
                raise BusinessError('栏目 %s 无法换算，原值 %s'%(field,value)) from ex
        if self.sheet.family=='member':
            row['region']=self.region
            if row.get('card'):
                row['cards']=[dict(number=row.pop('card'),status=row.get('status','active'),
                                   opened=row.get('joined_at'),kind='magnetic')]
        if self.sheet.family=='item' and not row.get('weighted'):
            row['weighted']=row.get('unit') in ('kg','公斤','千克')
        return row

    def read(self,field,value,currency):
        if field in self.rules:
            value=self.rules[field].get(value,value)
        if field in MONEY:
            factor=100 if self.key=='mall-price' else UNITS[currency]
            return int((number(value)*factor).to_integral_value(rounding=ROUND_HALF_UP))
        if field in RATES:
            return int((number(value)*100).to_integral_value(rounding=ROUND_HALF_UP))
        if field in COUNTS:
            return int(number(value))
        if field in FLAGS:
            if field=='active' and self.key=='jf-goods':
                return value not in ('1','Y','是')
            return value.lower() in ('1','y','是','可','true','販売')
        if field in DATES:
            return datetime.strptime(value,self.sheet.dates).date().isoformat()
        if field=='codes':
            result=[]
            for pair in value.split('|'):
                code,_,units=pair.partition('/')
                result.append(dict(code=code,ratio=int(units or 1)))
            return result
        return value

    def write(self,field,entry):
        value=entry.get(field)
        if field=='card':
            card=next((c for c in entry.get('cards',[]) if c['status']=='active'),None)
            return card['number'] if card else ''
        if value is None or value=='':
            return ''
        if field in self.rules:
            reverse={v:k for k,v in self.rules[field].items()}
            return reverse.get(str(value),value)
        if field in MONEY:
            unit=UNITS[entry.get('currency') or self.currency]
            return format(Decimal(value)/unit,'.2f') if unit>1 else str(value)
        if field in RATES:
            return format(Decimal(value)/100,'.2f')+'%'
        if field in FLAGS:
            if self.key=='osaka':
                return '販売' if value else '停止'
            if field=='active' and self.key=='jf-goods':
                return '0' if value else '1'
            return '1' if value else '0'
        if field in DATES:
            return date.fromisoformat(value[:10]).strftime(self.sheet.dates)
        if field=='codes':
            return '|'.join('%s/%s'%(code['code'],code['ratio']) for code in value)
        return value

    def decode(self,data):
        blob=base64.b64decode(data)
        sheet=self.sheet
        stream=io.TextIOWrapper(io.BytesIO(blob),encoding=sheet.encoding,newline='')
        if sheet.prefix:
            title=stream.readline().strip().split('\t')
            if title[0]!=sheet.prefix:
                raise BusinessError('移交封面缺少 '+sheet.prefix)
        reader=csv.DictReader(stream,dialect=sheet.dialect)
        names=[title for title,_ in sheet.columns]
        columns=reader.fieldnames or []
        required=names[0]
        if required not in columns:
            raise BusinessError('请核对列名，首列为'+required)
        for row in reader:
            try:
                yield self.parse(row),row
            except BusinessError as ex:
                raise BusinessError('移交表第%d行，%s'%(reader.line_num,ex)) from ex

    def encode(self,rows):
        stream=io.StringIO(newline='')
        sheet=self.sheet
        writer=csv.writer(stream,dialect=sheet.dialect,lineterminator='\r\n')
        if sheet.prefix:
            writer.writerow([sheet.prefix,'02',self.currency])
        writer.writerow([title for title,_ in sheet.columns])
        count=0
        for row in rows:
            writer.writerow([self.write(field,row) for _,field in sheet.columns])
            count+=1
        data=stream.getvalue().encode(sheet.encoding,errors='replace')
        return dict(profile=self.key,encoding=sheet.encoding,size=len(data),count=count,
                    data=base64.b64encode(data).decode('ascii'))


def dictionary(ctx,profile):
    return ctx.rows(
        '''SELECT * FROM transfer_dictionary WHERE store_id=? AND profile=?
           ORDER BY field,source_value''',(ctx.store_id,profile))


@get('/register/formats')
def profiles(ctx):
    return [dict(profile=k,family=v.family,name=v.name,encoding=v.encoding,columns=v.columns,
                 separator='tab' if v.dialect=='excel-tab' else 'comma',dates=v.dates)
            for k,v in FORMATS.items()]


@get('/register/formats/<profile>')
def rules(ctx,profile):
    book=FieldBook(ctx,profile)
    return dict(profile=profile,dictionary=book.rules,local=dictionary(ctx,profile))


@post('/register/formats/<profile>')
def assign(ctx,profile):
    field,old,new=ctx.fields('field','from','to')
    if field not in dict(fmt(profile).columns).values():
        raise BusinessError('该表无此栏目')
    ctx.db.execute(
        '''INSERT OR REPLACE INTO transfer_dictionary VALUES(?,?,?,?,?,?,?,?)''',
        (ctx.store_id,profile,field,old,new,ctx.data.get('explanation'),ctx.data.get('operator'),ctx.now))
    return rules(ctx,profile)


@post('/register/formats/<profile>/inspect')
def inspect(ctx,profile):
    data,=ctx.fields('data')
    book=FieldBook(ctx,profile)
    limit=int(ctx.data.get('limit',30))
    rows=[]
    n=0
    for n,(entry,original) in enumerate(book.decode(data),1):
        if n<=limit:
            rows.append(dict(line=n,source=original,record=entry))
    return dict(profile=profile,count=n,items=rows)


@post('/register/formats/<profile>/export')
def export(ctx,profile):
    book=FieldBook(ctx,profile)
    listing=Listing(ctx,book.sheet.family,ctx.data.get('criteria') or {},ctx.data.get('as_of',ctx.today))
    return book.encode(listing.generate())
