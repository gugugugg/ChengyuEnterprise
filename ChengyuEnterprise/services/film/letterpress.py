"""凭单影印行。金额和数量保留入卷时的计量，不跟随商品主档改名。"""

from decimal import Decimal
import unicodedata

from infrastructure.runtime import BusinessError


PAYMENTS={'cash':'现金','card':'银行卡','wallet':'移动支付','balance':'储值','gift':'购物卡',
          'mixed':'混合','voucher':'礼券','wechat':'扫码','alipay':'扫码','credit':'挂账'}
SECTIONS={'available':'可售','inspect':'待验','damaged':'破损','return':'退货','sale':'销售',
          'issued':'已开发票','closed':'已交班','posted':'已记账','void':'作废','paid':'已付款',
          'partial':'已退部分','refunded':'已退清','draft':'草稿','reversed':'已冲销'}


def cells(value):
    return sum(advance(ch) for ch in value)


def advance(ch):
    if unicodedata.combining(ch):
        return 0
    return 2 if unicodedata.east_asian_width(ch) in ('W','F') else 1


def flow(value,width):
    used=0
    out=[]
    for ch in value:
        size=advance(ch)
        if used+size>width and out:
            yield ''.join(out)
            out=[]
            used=0
        out.append(ch)
        used+=size
    if out:
        yield ''.join(out)


def quantity(value):
    if value is None:
        return ''
    return ('%.3f'%(Decimal(value)/1000)).rstrip('0').rstrip('.')


def currency(value,unit):
    if value is None:
        return '—'
    if unit=='JPY':
        return str(value)
    return format(Decimal(value)/100,'.2f')


def digits(bp):
    return str((Decimal(bp)/100).normalize().to_eng_string())+'%'


def substitute(value):
    return SECTIONS.get(value,value or '')


