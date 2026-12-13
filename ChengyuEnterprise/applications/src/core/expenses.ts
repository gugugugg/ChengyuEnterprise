import type { Glossary } from './labels'
import { type Currency,fromMinor,money,stamp } from './format'
import type { ColumnSpec } from './export'
import { printSheets } from './paper'
import { storeName } from './station'

export interface Cost {
  code:string
  name:string
  account:string
}
export interface Expense {
  id:string
  kind:string
  store_id:string
  incurred:string
  applicant:string
  dept:string
  payee:string
  purpose:string
  currency:Currency
  amount:number
  submitted_at:string
  confirmed_at?:string
  paid_at?:string
  voucher_id?:string
  buyer?:string
  rejection?:string
  status:string
}
export interface ExpenseDetail extends Expense {
  lines:{
    position:number
    type:string
    ref?:string
    detail?:string
    amount:number
  }[]
  payment?:string
}
export interface ExpenseSummary {
  from:string
  to:string
  total:number
  lines:{dept:string;type:string;name:string;amount:number;documents:number}[]
}
export const expenseState:Glossary={
  pending:['待确认','orange'],approved:['待支付','blue'],paid:['已支付','green'],returned:['已退回',''],
}
export const expenseColumns:ColumnSpec<Expense>[]=[
  ['报支编号',r=>r.id],['门店',r=>storeName(r.store_id)],['费用日期',r=>r.incurred],['提交时间',r=>stamp(r.submitted_at)],
  ['部门',r=>r.dept],['申请人',r=>r.applicant],['收款人',r=>r.payee],['用途',r=>r.purpose],
  ['币种',r=>r.currency],['金额',r=>fromMinor(r.amount,r.currency)],['状态',r=>expenseState[r.status]?.[0]],
  ['审批人',r=>r.buyer],['记账凭证',r=>r.voucher_id],['付款时间',r=>stamp(r.paid_at)],['退回原因',r=>r.rejection],
]
export function printExpense(x:ExpenseDetail,types:Cost[]) {
  printSheets({
    title:'费用报支单',meta:[
      storeName(x.store_id)+'　'+x.id+'　'+expenseState[x.status]?.[0],
      '部门　'+x.dept+'　申请人　'+x.applicant+'　收款人　'+x.payee,
      '费用日期　'+x.incurred+'　用途　'+x.purpose,
    ],
    columns:['序号','费用项目','票据编号','明细','金额'],
    rows:x.lines.map(l=>[l.position,types.find(c=>c.code===l.type)?.name||l.type,l.ref,l.detail,money(l.amount,x.currency)]),
    after:['合计　'+money(x.amount,x.currency,true)+'　'+x.currency,
      '经办人　　　　　　部门确认　'+(x.buyer||'')+'　　　　　　财务　　　　　　收款人'],
  })
}
