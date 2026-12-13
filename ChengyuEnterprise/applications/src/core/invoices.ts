import { type Currency,qty,money,stamp,percent,fromMinor } from './format'
import { type Glossary } from './labels'
import { type ColumnSpec } from './export'
import { printSheets } from './paper'
import { storeName } from './station'

export interface InvoiceItem {
  ticket_id:string
  item_no:number
  sku:string
  name:string
  qty_milli:number
  tax_bp:number
  tax:number
  total:number
}
export interface Invoiceable {
  order_id:string
  currency:Currency
  lines:InvoiceItem[]
  total:number
  tax:number
}
export interface Invoice {
  id:string
  store_id:string
  customer?:string
  title:string
  tax_no?:string
  kind:string
  currency:Currency
  total:number
  tax:number
  amount:number
  issued_at:string
  status:string
  original?:string
  reason?:string
  recipient?:string
}
export interface InvoiceDetail extends Invoice {
  lines:InvoiceItem[]
  credits:{id:string;total:number;tax:number;issued_at:string}[]
}
export interface TaxStats {
  documents:number
  total:number
  tax:number
  ex_tax:number
}
export interface InvoiceSummary {
  from:string
  to:string
  rows:(TaxStats&{kind:string;tax_bp:number})[]
  totals:TaxStats
}
export const invoiceKinds:Record<string,string>={business:'企业',personal:'个人',credit:'红字'}
export const invoiceStates:Glossary={issued:['已开具','green'],void:['已作废','']}
export const invoiceColumns:ColumnSpec<Invoice>[]=[
  ['单号',r=>r.id],['开具时间',r=>stamp(r.issued_at)],['票种',r=>invoiceKinds[r.kind]],
  ['抬头',r=>r.title],['税号',r=>r.tax_no],['接收方',r=>r.recipient],['客户',r=>r.customer],
  ['币种',r=>r.currency],['金额',r=>fromMinor(r.amount,r.currency)],
  ['税额',r=>fromMinor(r.tax,r.currency)],['价税合计',r=>fromMinor(r.total,r.currency)],
  ['状态',r=>invoiceStates[r.status]?.[0]],['原票',r=>r.original],['原因',r=>r.reason],
]
export function printInvoice(r:InvoiceDetail) {
  const amount=(n:number)=>money(n,r.currency)
  printSheets({
    title:invoiceKinds[r.kind]+'发票明细',meta:[
      storeName(r.store_id)+'　'+r.id+'　'+stamp(r.issued_at)+'　'+invoiceStates[r.status]?.[0],
      '抬头　'+r.title+'　'+(r.tax_no||'')+'　'+r.currency,
    ],
    columns:['小票号','项目','货号','数量','金额','税率','税额','价税合计'],
    rows:r.lines.map(line=>[line.ticket_id,line.name,line.sku,qty(line.qty_milli),
      amount(line.total-line.tax),percent(line.tax_bp),amount(line.tax),amount(line.total)]),
    after:['金额 '+amount(r.amount)+'　税额 '+amount(r.tax)+'　价税合计 '+amount(r.total),r.reason||''],
  })
}
