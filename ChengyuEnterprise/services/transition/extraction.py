"""依照门店商品资料卡、会员卡底和联系簿抽取交接行。"""

from collections import defaultdict
from dataclasses import dataclass
import json

from infrastructure.runtime import BusinessError
from resources.exchange import band, catalogue_value
from services.marketing.campaigns import decode
from services.retail.catalog import branch_status


@dataclass(frozen=True)
class Section:
    title: str
    relation: str
    number: str
    filters: tuple[str,...]


SECTIONS = {
    'item': Section('商品','item','sku',('category','supplier','brand','active','weighted')),
    'member': Section('会籍','customer','id',('tier','region','status','source','favorite_store')),
    'vendor': Section('供应商','vendor','id',('grade','region','status','currency')),
    'campaign': Section('活动','campaign','id',('kind','tier','category','sku')),
}


def section(family):
    if family not in SECTIONS:
        raise BusinessError('请选择商品、会籍、供应商或活动')
    return SECTIONS[family]


class Listing:
    def __init__(self,ctx,family,criteria,day):
        self.ctx = ctx
        self.family = family
        self.section = section(family)
        self.filters = criteria
        self.day = day
        self.currency = ctx.store['currency']
        self.tests = []
        self.args = []

    def limit(self,expr,*values):
        self.tests.append('('+expr+')')
        self.args.extend(values)

    def conditions(self):
        code = self.section.number
        criteria = self.filters
        for field in self.section.filters:
            if criteria.get(field) not in (None,''):
                self.limit(field+'=?',criteria[field])
        if criteria.get('first'):
            self.limit(code+'>=?',criteria['first'])
        if criteria.get('last'):
            self.limit(code+'<=?',criteria['last'])
        if criteria.get('q'):
            term='%'+criteria['q'].strip()+'%'
            self.limit('name LIKE ? OR '+code+' LIKE ?',term,term)
        numbers=criteria.get('numbers')
        if numbers:
            self.limit(code+' IN (SELECT value FROM json_each(?))',json.dumps(numbers))
        if self.family=='member':
            if criteria.get('area')=='region':
                self.limit('region=?',self.ctx.store['region'])
            elif criteria.get('area')!='network':
                self.limit('store_id=?',self.ctx.store_id)
        if self.family=='campaign':
            self.limit('''store_id IS NULL OR store_id=? OR id IN
                          (SELECT campaign_id FROM campaign_store WHERE store_id=?)''',
                       self.ctx.store_id,self.ctx.store_id)
            if not criteria.get('past'):
                self.limit('ends>=?',self.day)
        if self.family=='item' and criteria.get('assortment'):
            self.limit('sku IN (SELECT sku FROM assortment WHERE store_id=? AND group_name=?)',
                       self.ctx.store_id,criteria['assortment'])
        if self.family=='vendor' and criteria.get('listed'):
            self.limit('id IN (SELECT DISTINCT supplier FROM item WHERE active=1)')

    def base(self):
        self.conditions()
        sql='SELECT * FROM '+self.section.relation
        if self.tests:
            sql+=' WHERE '+' AND '.join(self.tests)
        sql+=' ORDER BY '+self.section.number
        return self.ctx.db.execute(sql,self.args)

    def generate(self):
        source=self.base()
        expansion=EXPANSION[self.family](self)
        for raw in source:
            yield expansion(dict(raw))


def groups(rows,field):
    result=defaultdict(list)
    for row in rows:
        result[row.pop(field)].append(row)
    return result


def items(report):
    ctx=report.ctx
    on=branch_status(ctx,report.day)
    codes=groups(ctx.rows('SELECT sku,code,ratio,words FROM item_code ORDER BY sku,code'),'sku')
    prices=ctx.rows(
        """SELECT sku,price FROM rate_change WHERE store_id=? AND state='valid'
           AND effective<=? ORDER BY effective,created_at,id""",(ctx.store_id,report.day))
    rates={r['sku']:r['price'] for r in prices}
    scheduled=groups(ctx.rows(
        """SELECT sku,price,effective,id FROM rate_change WHERE store_id=? AND state='valid'
           AND effective>? ORDER BY effective,id""",(ctx.store_id,report.day)),'sku')

    def expand(row):
        sku=row['sku']
        row.pop('stock_milli')
        row.pop('modified_on')
        row.update(
            currency=report.currency,
            active=bool(row['active'] and on.get(sku,True)),
            weighted=bool(row['weighted']),
            codes=codes.get(sku,[]),
            scheduled=scheduled.get(sku,[]),
        )
        row['list_price']=catalogue_value(row['price'],report.currency)
        row['price']=rates.get(sku,row['list_price'])
        row['cost']=catalogue_value(row['cost'],report.currency)
        row['tax_bp']=band(ctx.store['region'],row['category'],row['tax_bp'])
        return row
    return expand


def customers(report):
    cards=groups(report.ctx.rows(
        '''SELECT member_id,number,kind,opened,status,closed,successor FROM identity_card
           ORDER BY member_id,opened,number'''),'member_id')
    families=groups(report.ctx.rows(
        '''SELECT l.member_id,l.group_id,g.title,g.owner_id,l.relation,l.allowance,g.shared
           FROM club_link l JOIN club_group g ON l.group_id=g.id
           WHERE l.closed IS NULL ORDER BY l.group_id'''),'member_id')

    def expand(row):
        row.pop('updated_at')
        row['cards']=cards.get(row['id'],[])
        row['groups']=families.get(row['id'],[])
        row['opt_in']=bool(row['opt_in'])
        return row
    return expand


def vendors(report):
    # 采购通讯录按纸本有效期导出。撤件已经由收发室抽走，册内不留存根。
    terms=groups(report.ctx.rows(
        """SELECT supplier_id,sku,start,end,price,min_milli,pack,delivery_days,priority
           FROM supply_term WHERE start<=? AND end>=? ORDER BY sku,priority,id""",
        (report.day,report.day)),'supplier_id')
    counts={r['supplier']:r['n'] for r in report.ctx.rows(
        'SELECT supplier,count(*) AS n FROM item WHERE active=1 GROUP BY supplier')}

    def expand(row):
        row.pop('updated_at')
        row['items']=counts.get(row['id'],0)
        row['agreements']=terms.get(row['id'],[])
        return row
    return expand


def campaigns(report):
    goods=groups(report.ctx.rows(
        'SELECT campaign_id,sku,relation,qty_milli FROM campaign_sku ORDER BY sku,relation'),'campaign_id')
    shops=groups(report.ctx.rows(
        'SELECT campaign_id,store_id FROM campaign_store ORDER BY store_id'),'campaign_id')

    def expand(row):
        row=decode(row,report.day)
        row['shops']=[r['store_id'] for r in shops.get(row['id'],[])]
        row['goods']=goods.get(row['id'],[])
        row['currency']=report.currency
        return row
    return expand


EXPANSION={'item':items,'member':customers,'vendor':vendors,'campaign':campaigns}
