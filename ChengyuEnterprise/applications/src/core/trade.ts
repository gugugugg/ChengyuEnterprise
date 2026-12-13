import { type Currency,money,qty,fromMinor,stamp } from './format'
import { type Glossary,payments,statuses } from './labels'
import { type ColumnSpec } from './export'
import { printSheets } from './paper'
import { storeName } from './station'

export interface SaleItem {
  sku:string
  qty_milli:number
  discount_bp?:number
}
export interface PricedItem extends SaleItem {
  position:number
  name:string
  barcode:string
  unit:string
  price:number
  tax_bp:number
  gross:number
  net:number
  tax:number
  ex_tax:number
  discount:number
  cost:number
  returned_milli?:number
  returned_amount?:number
}
export interface Offer {
  id:string
  name:string
  amount:number
  coupon?:string
}
export interface Charge {
  amount:number
  method:string
  reference?:string|null
}
export interface QuoteHead {
  gross:number
  net:number
  tax:number
  ex_tax:number
  discount:number
  currency:Currency
  points_used:number
  offers:Offer[]
}
export interface Quote extends QuoteHead {
  lines:PricedItem[]
  earned:number
}
export interface Sale extends QuoteHead {
  id:string
  created_at:string
  store_id:string
  business_date:string
  shift_id:string
  member_id?:string
  operator:string
  source:string
  coupon?:string
  change:number
  refunded:number
  status:string
}
export interface Receipt extends Sale {
  lines:PricedItem[]
  payments:Charge[]
  earned?:number
}
export interface Hold {
  id:string
  store_id:string
  name:string
  member_id?:string
  coupon?:string
  created_at:string
  shift_id:string
  lines:SaleItem[]
}
export interface TaxSummary {
  total:number
  discount:number
  tax:number
  rates:{tax_bp:number;net:number;tax:number;ex_tax:number;discount:number}[]
}
export interface ReturnItem {
  position:number
  original_position:number
  sku:string
  name:string
  unit?:string
  qty_milli:number
  amount:number
  tax:number
  kind:string
  batch?:string
  movement?:string
}
export interface RefundBase {
  order_id:string
  store_id:string
  sale_store:string
  member_id?:string
  currency:Currency
  reason:string
  amount:number
  tax:number
  method:string
  disposition:string
}
export interface ReturnTerms extends RefundBase {
  lines:ReturnItem[]
  payments:Charge[]
  remaining:number
}
export interface Refund extends RefundBase {
  id:string
  shift_id:string
  created_at:string
  business_date:string
  operator:string
  status:string
  service_id?:string
}
export interface RefundDetail extends Refund {
  lines:ReturnItem[]
  payments:Charge[]
}
export interface ExchangeTerms {
  refund:ReturnTerms
  replacement:Quote
  returned:number
  charged:number
  difference:number
  currency:Currency
}
export interface Exchange {
  id:string
  store_id:string
  original_id:string
  refund_id:string
  replacement_id:string
  returned:number
  charged:number
  difference:number
  method:string
  created_at:string
}
export interface SaleEvent {
  seq:number
  ticket_id:string
  action:string
  store_id:string
  operator:string
  tag?:string
  happened:string
  value:number
  related_id?:string
  description:string
}
export interface SaleLinks {
  refunds:Refund[]
  stock:{id:string;warehouse_id:string;sku:string;kind:string;delta_milli:number;ref:string;created_at:string}[]
  vouchers:{id:string;status:string;memo:string;total:number;ref:string;created_at:string}[]
  invoices:{id:string;title:string;total:number;issued_at:string;status:string}[]
  cases:Service[]
  changes:{id:string;kind:string;old_value:string;new_value:string;reason:string;operator:string;created_at:string}[]
}
export interface Service {
  id:string
  store_id:string
  order_id?:string
  customer:string
  contact?:string
  kind:string
  reason:string
  status:string
  assigned?:string
  created_at:string
  updated_at:string
  due_at:string
  source:string
  resolution?:string
  refund_id?:string
  replacement_id?:string
}
export interface ServiceDetail extends Service {
  lines:{position:number;sku:string;name:string;original_position:number;qty_milli:number;condition:string;requested:number;unit:string}[]
  events:{id:string;status:string;action:string;operator:string;message:string;created_at:string}[]
  overdue:boolean
  category:string
}
export interface Workload {
  total:number
  overdue:number
  workload:{kind:string;assigned:string;total:number;over:number;waiting:number}[]
}
export const conditions:Record<string,string>={available:'可售',inspect:'待验',damaged:'破损'}
export const claims:Record<string,string>={
  return:'退货',exchange:'换货',missing:'短少',quality:'质量',price:'价签',delivery:'配送',complaint:'意见',
}
export const serviceState:Glossary={
  open:['待分派','orange'],assigned:['跟进中','teal'],waiting:['等顾客回复','purple'],resolved:['待回访','blue'],closed:['已办结',''],
}
export const caseActions:Record<string,string>={
  register:'登记',assign:'分派',contact:'联系',resolve:'处理',close:'回访',reopen:'重新受理',refund:'退款',exchange:'换货',
}
export const encounter:Record<string,string>={counter:'现场',phone:'电话',online:'线上',mail:'邮件'}
export const saleEvents:Record<string,string>={
  payment:'收款',return:'退款',exchange:'换货',remark:'备注',amendment:'更正',service:'售后受理',
  invoice:'开票',red:'红冲',print:'打印',
}
export const channels=['cash','wallet','card','gift','balance']
export const adjustable=['cash','wallet','card']
export const canReturn=(item:Sale)=>item.status==='paid'||item.status==='partial'
export const rest=(r:PricedItem)=>r.qty_milli-(r.returned_milli||0)
export const saleColumns:ColumnSpec<Sale>[]=[
  ['小票编号',r=>r.id],['营业日',r=>r.business_date],['交易时间',r=>stamp(r.created_at)],
  ['门店',r=>storeName(r.store_id)],['班次',r=>r.shift_id],['收银员',r=>r.operator],
  ['会员',r=>r.member_id],['币种',r=>r.currency],['原金额',r=>fromMinor(r.gross,r.currency)],
  ['折让',r=>fromMinor(r.discount,r.currency)],['实收',r=>fromMinor(r.net,r.currency)],
  ['税额',r=>fromMinor(r.tax,r.currency)],['已退',r=>fromMinor(r.refunded,r.currency)],
  ['净销售',r=>fromMinor(r.net-r.refunded,r.currency)],['状态',r=>statuses[r.status]?.[0]||r.status],
]
export const returnColumns:ColumnSpec<Refund>[]=[
  ['退款单号',r=>r.id],['原小票编号',r=>r.order_id],['营业日',r=>r.business_date],
  ['退货时间',r=>stamp(r.created_at)],['退货门店',r=>storeName(r.store_id)],['销售门店',r=>storeName(r.sale_store)],
  ['经办人',r=>r.operator],['退款渠道',r=>payments[r.method]||r.method],['币种',r=>r.currency],
  ['金额',r=>fromMinor(r.amount,r.currency)],['税额',r=>fromMinor(r.tax,r.currency)],['原因',r=>r.reason],
]
export function printReceipt(r:Receipt) {
  const amount=(n:number)=>money(n,r.currency)
  printSheets({
    title:storeName(r.store_id),compact:true,
    meta:[r.id,stamp(r.created_at)+'　'+r.operator,'币种　'+r.currency],
    columns:['商品','数量','单价','实收'],
    rows:r.lines.map(item=>[item.name,qty(item.qty_milli)+item.unit,amount(item.price),amount(item.net)]),
    after:[
      '优惠　'+amount(r.discount)+'　　合计　'+amount(r.net),
      ...r.payments.map(p=>payments[p.method]+'　'+amount(p.amount)),
      '找零　'+amount(r.change),'已退货　'+amount(r.refunded),
    ],
  })
}
export function printRefund(r:RefundDetail) {
  const amount=(n:number)=>money(n,r.currency)
  printSheets({
    title:'退货凭条',compact:true,
    meta:[storeName(r.store_id),r.id,'原单　'+r.order_id,stamp(r.created_at)+'　'+r.operator,'原因　'+r.reason],
    columns:['商品','数量','退款','状态'],
    rows:r.lines.map(l=>[l.name,qty(l.qty_milli),amount(l.amount),conditions[l.kind]]),
    after:['退款合计　'+amount(r.amount)+' '+r.currency,...r.payments.map(p=>payments[p.method]+'　'+amount(p.amount)),'客户签字'],
  })
}
