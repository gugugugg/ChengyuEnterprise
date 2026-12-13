"""地区会计处的会核目录。"""

from dataclasses import dataclass
from infrastructure.runtime import BusinessError
from infrastructure.transport import get
from . import till,finance,balances


@dataclass(frozen=True)
class Proof:
    title:str
    area:str
    build:object
    audit:tuple
    original:str=''
    extra:tuple=()


PROOFS={
    'tickets':Proof('小票存根','sales',till.tickets,('ticket',),'sale'),
    'returns':Proof('退款记录','sales',till.returns,('refund_no',),'refund'),
    'day':Proof('营业净额','sales',till.revenue,('day',)),
    'sku':Proof('商品售退','sales',till.goods,('sku',)),
    'tenders':Proof('收款方式','sales',till.channels,('day','method')),
    'channels':Proof('原路收退','sales',till.references,('document','position_no')),
    'settled':Proof('收款销账','sales',till.paid,('day',)),
    'contribution':Proof('会员贡献','sales',till.visit,('member',)),
    'vouchers':Proof('会计凭证','ledger',finance.slips,('voucher',),'voucher'),
    'journal':Proof('分录明细','ledger',finance.journal,('voucher','line'),'voucher'),
    'trial':Proof('科目余额','ledger',finance.trial,('account',)),
    'revenue':Proof('收入税金','ledger',finance.sales,('ref','day'),extra=('sales',)),
    'balance':Proof('逐日借贷','ledger',finance.balances,('day',)),
    'accounts':Proof('会员卡底','club',balances.customers,('member_id',),'client'),
    'changes':Proof('权益变动','club',balances.movements,('slip','operation')),
    'rights':Proof('权益平衡','club',balances.account_totals,('member_id',),'client'),
    'tier':Proof('会籍汇总','club',balances.storefront,('home','tier','state')),
    'stock':Proof('库存余额','inventory',balances.inventory,('sku',),'stock'),
    'physical':Proof('实物平衡','inventory',balances.physical,('sku',),'stock'),
    'moves':Proof('收发记录','inventory',balances.transfers,('transfer_no',),'move'),
    'lots':Proof('货批追溯','inventory',balances.batches,('transfer_no','position_no'),'move'),
}

SETS={
    'morning':('day','tenders','settled','balance','trial','tier','physical'),
    'closing':('tickets','returns','day','tenders','channels','settled','vouchers','trial','revenue','balance'),
    'merchandise':('sku','stock','moves','lots','physical'),
    'customers':('contribution','accounts','changes','rights','tier'),
    'all':tuple(PROOFS),
}


def choose(scope):
    chosen=scope.basis.get('tables')
    if chosen is None:
        profile=scope.basis.get('profile','morning')
        if profile not in SETS:
            raise BusinessError('未找到本次会核目录')
        chosen=SETS[profile]
    result=[]
    for code in chosen:
        if code not in PROOFS:
            raise BusinessError('不支持的核对项目 '+code)
        proof=PROOFS[code]
        required={proof.area,*proof.extra}
        if required.issubset(scope.sections):
            result.append(code)
    if not result:
        raise BusinessError('本次交接不含所选的业务册')
    return result


@get('/balance/catalogue')
def list_forms(ctx):
    return dict(profiles=SETS,items=[
        dict(code=code,title=proof.title,area=proof.area,dimensions=proof.audit,source=proof.original)
        for code,proof in PROOFS.items()
    ])
