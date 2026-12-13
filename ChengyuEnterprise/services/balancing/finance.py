"""会计存根、科目余额、门店与地区的交叉勾稽。"""

from .working import Table,key,source,amount,text,number


def slips(scope):
    left=scope.local(
        '''SELECT id,kind,ref,business_date,status,total,origin,currency,reversed_by,created_at
           FROM voucher WHERE store_id=? AND business_date BETWEEN ? AND ? ORDER BY business_date,id''')
    return Table(
        '按原凭证号核对状态和金额',[key('voucher','原凭证',branch='id')],[
            text('kind','业务'),text('currency','币别'),text('reference','原单号',branch='ref'),
            text('day','业务日期',branch='business_date',region='business_day'),
            text('source','来源',branch='origin'),text('state','记账状态',branch='status'),
            text('reversed_by','红字凭证'),amount('debit','借方合计',branch='total'),
            amount('credit','贷方合计',branch='total')
        ],source('门店凭证',left,stamp='created_at'),
        source('地区凭证簿',scope.pages('vouchers'),'voucher','recorded_at'))


def journal(scope):
    left=scope.local(
        """SELECT j.id,j.voucher_id,j.position,j.account,j.debit,j.credit,j.dimension,j.counterpart,j.memo
           FROM journal j JOIN voucher v ON v.id=j.voucher_id
           WHERE v.store_id=? AND v.business_date BETWEEN ? AND ? AND v.status<>'draft'""")
    return Table(
        '按凭证和分录序号逐项勾稽',[
            key('voucher','凭证',branch='voucher_id'),key('line','序号','number',branch='position',region='position_no')
        ],[text('account','会计科目'),amount('debit','借方发生'),amount('credit','贷方发生'),
           text('dimension','辅助核算',region='dimension_name'),text('counterpart','往来户'),
           text('memo','分录摘要')],
        source('总账分录',left),source('地区会计分录',scope.pages('journal'),'voucher'))


def trial(scope):
    period=scope.span
    rows=scope.local(
        """SELECT j.id,j.account,
              CASE WHEN v.business_date<? THEN j.debit-j.credit ELSE 0 END AS opening,
              CASE WHEN v.business_date>=? THEN j.debit ELSE 0 END AS debit,
              CASE WHEN v.business_date>=? THEN j.credit ELSE 0 END AS credit,
              j.debit-j.credit AS closing
           FROM journal j JOIN voucher v ON v.id=j.voucher_id
           WHERE v.store_id=? AND v.business_date BETWEEN ? AND ? AND v.status<>'draft'""",
        (period.start,period.start,period.start,scope.store,scope.run['first_day'],period.end))
    return Table(
        '交接首日起滚算至选定期间',[key('account','科目',region='code')],[
            amount('opening','期初'),amount('debit','借方'),amount('credit','贷方'),amount('closing','期末')
        ],source('门店总账发生',rows),source('中心试算',scope.ask('trial')['items'],'code'),'sum')


def sales(scope):
    left=[]
    for record in scope.pages('sales'):
        left.append(dict(ref=record['ticket'],day=record['business_day'],amount=record['net']))
    for record in scope.pages('returns'):
        left.append(dict(ref=record['refund_no'],day=record['business_day'],amount=-record['amount']))
    right=[]
    for row in scope.pages('journal'):
        if row['account'] not in ('6001','2221') or row['kind'] not in ('sale','refund'):
            continue
        right.append(dict(ref=row['reference'],voucher=row['voucher'],day=row['business_day'],
                          amount=row['credit']-row['debit']))
    return Table(
        '地区销售和退货逐票核销收入及税额',[
            key('ref','原单'),key('day','营业日','business')
        ],[amount('amount','含税收入')],source('地区交易册',left,'ref'),source('地区总账',right,'voucher'),'sum')


def balances(scope):
    rows=scope.local(
        """SELECT v.id,v.business_date AS day,v.total AS debit,v.total AS credit,1 AS vouchers
           FROM voucher v WHERE v.store_id=? AND v.business_date BETWEEN ? AND ? AND v.status<>'draft'""")
    return Table(
        '已过账凭证按日核对借贷',[key('day','营业日','business',region='business_day')],[
            number('vouchers','张数'),amount('debit','借方'),amount('credit','贷方')
        ],source('门店总账',rows),source('地区日结',scope.ask('statements')['items'],'business_day'),'sum')