class Sheet:
    def __init__(self,width,money):
        self.width=width
        self.money=money
        self.rows=[]

    def text(self,value,indent=0):
        prefix=' '*indent
        for piece in str(value or '').expandtabs(4).splitlines() or ['']:
            if not piece:
                self.rows.append('')
                continue
            for row in flow(piece,self.width-indent):
                self.rows.append(prefix+row)

    def center(self,value):
        for row in flow(value,self.width):
            self.rows.append(' '*((self.width-cells(row))//2)+row)

    def border(self,mark='-'):
        self.rows.append(mark*self.width)

    def pair(self,label,content):
        if content is None:
            return
        title=str(label)
        value=str(content)
        space=self.width-cells(title)-cells(value)
        if space<1 or '\n' in value:
            self.text(title)
            self.text(value,2)
        else:
            self.rows.append(title+' '*space+value)

    def field(self,label,content):
        if content not in ('',None):
            self.text(label+' '+str(content))

    def amount(self,label,value):
        self.pair(label,currency(value,self.money))

    def price(self,value):
        return currency(value,self.money)

    def payment(self,row):
        self.amount(PAYMENTS.get(row['method'],row['method']),row.get('amount'))
        if row.get('reference'):
            self.text('凭据 '+row['reference'],2)


class Impression:
    def __init__(self,volume,paper):
        self.volume=volume
        self.source=paper
        self.body=paper['payload']
        self.sheet=Sheet(volume['line_width'],paper['currency'])

    def header(self):
        s=self.sheet
        r=self.source
        s.center(self.volume['branch']+'   '+r['title'])
        s.center(r['reference'])
        s.pair(r['day'],r['occurred'][11:19])
        s.pair(r['operator'] or '',r['currency'])
        if r.get('client'):
            s.field('顾客',r['client'])
        if r.get('shift') and r['kind']!='shift':
            s.field('班次',r['shift'])
        s.border('=')

    def sale(self):
        s=self.sheet
        p=self.body
        for r in p['lines']:
            s.text('%02d  %s'%(r['position'],r['name']))
            s.pair(' '+r['sku'],r['barcode'])
            s.amount(' '+quantity(r['qty_milli'])+r['unit']+' × '+s.price(r['price']),r['gross'])
            if r['discount']:
                s.amount('  行折让',-r['discount'])
            if self.volume['purpose']=='finance':
                s.pair('  税 '+digits(r['tax_bp']),s.price(r['tax']))
                s.amount('  扣后',r['net'])
        s.border()
        s.amount('合计',p['gross'])
        if p['discount']:
            s.amount('折让',-p['discount'])
        s.amount('实收',p['net'])
        s.amount('其中税额',p['tax'])
        for payment in p['payments']:
            s.payment(payment)
        if p['change']:
            s.amount('找零',p['change'])
        if p['points_used']:
            s.pair('积分抵扣',p['points_used'])
        s.field('用券',p['coupon'])
        if p['refunded']:
            s.amount('入卷时累计退款',p['refunded'])

    def refund(self):
        s=self.sheet
        p=self.body
        s.field('原票',p['order_id'])
        if p['store_id']!=p['sale_store']:
            s.pair('原销售店',p['sale_store'])
        s.field('受理',p.get('service_id'))
        s.field('事由',p['reason'])
        for r in p['lines']:
            s.text('原行 %d  %s'%(r['original_position'],r['name']))
            s.pair(r['sku'],substitute(r['kind']))
            s.amount(' 退 '+quantity(r['qty_milli']),-r['amount'])
            s.field('批次',r.get('batch'))
            if self.volume['purpose']=='finance':
                s.amount(' 原进价',r.get('cost'))
                s.field('流水',r.get('movement'))
        s.border()
        s.amount('退还顾客',p['amount'])
        s.amount('其中税额',p['tax'])
        for pay in p['payments']:
            s.payment(pay)
        for field,label in [('debit_points','扣回积分'),('credit_points','退回积分')]:
            if p.get(field):
                s.pair(label,p[field])

    def voucher(self):
        s=self.sheet
        p=self.body
        s.field('原单',p['ref'])
        s.field('摘要',p['memo'])
        debit=credit=0
        for line in p['lines']:
            s.text('%s %s'%(line['account'],line['account_name']))
            if line['memo'] and line['memo']!=p['memo']:
                s.text(line['memo'],2)
            if line['dimension']:
                s.field('核算',line['dimension'])
            if line.get('counterpart'):
                s.field('对方',line['counterpart'])
            if line['debit']:
                s.amount('  借',line['debit'])
            if line['credit']:
                s.amount('  贷',line['credit'])
            debit+=line['debit']
            credit+=line['credit']
        s.border()
        s.amount('借方合计',debit)
        s.amount('贷方合计',credit)
        s.field('冲销凭证',p['reversed_by'])

    def invoice(self):
        s=self.sheet
        p=self.body
        s.field('抬头',p['title'])
        s.field('税号',p['tax_no'])
        s.field('原发票',p['original'])
        s.field('说明',p.get('reason'))
        current=None
        for line in p['lines']:
            if current!=line['ticket_id']:
                current=line['ticket_id']
                s.field('销售',current)
            s.text('%s %s'%(line['sku'],line['name']))
            s.amount(' '+quantity(line['qty_milli']),line['total'])
            s.amount(' 税 '+digits(line['tax_bp']),line['tax'])
        s.border()
        s.amount('不含税',p['amount'])
        s.amount('税额',p['tax'])
        s.amount('价税合计',p['total'])
        for credit in p['credits']:
            s.amount('红单 '+credit['id'],credit['total'])

    def shift(self):
        s=self.sheet
        p=self.body
        s.pair('开班',p['opened_at'][:19].replace('T',' '))
        s.pair('交班',p['closed_at'][:19].replace('T',' '))
        s.amount('备用金',p['opening'])
        s.pair('销售张数',p['tickets'])
        s.amount('销售',p['sales'])
        s.amount('退货',p['refunds'])
        for pay in p['payments']:
            s.payment(pay)
        s.border()
        for key,title in [('turnover','净额'),('cash_in','另收'),('cash_out','支出'),
                          ('expected_cash','钱箱应有'),('actual_cash','实点'),('difference','长短')]:
            s.amount(title,p[key])
        s.field('备注',p.get('note'))

    def movement(self):
        s=self.sheet
        p=self.body
        s.pair('作业仓',p['warehouse_id'])
        s.pair('业务',substitute(p['kind']))
        s.text(p['sku']+' '+(p.get('name') or ''))
        s.field('单据',p['ref'])
        s.field('批次',p['batch'])
        s.field('用途',p['reason'])
        s.pair('本次变动',quantity(p['delta_milli'])+(p.get('unit') or ''))
        s.pair('变动后余额',quantity(p['balance_milli']))
        if p['cost'] is not None:
            s.amount('单位成本',p['cost'])
            s.amount('本次货值',self.source['amount'])

    def footer(self):
        s=self.sheet
        s.border()
        s.pair(substitute(self.source['status']),'%06d'%self.source['serial'])

    def rows(self):
        self.header()
        getattr(self,self.source['kind'])()
        self.footer()
        return self.sheet.rows


class FinanceCopy(Impression):
    def header(self):
        super().header()
        if self.source['day']!=self.source['occurred'][:10]:
            self.sheet.field('实际发生',self.source['occurred'][:19].replace('T',' '))
        self.sheet.pair('会计联',self.volume['section'] or '营业处')

    def footer(self):
        self.sheet.text('制单 __________   复阅 __________')
        super().footer()


class CounterCopy(Impression):
    def header(self):
        s=self.sheet
        s.center(self.volume['branch']+' '+self.source['title'])
        s.center(self.source['reference'])
        s.pair(self.source['day'],self.source['operator'] or '')
        s.border()


def render(volume,paper):
    presses={'finance':FinanceCopy,'counter':CounterCopy,'original':Impression}
    try:
        press=presses[volume['purpose']]
    except KeyError:
        raise BusinessError('未登记的留存联格式')
    return press(volume,paper).rows()
