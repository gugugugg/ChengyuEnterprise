import { type Currency,money,fromMinor,stamp } from './format'
import type { ColumnSpec } from './export'
import type { Glossary } from './labels'
import { storeName } from './station'
import { printSheets } from './paper'

export interface Account {
  code:string
  title:string
  group_name:string
  normal:string
  posting:number
  parent?:string
  enabled:number
}
export interface JournalRow {
  id:string
  voucher_id:string
  position:number
  account:string
  account_name:string
  debit:number
  credit:number
  memo:string
  dimension?:string
  counterpart?:string
}
export interface Entry extends JournalRow {
  store_id:string
  currency:Currency
  kind:string
  operator:string
  status:string
  ref?:string
  business_date:string
  created_at:string
}
export interface DetailedAccount {
  account:string
  title:string
  from:string
  to:string
  opening:number
  closing:number
  lines:(JournalRow&{balance:number;kind:string;ref:string;business_date:string})[]
}
export interface Voucher {
  id:string
  store_id:string
  currency:Currency
  business_date:string
  created_at:string
  kind:string
  ref?:string
  memo:string
  operator:string
  status:string
  reversed_by?:string
  total:number
  origin:string
}
export interface VoucherDetail extends Voucher {
  lines:JournalRow[]
}
export interface Balance {
  open_amount:number
  debit:number
  credit:number
  balance:number
}
export interface AccountBalance extends Balance {
  account:string
  title:string
  group_name?:string
  normal?:string
}
export interface Trial {
  lines:AccountBalance[]
  totals:Balance
  balanced:boolean
}
export interface TrialPeriod extends Trial {
  from:string
  to:string
  store_id:string
  currency:Currency
}
export interface Summary {
  store_id:string
  period:string
  date:string
  start_date:string
  end_date:string
  currency:Currency
  sales:number
  refunds:number
  net:number
  tax:number
  cost:number
  tickets:number
  refund_count:number
  status:string
}
export interface Closing extends Summary {
  id:string
  operator:string
  created_at:string
  reopened_at?:string
  reopen_reason?:string
}
export interface ClosingDetail extends Closing {
  lines:AccountBalance[]
}
export interface ControlSheet extends Summary {
  discount:number
  payments:{method:string;sales:number;tickets:number;refunds:number;net:number}[]
  balance:Trial
  previous?:Closing
  difference:number
  margin:number
}
export const kinds:Record<string,string>={
  sale:'柜台销售',refund:'销售退货',receipt:'采购入库','vendor-claim':'退供扣款',manual:'人工凭证',offset:'冲销',
  bank:'渠道清算','payment-correction':'收款更正',expense:'报销确认','expense-payment':'报销付款',
  count:'盘点',loss:'报损',adjustment:'库存调整','stock-count':'盘点调整','stock-loss':'报损',
  topup:'储值充值',withdraw:'储值退款',reversal:'充值撤销','web-sale':'线上销售','web-payment':'网单收款',
  'web-refund':'网单退款','service-fee':'服务费',
}
export const origins:Record<string,string>={
  counter:'柜台',finance:'财务',warehouse:'仓储',supply:'采购',payable:'应付',settlement:'清算',
  'customer-service':'服务台',commerce:'线上',club:'会员',online:'线上',membership:'会籍',
}
export const voucherStates:Glossary={
  draft:['草稿',''],posted:['已记账','green'],reversed:['已冲销','orange'],
}
export const closingStates:Glossary={open:['待结账','blue'],closed:['已结账','green'],reopened:['已重开','orange']}
export const periods:Record<string,string>={day:'日结',month:'月结'}
export const sides:Record<string,string>={debit:'借',credit:'贷'}
export const accountName=(r:Account)=>r.code+'　'+r.title
export const kindName=(value:string)=>kinds[value]||value
export const originName=(value:string)=>origins[value]||value
export const ledgerColumns:ColumnSpec<Entry>[]=[
  ['营业日',r=>r.business_date],['门店',r=>storeName(r.store_id)],['凭证号',r=>r.voucher_id],
  ['行号',r=>r.position],['科目编码',r=>r.account],['科目名称',r=>r.account_name],
  ['摘要',r=>r.memo],['币种',r=>r.currency],['借方',r=>fromMinor(r.debit,r.currency)],
  ['贷方',r=>fromMinor(r.credit,r.currency)],['业务类型',r=>kindName(r.kind)],['关联单据',r=>r.ref],
  ['核算维度',r=>r.dimension],['往来对象',r=>r.counterpart],['经办人',r=>r.operator],
]
export const voucherColumns:ColumnSpec<Voucher>[]=[
  ['凭证号',r=>r.id],['营业日',r=>r.business_date],['门店',r=>storeName(r.store_id)],
  ['摘要',r=>r.memo],['币种',r=>r.currency],['金额',r=>fromMinor(r.total,r.currency)],
  ['来源',r=>originName(r.origin)],['类型',r=>kindName(r.kind)],['关联单据',r=>r.ref],
  ['状态',r=>voucherStates[r.status]?.[0]],['经办人',r=>r.operator],['制单时间',r=>stamp(r.created_at)],
]
export function printVoucher(r:VoucherDetail) {
  printSheets({
    title:'记账凭证',meta:[storeName(r.store_id)+'　'+r.business_date+'　'+r.id+'　'+r.currency,
      kindName(r.kind)+'　'+r.memo+'　'+(r.ref||'')+'　'+voucherStates[r.status]?.[0]],
    columns:['行','核算科目','摘要','核算维度','往来对象','借方','贷方'],
    rows:r.lines.map(l=>[l.position,l.account+' '+l.account_name,l.memo,l.dimension,l.counterpart,
      money(l.debit,r.currency),money(l.credit,r.currency)]),
    after:['借贷合计　'+money(r.total,r.currency,true),'制单　'+r.operator+'　　　　　　　审核　　　　　　　记账'],
  })
}
export function totals(lines:Balance[]) {
  return lines.reduce<Balance>((s,r)=>({
    open_amount:s.open_amount+r.open_amount,debit:s.debit+r.debit,credit:s.credit+r.credit,balance:s.balance+r.balance,
  }),{open_amount:0,debit:0,credit:0,balance:0})
}
