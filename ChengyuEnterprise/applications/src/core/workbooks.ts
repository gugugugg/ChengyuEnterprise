import { deliver, display, issue } from './district'
import type { Currency } from './format'
import type { Glossary } from './labels'

export const forms:Glossary={
  draft:['拟订','blue'],published:['已发布','green'],superseded:['存档',''],returned:['退回','orange'],
}
export const steps:Glossary={
  review:['待审','blue'],approved:['已签发','green'],returned:['退回','orange'],replaced:['已补刊',''],
}
export const questions:Glossary={
  pending:['待回复','orange'],answered:['待确认','blue'],resolved:['办结','green'],
}
export const delivery:Glossary={
  new:['未取件','blue'],seen:['已阅','teal'],signed:['已签收','green'],returned:['退回','orange'],
}
export const formats = {xlsx:'Excel 工作簿',csv:'CSV 明细',html:'网页打印版'}
export type Format = keyof typeof formats
export const ranges:Record<string,string>={
  today:'当日',yesterday:'上一日',week:'本周至今',month:'本月至今',
  last_month:'上个自然月',quarter:'本季至今',year:'本年至今',
}
export const columnTypes:Record<string,string>={
  text:'文字',integer:'整数',money:'金额',quantity:'数量',ratio:'万分比',percent:'百分数',
  decimal:'小数',date:'日期',time:'时刻',
}
export type Scalar = string|number|boolean|null
export type Values = Record<string,string|number>
export type Cells = Record<string,Scalar>
export type Source = {template?:string;definition?:string;revision?:number;form?:Workbook;issue?:string}
export interface Standard {
  id:string
  title:string
  department:string
  sheets:string[]
  pages:number
}
export interface Index {
  templates:Standard[]
  sources:Record<string,string>
  sales_fields:Record<string,string>
}
export interface Column {
  key:string
  label:string
  format:string
  width?:number
  note?:string
  expression?:string
  summary?:string
  alert?:string
  decimals?:number
  hidden?:boolean
  bar?:boolean
  Title?:string
  IsMetric?:boolean
}
export interface Sheet {
  code:string
  name:string
  source:string
  caption?:string
  subtitle?:string
  columns:Column[]
  dimensions?:string[]
  top?:number
  compare?:boolean
  order_by?:string
  order?:string
  ties?:boolean
  filter?:string
  condition?:string
  groups?:string[]
  period?:string
  options?:Record<string,unknown>
}
export interface Workbook {
  title:string
  department:string
  sheets:Sheet[]
  footnote?:string
  template?:string
}
export interface Definition {
  ref:string
  revision:number
  title:string
  department:string
  state:string
  editor:string
  created_at:string
  note:string
  authorized:string
  approved_at:string
  response:string
}
export interface Design extends Definition {
  layout:Workbook
  editions:Definition[]
}
export interface Proof {
  title:string
  at:string
  publisher:string
  company:string
  period:string
  pages:number
  count:number
  sheets:Page[]
}
export interface Page {
  code:string
  name:string
  caption:string
  subtitle:string
  currency:Currency
  source_rows:number
  visible_rows:number
  count:number
  marked:number
  columns:Column[]
  lines:Line[]
  totals:Cells
}
export interface Line {
  sequence:number
  kind:string
  title:string
  level:number
  data:Cells
  flags:string[]
  marked:boolean
}
export interface Draft {
  id:string
  store_id:string
  title:string
  template:string
  definition:string
  revision:number
  period_from:string
  period_to:string
  prepared:string
  compiled:string
  based_on:string
  pages:number
  row_count:number
  foreword:string
  state:string
  reviewed:string
  decided:string
  decision:string
}
export interface Publication extends Draft {
  successors:Draft[]
  questions:Question[]
  delivery:Receipt[]
  parameters:Values
}
export interface Point {
  sheet:string
  position?:number
  field?:string
}
export interface Question extends Point {
  id:string
  issue:string
  title:string
  caption:string
  prior:string
  subject:string
  raised_by:string
  raised_at:string
  answered_by:string
  answered_at:string
  answer:string
  state:string
  thread:{seq:number;author:string;happened:string;response:string;state:string}[]
}
export interface CellChange {
  key:string
  before:Scalar
  after:Scalar
  delta?:number
}
export interface Changes {
  sheet:string
  name:string
  currency:Currency
  headings:Record<string,string>
  keys:string[]
  counts:Record<string,number>
  changes:{keys:Cells;kind:string;cells:CellChange[];left:number;right:number}[]
  totals:CellChange[]
}
export interface Comparison {
  count:number
  sheets:Changes[]
}
export interface Recipient {
  desk:string
  recipient:string
}
export interface Folder {
  id:string
  name:string
  keeper:string
  changed:string
  recipients:Recipient[]
  description:string
  active:number
  size:number
  schedules:number
}
export interface PrintFile {
  filename:string
  type?:string
  format:Format
  size?:number
  rows?:number
  bytes?:number
  version?:number
  content:string
}
export interface Receipt extends Recipient {
  id:string
  document:string
  task:string
  schedule:string
  issue:string
  sender:string
  dispatched:string
  subject:string
  period:string
  due_at:string
  state:string
  first_read:string
  handled_by:string
  closed:string
  answer:string
  reminder:string
  reminded:number
  forwarded:string
  version:number
  format:Format
  bytes:number
  rows:number
  attachment?:PrintFile
}
export interface Schedule {
  id:string
  folder:string
  book:string
  definition:string
  revision:number
  template:string
  creator:string
  prepared:string
  title:string
  parameters:Values
  recipients:Recipient[]
  format:Format
  active:number
  next_tick:string
  last_tick:string
  last_task:string
  issued:number
  first_at:string
  repeat_mode:string
  zone:string
  catch_up:string
}
export interface Summary {
  name:string
  sent:number
  opened:number
  signed:number
  returned:number
  pending:number
  overdue:number
  avg_minutes:number
}
export function address(p:Recipient) {
  return p.desk ? p.recipient+' · '+p.desk : p.recipient
}
export function formatCell(value:Scalar,c:Column,unit:Currency) {
  if(value==null)return ''
  if(c.format==='ratio'||c.format==='percent'){
    const places=c.decimals!=null&&c.decimals>=0?c.decimals:2
    const ratio=Number(value)*(c.format==='ratio'?0.0001:1)
    return ratio.toLocaleString('zh-CN',{style:'percent',minimumFractionDigits:places,maximumFractionDigits:places})
  }
  return display(value,c.format,unit)
}
export function download(file:PrintFile) {
  const mime={
    csv:'text/csv',html:'text/html',xlsx:'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
  }
  deliver({content:file.content,name:file.filename,mime:file.type||mime[file.format]})
}
export async function exportCopy(source:Source,format:Format,values?:Values) {
  download(await issue<PrintFile>('forms/export',{...source,format,values}))
}
export function saved(r:Definition):Source {
  return {definition:r.ref,revision:r.revision}
}
export function original(r:Draft):Source {
  return {issue:r.id}
}
