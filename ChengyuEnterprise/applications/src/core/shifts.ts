import { type Charge } from './trade'
import { type Shift,storeName,storeCurrency } from './station'
import { type Currency,money,stamp,fromMinor } from './format'
import { type ColumnSpec } from './export'
import { printSheets } from './paper'
import { payments } from './labels'

export interface ShiftReport extends Shift {
  payments:(Charge&{tickets:number})[]
  difference:number
  turnover:number
  drawer_net:number
  cash_revenue:number
}
export interface FloatMove {
  id:string
  shift_id:string
  direction:string
  operator:string
  amount:number
  receipt?:string
  reason:string
  created_at:string
}
export interface CategorySummary {
  category:string
  units_milli:number
  net:number
  discount:number
  tickets:number
}
export interface HourSummary {
  hour:string
  tickets:number
  sales:number
  discount:number
}
export const denominations:Record<Currency,number[]>={
  CNY:[10000,5000,2000,1000,500,100,50,10,5,2,1],
  JPY:[10000,5000,2000,1000,500,100,50,10,5,1],
  USD:[10000,5000,2000,1000,500,200,100,50,25,10,5,1],
}
const major=(r:Shift,n:number)=>fromMinor(n,storeCurrency(r.store_id))
export const shiftColumns:ColumnSpec<Shift>[]=[
  ['班次编号',r=>r.id],['门店',r=>storeName(r.store_id)],['收银员',r=>r.operator],
  ['开班',r=>stamp(r.opened_at)],['交班',r=>stamp(r.closed_at)],['币种',r=>storeCurrency(r.store_id)],
  ['备用金',r=>major(r,r.opening)],['销售笔数',r=>r.tickets],['销售额',r=>major(r,r.sales)],
  ['退款额',r=>major(r,r.refunds)],['净销售额',r=>major(r,r.sales-r.refunds)],
  ['存入',r=>major(r,r.cash_in)],['取出',r=>major(r,r.cash_out)],['应有现金',r=>major(r,r.expected_cash)],
  ['实点',r=>r.actual_cash==null?null:major(r,r.actual_cash)],
  ['长短款',r=>r.actual_cash==null?null:major(r,r.actual_cash-r.expected_cash)],['交班备注',r=>r.note],
]
export function printShift(r:ShiftReport) {
  const unit=storeCurrency(r.store_id)
  const value=(amount:number|null)=>money(amount,unit)
  const meta=[
    storeName(r.store_id)+'　'+r.id,'收银员　'+r.operator,
    stamp(r.opened_at)+' 至 '+stamp(r.closed_at),'币种　'+unit,
  ]
  printSheets({
    title:'交接班签认单',meta,
    columns:['期初备用金','存入','取出','现金净收入','应有现金','实点现金','长短款'],
    rows:[[r.opening,r.cash_in,r.cash_out,r.cash_revenue,r.expected_cash,r.actual_cash,
      r.actual_cash===null?null:r.actual_cash-r.expected_cash].map(value)],
    after:[
      '营业额　'+value(r.sales)+'　退款　'+value(r.refunds)+'　净销售　'+value(r.turnover),
      ...r.payments.map(p=>payments[p.method]+'　收款 '+p.tickets+' 笔，收取 '+value(p.amount)),
      '备注　'+(r.note||''),'交班人　　　　　　　　　接班人　　　　　　　　　复核人',
    ],
  })
}
