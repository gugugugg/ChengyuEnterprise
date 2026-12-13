import type { Currency } from './format'
import type { Glossary } from './labels'
import { shortName } from './district'

export type Decision='approved'|'rejected'|'cancelled'
export type Progress='draft'|'posting'|'collecting'|'settled'|Decision
export type Step='obligation'|'claim'|'disburse'|'collect'
export type Side='origin'|'beneficiary'
export const decisions:Record<Decision,string>={approved:'批准清算',rejected:'退回',cancelled:'撤销'}
export const states:Glossary={
  draft:['待签批','orange'],approved:['待双方入账','blue'],posting:['已记往来','teal'],
  collecting:['收付款中','blue'],settled:['已销账','green'],rejected:['已退回','red'],cancelled:['已撤销',''],
}
export const titles:Record<Step,string>={
  obligation:'确认应付',claim:'确认应收',disburse:'银行拨款',collect:'银行收款',
}
export const routines:Step[]=['obligation','claim','disburse','collect']
export const sides:Record<Step,Side>={
  obligation:'origin',claim:'beneficiary',disburse:'origin',collect:'beneficiary',
}
export const ages:Record<string,string>={
  within_7:'7 天以内',within_30:'8 至 30 天',within_60:'31 至 60 天',older:'超过 60 天',
}
export interface Figures {
  amount:number
  goods:number
  commission:number
  tax:number
  payable:number
}
export interface Refund extends Figures {
  application:string
  refund_no:string
  ticket:string
  voucher:string
  operator:string
  method:string
  paid_at:string
  business_day:string
  customer?:string
}
export interface Pair {
  origin:string
  beneficiary:string
  currency:Currency
  start_date:string
  through:string
}
export interface Pending extends Pair,Figures {
  items:Refund[]
  count:number
  rate_bp:number
}
export interface Deal extends Pair,Figures {
  id:string
  title:string
  opened:string
  maker:string
  status:Progress
  approved_by?:string
  approved_at?:string
  remarks?:string
  daily_rate:number
  sources?:number
  posted?:number
}
export interface Entry {
  agreement:string
  kind:Step
  store_id:string
  party:string
  amount:number
  currency:Currency
  business_day:string
  voucher:string
  post:string
  operator:string
  status:string
  status_delivery?:string
  sends?:number
  sent_at?:string
  comments?:string
}
export interface Agreement extends Deal {
  items:Refund[]
  postings:{
    journal_type:Step;store_id:string;reference:string;amount:number
    business_day:string;operator:string;created_at:string;memo:string
  }[]
  local:Entry[]
  outstanding:Step[]
  options:{code:Step;title:string;party:string;amount:number}[]
}
export interface Settlement {
  kind:Step
  store_id:string
  party:string
  title:string
  total:number
  recorded:boolean
  entries:{account:string;debit:number;credit:number;memo:string;dimension?:string;counterpart?:string}[]
}
export interface Plan {
  id:string
  currency:Currency
  payable:number
  steps:Settlement[]
}
export interface Position {
  receivables:number
  payables:number
  in_transit:number
}
export interface AgingRow extends Position {
  id:string;origin:string;beneficiary:string;status:Progress;through:string
  payable:number;days:number;debt:number;claims:number;remitted:number;credited:number
  open:number;bucket:string
}
export interface Aging extends Position {
  currency:Currency
  through:string
  by_age:Record<string,number>
  items:AgingRow[]
}
export interface Reconciliation {
  through:string
  currency:Currency
  items:{
    id:string;status?:Progress;portal:Partial<AgingRow>;local:Position;gaps:Position
    amounts:Partial<Record<Step,number>>;difference:boolean
  }[]
  totals:Partial<Position>&{disputes?:number;pending?:number}
}
export interface Registered {
  id:string;kind:Step;party:string;voucher:string;amount:number;receipt:string;status:string
}
export function figures(items:Refund[]):Figures {
  return items.reduce((total,row)=>({
    amount:total.amount+row.amount,
    goods:total.goods+row.goods,
    commission:total.commission+row.commission,
    tax:total.tax+row.tax,
    payable:total.payable+row.payable,
  }),{amount:0,goods:0,commission:0,tax:0,payable:0})
}
export function pairName(row:Pick<Pair,'origin'|'beneficiary'>) {
  return shortName(row.origin)+' → '+shortName(row.beneficiary)
}
