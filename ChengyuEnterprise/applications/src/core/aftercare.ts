import type { Currency } from './format'
import type { Glossary } from './labels'
import { workstation } from './station'

export type Disposition='available'|'inspect'|'damaged'
export const dispositions:Glossary={
  available:['可售','green'], inspect:['待验','orange'], damaged:['破损','red'],
}
export type Stage='submitted'|'assigned'|'approved'|'returned'|'declined'|'cancelled'|'expired'|'inspected'|'paid'
export const stages:Glossary={
  submitted:['待审批','orange'],assigned:['已转办','blue'],approved:['已核准','teal'],
  returned:['待补交','orange'],declined:['未受理','red'],cancelled:['已撤回',''],
  expired:['已到期',''],inspected:['已验货','blue'],paid:['已退款','green'],
}
export type Action='assign'|'approve'|'decline'|'return'|'withdraw'|'supplement'|'extend'|'comment'
export const actions:Record<Action,string>={
  assign:'转办',approve:'核准退款',decline:'不予受理',return:'退补资料',
  withdraw:'撤回申请',supplement:'补交资料',extend:'延长回执',comment:'补记意见',
}
export const marks:Record<string,string>={
  ...actions,present:'受理',inspect:'验退交班',expire:'到期',payment:'柜台付款',
  receipt:'回传',paid:'退款回执',dispatch:'送出',receive:'领回执',cashier:'柜台退款',
  issue:'拟稿',review:'签批',seat:'席位变更',lookup:'调阅原件',
}
export const serialStates:Glossary={
  sent:['已送达','green'],waiting:['待递送','orange'],returned:['退件','red'],
  queued:['待发','orange'],held:['暂挂','orange'],pending:['待传','orange'],
}

export function deskPath() {
  return workstation.role==='pos'?'/pos/assistance':'/hq/returns'
}
export function pending(stage:Stage) {
  return ['assigned','returned','submitted'].includes(stage)
}
export function payable(stage:Stage) {
  return ['approved','inspected'].includes(stage)
}
export function options(stage:Stage,own:boolean,regional:boolean) {
  const choices:Action[]=[]
  if (pending(stage)) {
    if (regional) choices.push('approve','assign','return','decline')
    if (own&&stage==='returned') choices.push('supplement')
  }
  if (payable(stage)&&regional) choices.push('extend')
  if ((pending(stage)||payable(stage))&&own) choices.push('withdraw')
  choices.push('comment')
  return choices
}

export interface TicketLine {
  position:number
  sku:string
  name:string
  barcode:string
  unit:string
  qty_milli:number
  price:number
  net:number
  returned_milli:number
  returned_amount:number
  available_milli:number
  available:number
  held_milli?:number
}
export interface SaleProof {
  ticket:string
  sale:string
  outlet:string
  sale_name:string
  outlet_name:string
  currency:Currency
  state:string
  source:string
  amount:number
  assigned?:string
  center?:string
  same_currency:boolean
  same_warehouse:boolean
  same_store:boolean
  in_service:boolean
  preliminary:boolean
  receipt:{
    id:string
    business_date:string
    member_id?:string
    net:number
    refunded:number
    held?:number
    remaining:number
    lines:TicketLine[]
    payments:{method:string;amount:number}[]
    applications?:{id:string;original:number;qty_milli:number;sku:string;outlet:string;state:Stage;amount:number}[]
  }
  customer?:{id:string;name:string;tier:string}
  cases:{id:string;status:string;kind:string;store_id:string;reason:string;refund_id?:string}[]
  refunds:{id:string;store_id:string;amount:number;reason:string;created_at:string}[]
  pending:{id:string;store_id:string;status:Stage;amount:number}[]
}
export interface Proposal {
  ready:boolean
  source:string
  short:{line:number;sku:string;missing:number}[]
  regional_amount:number
  desk?:string
  agent?:string
  proposed:{
    method:string
    amount:number
    remaining:number
    tax:number
    lines:{
      position:number;original_position:number;sku:string;name:string;unit:string
      qty_milli:number;amount:number;tax:number;kind:Disposition;batch?:string
    }[]
    payments:{method:string;amount:number;reference?:string}[]
  }
}
export interface ReturnRow {
  id:string
  mandate:string
  outlet:string
  sale_store:string
  ticket:string
  order_day:string
  business_day:string
  member_id?:string
  customer?:string
  contact?:string
  state:Stage
  reason:string
  disposition:Disposition
  method:string
  currency:Currency
  amount:number
  item_count:number
  tax:number
  local_case:string
  operator:string
  created_at:string
  expires_at:string
  reviewer?:string
  review_time?:string
  comment_text?:string
  assignee?:string
  refund_no?:string
  paid_at?:string
  paid_amount?:number
  voucher?:string
}
export interface Copy {
  id:string;original:string;ticket:string;status:Stage;local_case:string
  operator:string;created_at:string;checked_at:string;valid_through:string
  amount:number;currency:Currency;refund_id?:string;transmitted?:string
  customer?:string;contact?:string;reason:string
}
export interface Application extends ReturnRow {
  checked_at?:string
  lines:{
    line:number;original:number;sku:string;article:string;measure:string;qty_milli:number
    disposition:Disposition;amount:number;tax:number;cost:number;movement?:string;batch?:string
  }[]
  payments:{position_no:number;method:string;proposed:number;original?:string;paid?:number}[]
  history:{
    seq:number;action_code:string;original?:Stage;resulting:Stage;title:string
    store_id:string;operator:string;recorded:string
  }[]
  settlements:{id:string;origin:string;beneficiary:string;status:string;amount:number;commission:number;payable:number}[]
}
export interface Remittance {
  id:string
  refund:{id:string;amount:number;method:string}
  voucher:string
  service:string
  delivery:string
  dispatch:string
  inspection?:string
}
export interface Mail {
  id:string;kind:string;number:string;reference:string;amount:number;status:string;operator:string
  created_at:string;sent_at?:string;sends:number;comments?:string
}
export interface Delivery {
  prepared:number;count:number;returned:number
}
export interface ReceiptRow {
  id:string;original:string;ticket:string;refund_id:string;voucher:string;local_case:string
  face:number;status:string;actual?:number;shift_id?:string;transmitted?:string;business_date:string
  method:string;posting?:string;followup?:string;tendered:number;gap:number
}
export interface SummaryLine {
  applications:number;remote:number;waiting:number;authorized:number;discontinued:number
  completed:number;proposed:number;reserved:number;paid:number;variance:number
}
export interface Summary {
  currency:Currency
  items:(SummaryLine & {code:string})[]
  totals:SummaryLine
}
