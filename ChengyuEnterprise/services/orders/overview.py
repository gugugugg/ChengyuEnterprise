"""集团经营日报。"""

import datetime as dt
from infrastructure.transport import get
from services.finance import closing


@get('/dashboard')
def dashboard(ctx):
    end = ctx.data.get('date', ctx.today)
    days = [(dt.date.fromisoformat(end) - dt.timedelta(days=n)).isoformat() for n in range(6, -1, -1)]
    stores = []
    for store in ctx.site.stores.values():
        row = closing.turnover(ctx, store['id'], end, end)
        stores.append({**row, 'id':store['id'], 'name':store['name'], 'currency':store['currency']})
    key = ctx.store_id
    stats = closing.turnover(ctx, key, end, end)
    top = ctx.rows(
        '''SELECT l.sku,l.name,sum(l.qty_milli) AS qty_milli,sum(l.net) AS sales
           FROM ticket t JOIN receipt_row l ON t.id=l.ticket_id
           WHERE store_id=? AND business_date BETWEEN ? AND ?
           GROUP BY l.sku ORDER BY sales DESC,l.sku LIMIT 12''',
        (key, days[0], end)
    )
    trend = []
    for day in days:
        figures = closing.turnover(ctx, key, day, day)
        trend.append({'date': day, **figures})
    customers = ctx.value(
        '''SELECT COUNT(DISTINCT member_id) + COALESCE(SUM(member_id IS NULL),0)
           FROM ticket WHERE store_id=? AND business_date=?''', (key, end), 0)
    depot = ctx.store['warehouse_id']
    alerts = ctx.value(
        '''SELECT count(*) FROM wh.balance WHERE warehouse_id=?
           AND on_hand_milli-reserved_milli-blocked_milli<=reorder_milli''', (depot,))
    open_cases = ctx.value(
        "SELECT count(*) FROM service_case WHERE store_id=? AND status!='closed'", (key,))
    jobs = ctx.value(
        "SELECT count(*) FROM purchase WHERE warehouse_id=? AND status IN ('ordered','partial')",
        (depot,))
    return {
        **stats, 'date': end, 'store_id': key, 'currency': ctx.store['currency'],
        'customers': customers, 'stores': stores, 'stock_alerts': alerts,
        'open_tasks': open_cases + jobs, 'trend': trend, 'top': top,
        'payments': closing.control_totals(ctx, key, end, end),
    }
