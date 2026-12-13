"""营业核算科目表。科目采用集团编码，门店凭证与合并账共用编码。"""

import contextlib
from infrastructure.runtime import install, open_database, BusinessError
from infrastructure.transport import get, post

CHART = {
    '流动资产': ('debit', [
        ('1001', '库存现金'), ('1002', '银行存款'), ('1003', '外币现钞'), ('1004', '外币缴存'), ('1011', '现金在途'),
        ('1121', '银行卡待清算'), ('1122', '移动收单在途'), ('1123', '应收客户款'),
        ('1124', '平台待结算'), ('1125', '外部礼券应收'), ('1131', '应收商户赔付'),
        ('1132', '供应商返利应收'), ('1151', '门店往来借方'), ('1152', '结算中心往来'),
        ('1221', '员工借支'), ('1222', '其他应收款'), ('1401', '在途物资'),
        ('1402', '采购暂估'), ('1405', '库存商品'), ('1406', '调拨在途'),
        ('1407', '在检退货'), ('1471', '存货跌价'), ('1481', '周转包装物')
    ]),
    '负债': ('credit', [
        ('2201', '应付采购款'), ('2202', '应付物流费'), ('2203', '应付经销商'),
        ('2204', '员工报销待付'), ('2205', '未到票应付'), ('2206', '质量扣款'),
        ('2211', '顾客预付款'), ('2212', '购物卡余额'), ('2213', '会员储值'),
        ('2214', '积分递延'), ('2215', '优惠券待核销'), ('2216', '门店往来贷方'),
        ('2217', '待退客户款'), ('2221', '销售税额'), ('2222', '采购进项税'),
        ('2241', '暂收押金'), ('2242', '其他应付')
    ]),
    '权益': ('credit', [('4001', '开账资金'), ('4103', '本期损益'), ('4104', '累计结余')]),
    '收入': ('credit', [
        ('6001', '商品销售收入'), ('6002', '配送收入'), ('6003', '服务收入'),
        ('6051', '其他营业收入'), ('6101', '汇兑差额'), ('6111', '供应商支持收入'),
        ('6301', '营业外收入'), ('6302', '现金盘盈')
    ]),
    '费用': ('debit', [
        ('6401', '商品销售成本'), ('6402', '配送成本'), ('6403', '盘点差异'),
        ('6404', '报损及过期'), ('6405', '温层损失'), ('6601', '门店运营费'),
        ('6602', '市场推广费'), ('6603', '收单手续费'), ('6604', '行政管理费'),
        ('6605', '办公用品费'), ('6606', '仓储费'), ('6607', '差旅交通费'),
        ('6608', '修理费'), ('6609', '水电费'), ('6711', '现金盘亏'), ('6901', '待处理损益')
    ]),
}

TENDER_ACCOUNTS = {
    'cash': '1001', 'card': '1121', 'wallet': '1122', 'gift': '2212',
    'balance': '2213', 'account': '1123', 'platform': '1124', 'voucher': '1125'
}


def create(site):
    with contextlib.closing(open_database(site.master)) as db:
        install(db, 'after_sales.sql')
        install(db, 'finance.sql')
        with db:
            db.execute('BEGIN')
            for name, (side, accounts) in CHART.items():
                db.executemany(
                    'INSERT OR IGNORE INTO account(code,title,group_name,normal) VALUES(?,?,?,?)',
                    ((code, label, name, side) for code, label in accounts)
                )


@get('/finance/accounts')
def chart(ctx):
    query = 'SELECT * FROM account'
    groups = []
    args = []
    if ctx.data.get('group'):
        groups.append('group_name=?')
        args.append(ctx.data['group'])
    if ctx.data.get('active') == '1':
        groups.append('enabled=1')
    if ctx.data.get('q'):
        groups.append('(code LIKE ? OR title LIKE ?)')
        args.extend(['%' + ctx.data['q'] + '%'] * 2)
    if groups:
        query += ' WHERE ' + ' AND '.join(groups)
    return ctx.rows(query + ' ORDER BY code', args)


@post('/finance/accounts')
def subdivision(ctx):
    parent, code, title = ctx.fields('parent', 'code', 'title')
    category = ctx.one('SELECT * FROM account WHERE code=?', (parent,), missing='上级科目不存在')
    if not code.startswith(parent) or not code.isdigit() or len(code) <= len(parent):
        raise BusinessError('子目编码由上级编码和顺序数字组成')
    ctx.db.execute(
        '''INSERT INTO account(code,title,group_name,normal,parent)
           VALUES(?,?,?,?,?)''',
        (code, title, category['group_name'], category['normal'], parent)
    )
    return ctx.one('SELECT * FROM account WHERE code=?', (code,))


@post('/finance/accounts/<code>/status')
def change_status(ctx, code):
    state, = ctx.fields('enabled')
    rec = ctx.one('SELECT * FROM account WHERE code=?', (code,), missing='科目不存在')
    if not rec['parent']:
        raise BusinessError('基础核算科目由集团统一管理')
    ctx.db.execute('UPDATE account SET enabled=? WHERE code=?', (int(state), code))
    return ctx.one('SELECT * FROM account WHERE code=?', (code,))
