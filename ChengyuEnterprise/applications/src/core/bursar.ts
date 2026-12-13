import type { Glossary } from './labels'
import type { Obligation, History } from './mall'
import type { Currency } from './format'

export const progress:Glossary={
  posted:['已挂账','blue'],open:['待办','orange'],negotiating:['协商中','blue'],
  submitted:['待复核','orange'],approved:['已核准','green'],reversed:['已冲回',''],
  draft:['待审','orange'],authorized:['已授权','teal'],returned:['已退回','red'],
  withdrawn:['已撤回',''],sent:['已交接','blue'],partial:['部分到账','orange'],closed:['已办结','green'],
  complete:['已付清','green'],paid:['已付','green'],requested:['待付','blue'],cancelled:['已撤',''],
  unconfirmed:['待回单','orange'],refused:['未受理','red'],pending:['处理中','orange'],rejected:['未受理','red'],reversed_payment:['已退汇','red'],
  error:['有误','red'],duplicate:['重复','orange'],waiting:['未到期','blue'],accepted:['接收','green'],
  available:['可安排','teal'],future:['未到期','blue'],pledged:['留存中','orange'],held:['暂缓','orange'],
  stopped:['暂停','orange'],blocked:['暂缓','orange'],reserved:['已预占','blue'],in_progress:['在途','teal'],
}
export const activities:Record<string,string>={open:'申请',delegate:'转办',respond:'复议',close:'审结'}
export const actions:Record<string,string>={approve:'授权付款',return:'退回制单',withdraw:'撤回授权'}
export const fundKinds:Record<string,string>={payment:'结款',fee:'手续费',transfer:'调拨',return:'退汇',charge:'手续费'}
export const replies:Record<string,string>={paid:'到账',returned:'退汇',refused:'未受理',accepted:'受理',pending:'处理中',cancelled:'撤销'}
export interface Claim {
  id:string
  tenant:string
  obligation:string
  opened:string
  amount:number
  category:string
  statement:string
  applicant:string
  submitted:string
  owner?:string
  due_at:string
  state:string
  closed?:string
  finding?:string
  deduction?:number
  resolution?:string
  voucher?:string
}
export interface ClaimLog extends Claim {
  document:Obligation
  events:{
    event:number;activity:string;author:string;stamp:string;message:string;attachment?:string;amount?:number
  }[]
}
export interface Fee {
  code:string
  name:string
  account:string
}
export interface Charge {
  id:string
  tenant:string
  merchant:string
  lease?:string
  target?:string
  kind:string
  reference?:string
  issued:string
  due:string
  description:string
  amount:number
  applicant:string
  state:string
  response?:string
  reviewer?:string
  voucher?:string
  obligation?:string
}
export interface Ledger extends Obligation {
  activity?:History
  claims:Claim[]
  payment?:{
    maturity:string;available:number;remaining:number;restricted:number;returned:number;paid:number
    ready:boolean;stage:string;delay:number;overdue:number
  }
  payments:{
    ref:string;at:string;target:string;reverse:string;amount:number;account:string;bank:string;memo?:string
  }[]
  offsets:{credit:string;debit:string;amount:number}[]
}
export interface Cash {
  opening:number
  accrued:number
  balance:number
  protected:number
  reserved:number
  available:number
}
export interface Fund extends Cash {
  id:string
  currency:Currency
  name:string
  source:string
  bank:string
  changed:string
  as_of:string
  promised:number
  charges:number
  slips:number
  specification:{
    fixed?:number;fee_bp?:number;max_pay?:number;min_pay?:number;minimum?:number;maximum?:number;delay?:number
  }
}
export interface Accounts {
  items:Fund[]
  totals:Cash
  as_of:string
}
export interface Statement {
  from:string
  to:string
  opening:number
  closing:number
  debit:number
  credit:number
  as_of:Fund
  rows:{
    id:string;fund:string;amount:number;kind:string;business_date:string;doc:string;operator:string;
    memo:string;created:string;balance:number;debit:number;credit:number
  }[]
}
export interface Entry {
  id:string
  settlement:string
  title:string
  currency:Currency
  total:number
  charges:number
  orders:number
  parties:number
  creator:string
  created:string
  issued?:string
  reviewer?:string
  state:string
  report?:string
  delivered?:string
  changed:string
}
export interface Advice {
  seq:number
  id:string
  tenant:string
  obligation:string
  fund:string
  destination:string
  amount:number
  fee:number
  expected:string
  settled:number
  state:string
}
export interface Teller {
  bank:string
  account:string
  starting:number
  reserve:number
  payment:number
  fees:number
  remaining:number
  count:number
}
export interface Batch {
  batch:string
  encoding:string
  bytes:number
  count:number
  account:string
  bank:string
  first:string
  last:string
  amount:number
  fee:number
  arrival:string
}
export interface Instruction extends Entry {
  rows:Advice[]
  settled:number
  tellers:Teller[]
  batches:Batch[]
}
export interface BankFile {
  name:string
  batch:string
  fund:string
  count:number
  amount:number
  bytes:number
  encoding:string
  content:string
}
export interface Summary {
  amount?:number
  fees?:number
  count?:number
  total?:number
}
export interface Estimate {
  as_of:string
  to_remit:number
  parties:number
  totals:Summary
  bank:{instructions:{
    bank:string;account:string;amount:number;arrival:string;fee:number;cost:number;urgent:boolean;ref:string
    order:string;seller:string;recipient:string;contract:string;title:string;batch:string;line:number
  }[];batches:Batch[]}
  plan:{tellers:Teller[];pending:unknown[]}
  restricted:{id:string;tenant:string;outstanding:number;blocked:number;in_progress:number;state:string}[]
  unavailable:unknown[]
}
export interface Repricing {
  before:string
  after:string
  original:Summary
  review:Summary
  differences:{
    order:string;fund:string;recipient:string;first:Summary;now:Summary;change:number;fees:number
  }[]
}
export interface Receipt {
  receipt:string
  ref:string
  day:string
  action:string
  amount:number
  fee:number
  bank?:string
  original?:string
  reason?:string
}
export interface Acknowledgement {
  position:number
  payload:Receipt
  decision:string
  reason?:string
}
export interface Response {
  id:string
  received:number
  counts:Record<string,number>
  rejected:Acknowledgement[]
  posted:unknown[]
}
export interface Audit {
  through:string
  logs:{
    id:string;arrived:string;operator:string;bank_ref?:string;notes?:string;received:number;errors:number;
    accepted:number;duplicates:number;waiting:number
  }[]
  details:{
    ref:string;batch:string;seller:string;order:string;bank:string;account:string;amount:number;last:string
    state:string;paid:number;returned:number;net:number;remaining:number;replacement:number;awaiting:number
    fee:number;estimated:number;variation:number;comment:string
  }[]
  batches:{
    batch:string;account:string;amount:number;paid:number;returned:number;net:number;fee:number;awaiting:number;
    replacement:number;estimated:number;variation:number;debit:number;difference:number
  }[]
  accepted:(Receipt&{applied:string;net:number;state:string})[]
}
export interface Remittance {
  id:string
  request?:string
  instruction?:string
  reference:string
  bank:string
  transaction_no:string
  tenant:string
  currency:Currency
  fund:string
  posted:string
  destination:string
  amount:number
  fee:number
  kind:string
  reverse_of?:string
  early:number
  created:string
  operator:string
  voucher:string
  notes?:string
}
export interface ReceiptPage extends Remittance {
  returns:Remittance[]
  offsets:{
    order:string;payment:string;date:string;applied:number;outstanding:number;earlier:boolean;returned:number
  }[]
}
