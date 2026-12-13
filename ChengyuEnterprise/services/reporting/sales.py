"""营业日报。收款以支付行为依据，其他经营维度以小票明细为依据。"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass

from foundation import summary
from infrastructure.runtime import BusinessError
from infrastructure.transport import get
from . import dimensions as dims
from . import period


AMOUNT_COLUMNS = (
    'sales','refunds','tax','qty_milli','gross','discount','tickets','cost','refund_count',
    'return_milli','members','paid_lines','returned_lines'
)
MONEY_COLUMNS = ('sales','refunds','cost','tax','gross','discount','net','margin','ex_tax')


@dataclass
class Query:
    where: str
    args: tuple
    source: str
    dimensions: tuple
    refund: bool

    @property
    def alias(self):
        return 'r' if self.refund else 't'

    def keys(self):
        return [dims.descriptor(group).key(self.refund) for group in self.dimensions]

    def selection(self):
        fields = []
        for number, (name, expr) in enumerate(zip(self.dimensions,self.keys())):
            label = dims.descriptor(name).caption
            fields.append(f'cast({expr} as text) AS k{number}')
            if label:
                fields.append(f'max({label}) AS n{number}')
        return ','.join(fields)

    def breakdown(self):
        return ','.join('k'+str(i) for i in range(len(self.dimensions)))

    def transaction_rows(self, ctx):
        if self.refund:
            facts = """
                0 AS sales, SUM(d.amount) AS refunds, -SUM(d.tax) AS tax, 0 AS qty_milli,
                0 AS gross, 0 AS discount, 0 AS tickets, -SUM((d.cost*d.qty_milli+500)/1000) AS cost,
                count(DISTINCT r.id) AS refund_count, SUM(d.qty_milli) AS return_milli,
                0 AS members, 0 AS paid_lines, count(*) AS returned_lines
            """
        else:
            facts = """
                SUM(d.net) AS sales, 0 AS refunds, SUM(d.tax) AS tax, SUM(d.qty_milli) AS qty_milli,
                SUM(d.gross) AS gross, SUM(d.discount) AS discount, count(DISTINCT t.id) AS tickets,
                SUM((d.cost*d.qty_milli+500)/1000) AS cost, 0 AS refund_count,
                0 AS return_milli, count(DISTINCT t.member_id) AS members,
                count(*) AS paid_lines, 0 AS returned_lines
            """
        return ctx.rows(
            f"""SELECT {self.selection()}, {facts}
                FROM {self.source} WHERE {self.where} GROUP BY {self.breakdown()}""", self.args)

    def tender_rows(self, ctx):
        if self.refund:
            allocation = 'p.amount*1.0/r.amount'
            source = 'JOIN refund_channel p ON p.refund_id=r.id'
            facts = f"""
               0 AS sales, round(SUM(b.net*{allocation})) AS refunds,
               -round(SUM(b.tax*{allocation})) AS tax, 0 AS qty_milli, 0 AS gross, 0 AS discount,
               0 AS tickets, -round(SUM(b.cost*{allocation})) AS cost,
               count(DISTINCT r.id) AS refund_count, round(SUM(b.qty*{allocation})) AS return_milli,
               0 AS members, 0 AS paid_lines, count(*) AS returned_lines"""
            value = 'd.amount'
            head = 'refund r JOIN ticket t ON r.order_id=t.id'
        else:
            allocation = "(p.amount-CASE WHEN p.method='cash' THEN t.change ELSE 0 END)*1.0/t.net"
            source = 'JOIN tender p ON p.ticket_id=t.id'
            facts = f"""
               round(SUM(b.net*{allocation})) AS sales, 0 AS refunds,
               round(SUM(b.tax*{allocation})) AS tax, round(SUM(b.qty*{allocation})) AS qty_milli,
               round(SUM(b.gross*{allocation})) AS gross, round(SUM(b.discount*{allocation})) AS discount,
               count(DISTINCT t.id) AS tickets, round(SUM(b.cost*{allocation})) AS cost,
               0 AS refund_count, 0 AS return_milli, count(DISTINCT t.member_id) AS members,
               count(*) AS paid_lines, 0 AS returned_lines"""
            value = 'd.net'
            head = 'ticket t'
        goods = next((n for n in self.dimensions if n in dims.GOODS),None)
        if goods:
            raise BusinessError('请先限定商品范围，再按结算方式和营业日期分组')
        extras = '' if self.refund else ',SUM(d.gross) AS gross,SUM(d.discount) AS discount'
        selecting = self.selection()
        result = ctx.rows(
            f"""WITH b AS (
                SELECT {self.alias}.id AS bill,SUM({value}) AS net,SUM(d.qty_milli) AS qty,
                       SUM(d.tax) AS tax,SUM((d.cost*d.qty_milli+500)/1000) AS cost{extras}
                  FROM {self.source} WHERE {self.where} GROUP BY {self.alias}.id)
                SELECT {selecting},{facts} FROM {head} JOIN b ON b.bill={self.alias}.id
                {source} LEFT JOIN customer c ON c.id=t.member_id GROUP BY {self.breakdown()}""",self.args)
        for row in result:
            for name in AMOUNT_COLUMNS:
                row[name] = int(row[name] or 0)
        return result

    def collect(self, ctx):
        if 'method' in self.dimensions:
            return self.tender_rows(ctx)
        return self.transaction_rows(ctx)

    def counts(self, ctx):
        members = 'count(DISTINCT t.member_id)' if not self.refund else '0'
        return ctx.one(f"""SELECT count(DISTINCT {self.alias}.id) AS quantity,
                        {members} AS members FROM {self.source} WHERE {self.where}""",self.args)


def query(store_id, window, data, groups, refund=False):
    alias = 'r' if refund else 't'
    conditions, values = dims.filters(data,refund)
    args = (store_id,window.start,window.end,*values)
    where = ' AND '.join([f'{alias}.store_id=?',f'{alias}.business_date BETWEEN ? AND ?',*conditions])
    if refund:
        tables = """refund r JOIN refund_detail d ON d.refund_id=r.id JOIN ticket t ON r.order_id=t.id"""
    else:
        tables = """ticket t JOIN receipt_row d ON d.ticket_id=t.id"""
    columns = ' '.join(dims.descriptor(group).key(refund)+' '+(dims.descriptor(group).caption or '')
                       for group in groups)+' '+where
    if refund and 'o.' in columns:
        tables += ' LEFT JOIN receipt_row o ON o.ticket_id=t.id AND o.position=d.original_position'
    if 'i.' in columns:
        tables += ' LEFT JOIN item i ON i.sku=d.sku'
    if 'c.' in columns:
        tables += ' LEFT JOIN customer c ON c.id=t.member_id'
    if 'v.' in columns:
        tables += ' LEFT JOIN vendor v ON v.id=i.supplier'
    return Query(where,args,tables,groups,refund)


def derive(row):
    row['net'] = row['sales']-row['refunds']
    row['ex_tax'] = row['net']-row['tax']
    row['margin'] = row['net']-row['cost']
    row['accounting_margin'] = row['ex_tax']-row['cost']
    row['quantity'] = row['qty_milli']-row['return_milli']
    row['average'] = period.ratio(row['sales'],row['tickets'])
    row['margin_bp'] = period.percentages(row['margin'],row['net'])
    row['return_bp'] = period.percentages(row['refunds'],row['sales'])
    row['discount_bp'] = period.percentages(row['discount'],row['gross'])
    row['items_milli'] = period.ratio(row['qty_milli'],row['tickets'])
    return row


def totals(rows):
    counts = {name:sum(row.get(name,0) for row in rows) for name in AMOUNT_COLUMNS}
    return derive(counts)


def collect(ctx, store_id, window, data, *groups):
    billed = query(store_id,window,data,groups)
    credits = query(store_id,window,data,groups,refund=True)
    sources = billed.collect(ctx) + credits.collect(ctx)
    cells = {}
    stamps = {}
    stream = []
    for item in sources:
        coords = tuple(item['k'+str(i)] or '-' for i in range(len(groups)))
        n = stamps.setdefault(coords,str(len(stamps)))
        if coords not in cells:
            labels = []
            for i, (field, key) in enumerate(zip(groups, coords)):
                name = dims.caption(ctx,field,key,item.get('n'+str(i)))
                labels.append({'code':key,'name':name})
            cells[coords] = {**labels[0], 'axes':labels, **dict.fromkeys(AMOUNT_COLUMNS,0)}
        cell = cells[coords]
        for metric in AMOUNT_COLUMNS:
            cell[metric] += item[metric] or 0
        stream.append({
            'code':n,'sales':item['sales'],'refunds':item['refunds'],'tickets':item['tickets'],
            'cost':item['cost'],'quantity':item['qty_milli']-item['return_milli']
        })
    if stream:
        aggregated = {row['code']:row for row in summary.rollup(stream)}
        for key, record in cells.items():
            data_row = aggregated[stamps[key]]
            for field in ('cost','sales','refunds','tickets'):
                record[field] = data_row[field]
    entries = [derive(row) for row in cells.values()]
    amounts = totals(entries)
    if entries and any(group in dims.GOODS or group=='method' for group in groups):
        sales_count = billed.counts(ctx)
        refund_count = credits.counts(ctx)
        amounts.update(tickets=sales_count['quantity'],members=sales_count['members'],
                       refund_count=refund_count['quantity'])
        derive(amounts)
    return entries,amounts

def ordered(rows, name, data):
    key = data.get('sort') or ('code' if dims.descriptor(name).ordered else 'net')
    descending = data.get('order','asc' if key in ('code','name') else 'desc')=='desc'
    if key not in (*MONEY_COLUMNS,*AMOUNT_COLUMNS,'code','name','quantity','average','margin_bp','return_bp'):
        raise BusinessError('请选择表中可排序的字段')
    rows.sort(key=lambda r:r['code'])
    rows.sort(key=lambda r:r[key] if r[key] is not None else 0,reverse=descending)
    if data.get('top'):
        return rows[:int(data['top'])]
    return rows


def report(ctx, branch, window, data):
    group = data.get('group','day')
    descriptor = dims.descriptor(group)
    rows, amounts = collect(ctx,branch,window,data,group)
    for row in rows:
        row['share_bp'] = period.percentages(row['net'],amounts['net'])
        del row['axes']
    return {
        'store_id':branch,'currency':ctx.site.stores[branch]['currency'],
        **window.fields,'group':group,'title':descriptor.label,'size':len(rows),
        'rows':ordered(rows,group,data),'totals':amounts
    }


@get('/reports/sales')
def sales(ctx):
    return report(ctx,ctx.store_id,period.selection(ctx),ctx.data)


@get('/reports/dimensions')
def dimensions(ctx):
    return {
        'dimensions':[{'id':key,'name':value.label,'chronological':value.ordered,
                       'goods':key in dims.GOODS} for key,value in dims.DIMENSIONS.items()],
        'methods':dims.PAYMENTS,'sources':dims.SOURCES,'amounts':MONEY_COLUMNS,
        'departments':ctx.rows('SELECT name,code,buyer FROM department ORDER BY sequence')
    }


@get('/reports/sales/ranking')
def ranking(ctx):
    key = ctx.data.get('group','sku')
    metric = ctx.data.get('metric','net')
    window = period.selection(ctx)
    if metric not in ('sales','refunds','quantity','tickets','cost','net','margin','average','margin_bp'):
        raise BusinessError('未登记此排序指标')
    records, total = collect(ctx,ctx.store_id,window,ctx.data,key)
    by_id = {r['code']:r for r in records}
    top = int(ctx.data.get('top') or 0)
    result = summary.ranking(
        records,metric,ascending=ctx.data.get('order')=='asc',
        upper_bp=int(ctx.data.get('a_bp',7000)),middle_bp=int(ctx.data.get('b_bp',9000)),top=top
    ) if records else []
    tiers = defaultdict(list)
    for line in result:
        fields = by_id[line['code']]
        line['name'] = fields['name']
        line['tax'] = fields['tax']
        line['gross'] = fields['gross']
        line['discount'] = fields['discount']
        line['average'] = fields['average']
        line['margin_bp'] = fields['margin_bp']
        tiers[line['class']].append(line)
    levels = [{'name':key,'size':len(rows),'net':sum(row['net'] for row in rows),
               'amount':sum(row['value'] for row in rows)} for key,rows in sorted(tiers.items())]
    return {
        **window.fields,'metric':metric,'group':key,'rows':result,'levels':levels,
        'currency':ctx.store['currency'],'store_id':ctx.store_id,'total':len(records),'totals':total
    }


def aligned(current, previous, field, left, right):
    if field=='day':
        return str((period.date_of(current)-left.first).days)
    if field=='month':
        y,m = map(int,current.split('-'))
        return str(12*(y-left.first.year)+m-left.first.month)
    return current


def indexed(ctx, selected, against, group):
    entries, amounts = collect(ctx,ctx.store_id,selected,ctx.data,group)
    return {
        aligned(row['code'],None,group,selected,against):row
        for row in entries
    }, amounts


def comparison(current, previous):
    empty = totals([])
    left = current or empty
    right = previous or empty
    result = {}
    for key in ('net','sales','refunds','tax','margin','tickets','quantity','cost','discount','average'):
        pair = summary.compare(left[key] or 0,right[key] or 0)
        result[key] = {k:pair[k] for k in ('current','previous','variance','growth_bp')}
    return result


@get('/reports/sales/comparison')
def compare(ctx):
    current = period.selection(ctx)
    previous = period.reference(ctx,current)
    key = ctx.data.get('group','category')
    left, today = indexed(ctx,current,previous,key)
    right, prior = indexed(ctx,previous,current,key)
    results = []
    for code,row in left.items():
        matched = right.get(code)
        results.append({
            'code':row['code'],'name':row['name'],'previous_code':matched and matched['code'],
            'measures':comparison(row,matched)
        })
    return {
        'current':current.fields,'previous':previous.fields,'group':key,
        'currency':ctx.store['currency'],'rows':results,'totals':comparison(today,prior)
    }


@get('/reports/sales/matrix')
def matrix(ctx):
    horizontal = ctx.data.get('columns','source')
    vertical = ctx.data.get('rows','category')
    measure = ctx.data.get('measure','net')
    if measure not in (*MONEY_COLUMNS,*AMOUNT_COLUMNS,'quantity','average','margin_bp'):
        raise BusinessError('请指定交叉表中的汇总项目')
    window = period.selection(ctx)
    records, overall = collect(ctx,ctx.store_id,window,ctx.data,vertical,horizontal)
    columns = {}
    indices = {}
    row_totals = defaultdict(list)
    col_totals = defaultdict(list)
    values = {}
    for record in records:
        row,col = record['axes']
        y,x = row['code'],col['code']
        columns[x] = col
        indices[y] = row
        row_totals[y].append(record)
        col_totals[x].append(record)
        values[y,x] = record[measure]
    order = sorted(columns)
    header = [dict(columns[x],total=totals(col_totals[x])[measure]) for x in order]
    rows = []
    for y, item in indices.items():
        rows.append({
            **item,'values':[values.get((y,x),0) for x in order],'total':totals(row_totals[y])[measure]
        })
    return {
        **window.fields,'currency':ctx.store['currency'],'store_id':ctx.store_id,
        'horizontal':horizontal,'vertical':vertical,'measure':measure,
        'rows':rows,'columns':header,'total':overall[measure]
    }


@get('/reports/sales/detail')
def drill_down(ctx):
    field = ctx.data.get('group','day')
    key, = ctx.fields('code')
    span = period.selection(ctx)
    is_credit = ctx.data.get('kind')=='refund'
    q = query(ctx.store_id,span,ctx.data,(field,),is_credit)
    alias = q.alias
    extra = ''
    if field=='method':
        extra = (' JOIN refund_channel p ON p.refund_id=r.id' if is_credit
                 else ' JOIN tender p ON p.ticket_id=t.id')
    amount = 'd.amount' if is_credit else 'd.net'
    return ctx.page(
        f"""SELECT {alias}.id,{alias}.business_date,{alias}.created_at,
                   {alias}.operator,t.source,t.member_id,t.id AS sale_id,
                   d.position,d.sku,d.name,d.qty_milli,d.cost,{amount} AS amount,d.tax
             FROM {q.source}{extra}
             WHERE {q.where} AND CAST({q.keys()[0]} AS TEXT)=?""",
        (*q.args,key),order=f'{alias}.created_at DESC,{alias}.id,d.position')
