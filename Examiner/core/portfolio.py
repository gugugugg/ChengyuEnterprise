"""私有全量账套验收。按实际营业簿、总部收银簿和区域交接册核对。"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
import json
import logging
import sys
import time

from replay import Visit, BASE, REPORTS


def first(db, query, args=()):
    return dict(db.execute(query,args).fetchone())


def elapsed(start):
    return round(time.perf_counter()-start,3)


def scan(db):
    names = ('item','customer','vendor','campaign','benefit','ticket','receipt_row','tender','refund',
             'purchase','goods_note','voucher','journal','wh.lot','wh.movement','wh.balance',
             'hub.tx_summary','hub.tx_refund','intake_book','intake_day','footfall','roster','attendance')
    return {key:db.execute('SELECT COUNT(*) FROM '+key).fetchone()[0] for key in names}


def books(v, data):
    row = v.get('/archives')
    data['archive'] = row
    server = v.get('/archives/center')
    data['server'] = server
    proof = v.get('/archives/center/reconcile')
    data['center_books'] = {k:proof[k] for k in ('books','central','matched','exceptions','missing')}
    end = date.fromisoformat(row['finish_date'])
    return row['start_date'],row['finish_date'],end.replace(day=1).isoformat()


def breakdown(db, start, end):
    sales = db.execute(
        """SELECT store_id,substr(business_date,1,7) AS period,COUNT(*) AS tickets,SUM(net) AS sales,
           SUM(tax) AS sale_tax,SUM(gross-discount-net) AS net_difference
           FROM ticket WHERE business_date BETWEEN ? AND ? GROUP BY store_id,period""",(start,end))
    returns = db.execute(
        """SELECT store_id,substr(business_date,1,7) AS period,COUNT(*) AS refund_count,
             SUM(amount) AS refunds,SUM(tax) AS refund_tax
           FROM refund WHERE business_date BETWEEN ? AND ? GROUP BY store_id,period""",(start,end))
    out = defaultdict(Counter)
    for query in (sales,returns):
        for row in query:
            entry = dict(row)
            key = entry.pop('store_id'),entry.pop('period')
            out[key].update(entry)
    return out


def reconcile(v, s, start, end):
    with s.connect('CN01') as db:
        local = breakdown(db,start,end)
    comparisons = []
    discrepancies = []
    for key in s.stores:
        records = v.get('/archives/center/periods',store_id=key)
        for line in records:
            matching = local[key,line['period']]
            diff = {
                'tickets':matching['tickets']-line['tickets'],
                'sales':matching['sales']-line['sales'],
                'refunds':matching['refunds']-line['refunds'],
                'returns':matching['refund_count']-line['return_count'],
                'tax':matching['sale_tax']-matching['refund_tax']-line['sales_tax'],
                'checks':matching['net_difference']
            }
            entry = {'store_id':key,'period':line['period'],'difference':diff}
            if any(diff.values()):
                discrepancies.append(entry)
            comparisons.append(entry)
    return {'periods':len(local),'matched':len(comparisons)-len(discrepancies),'differences':discrepancies}


def accounting(db, start, end):
    rows = db.execute(
        """SELECT v.store_id,v.currency,SUM(j.debit) AS dr,SUM(j.credit) AS cr,
             SUM(CASE WHEN j.account='6401' THEN j.debit-j.credit ELSE 0 END) AS cost,
             SUM(CASE WHEN j.account IN ('6001','2221') THEN j.credit-j.debit ELSE 0 END) AS net
           FROM voucher v JOIN journal j ON j.voucher_id=v.id
           WHERE v.business_date BETWEEN ? AND ? AND v.kind IN ('sale','refund')
           GROUP BY v.store_id,v.currency""",(start,end))
    conclusions = {}
    for row in rows:
        daily = first(db,'SELECT sum(sales-refunds) AS net,sum(cost) AS cost FROM intake_day WHERE store_id=?',
                      (row['store_id'],))
        conclusions[row['store_id']] = {
            'currency':row['currency'],'net':row['net'],'cost':row['cost'],
            'debit_credit':row['dr']-row['cr'],'net_difference':row['net']-daily['net'],
            'cost_difference':row['cost']-daily['cost']
        }
    return conclusions


def tracing(v, shop, end):
    v.store = shop
    ticket = v.get('/orders',date=end,limit=1)['items'][0]
    key = ticket['id']
    invoice = v.get('/orders/'+key)
    links = v.get('/orders/'+key+'/links')
    shift = v.get('/shifts/'+invoice['shift_id']+'/summary')
    registered = v.get('/office/register',ref=key)['items'][0]
    return {
        'store':shop,'day':end,'id':key,'currency':invoice['currency'],'net':invoice['net'],
        'goods':sum(l['net'] for l in invoice['lines']),
        'paid':sum(t['amount'] for t in invoice['payments'])-invoice['change'],
        'central':registered['payload']['net'],'positions':len(invoice['lines']),
        'sold':[r['id'] for r in links['stock'] if r['kind']=='sale'],
        'vouchers':[r['id'] for r in links['vouchers']],'shift':shift['id'],'cash_gap':shift['difference']
    }


def reports(v, start, end):
    windows = {}
    for label,path,query in [
        ('营业台','/dashboard',{'date':end}),
        ('月度汇总','/reports/network',{'from':start,'to':end}),
        ('仓库在手','/reports/inventory',{'warehouse_id':'WH01'}),
        ('库存周转','/reports/inventory/expiry',{'due':30}),
        ('年度货号','/reports/sales',{'group':'sku','to':end,'days':365}),
        ('季度营业额','/reports/sales',{'group':'day','to':end,'days':90}),
        ('价格带','/reports/sales',{'group':'price','from':start,'to':end}),
        ('预订建议','/stock/replenish',{'sku':'P000001'})
    ]:
        at = time.perf_counter()
        result = v.get(path,store_id='CN01',**query)
        items = result.get('rows',result.get('groups',[])) if isinstance(result,dict) else result
        windows[label] = dict(seconds=elapsed(at),count=len(items))
    return windows


def club(db):
    numbers = first(db,"""SELECT count(*) AS receipts,
                           count(DISTINCT t.member_id) AS customers,
                           sum(t.store_id!=c.store_id) AS trips,
                           sum(t.currency!=c.currency) AS outside_region,
                           sum(substr(c.joined_at,1,10)>t.business_date) AS before_joining
                           FROM ticket t JOIN customer c ON c.id=t.member_id""")
    numbers['channels'] = dict(db.execute("SELECT source,count(*) FROM ticket GROUP BY source"))
    numbers['annual_enrollment'] = dict(db.execute(
        "SELECT substr(joined_at,1,4),count(*) FROM customer GROUP BY 1 ORDER BY 1"))
    numbers['profiles'] = first(db,"""SELECT count(*) AS transacting,
        sum(c.lifetime_visits!=q.visits) AS visits_difference,
        sum(c.lifetime_spend!=q.net) AS spend_difference,
        sum(c.last_sale!=q.latest) AS latest_difference FROM customer c JOIN
        (SELECT member_id, count(*) AS visits, sum(net-refunded) AS net, max(created_at) AS latest
           FROM ticket WHERE member_id IS NOT NULL GROUP BY member_id) q ON c.id=q.member_id""")
    return numbers


def evaluate(s):
    data = {}
    v = Visit(s)
    start, end, recent = books(v,data)
    data['periods'] = reconcile(v,s,start,end)
    with s.connect('CN01') as db:
        data['objects'] = scan(db)
        data['members'] = club(db)
        print('会员往来',data['members'])
        data['ledger'] = accounting(db,start,end)
    data['tickets'] = [tracing(v,key,end) for key in s.stores]
    data['reports'] = reports(v,recent,end)
    by_scope = data['center_books']
    print('片区月册',by_scope['matched'],'/',by_scope['books'])
    print('门店月报',data['periods']['matched'],'/',data['periods']['periods'])
    print('实物与收付抽查')
    for row in data['tickets']:
        print(row['store'],row['id'],row['currency'],row['net'],row['goods'],row['paid'],row['central'])
    print('会计金额、成本及借贷差额')
    for key,entry in data['ledger'].items():
        print(key,entry['net_difference'],entry['cost_difference'],entry['debit_credit'])
    print('业务数据量',data['objects'])
    return data


def run(args):
    sys.path.insert(0,str(args.project.resolve()))
    from infrastructure.runtime import Site, Clock
    from infrastructure.transport import load_services
    load_services()
    logging.basicConfig(level=logging.INFO,format='%(asctime)s %(message)s')
    first = time.perf_counter()
    station = Site(args.data_dir,'full',Clock(args.clock))
    station.configure_process()
    try:
        station.initialize()
        local = elapsed(first)
        station.open_office()
        total = elapsed(first)
        records = evaluate(station)
        records['timings'] = {'local':local,'boot':total,'review':round(elapsed(first)-total,3)}
    finally:
        station.close()
    records['bytes'] = sum(p.stat().st_size for p in station.directory.rglob('*') if p.is_file())
    args.output.parent.mkdir(exist_ok=True,parents=True)
    args.output.write_text(json.dumps(records,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(args.output,records['timings'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='各期营业存根与总部交接账复核')
    parser.add_argument('--data-dir',type=Path,default=REPORTS/'full')
    parser.add_argument('--project',type=Path,default=BASE/'ChengyuEnterprise')
    parser.add_argument('--clock',default='2026-12-12T10:00:00+08:00')
    parser.add_argument('--output',type=Path,default=REPORTS/'full-acceptance.json')
    run(parser.parse_args())
