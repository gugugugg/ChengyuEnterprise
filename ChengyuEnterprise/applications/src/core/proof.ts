import type { Glossary } from './labels'
import type { Currency } from './format'
import type { Book } from './district'

export interface Totals {
  source:number
  target:number
  compared:number
  agreed:number
  allowed:number
  missing:number
  added:number
  changed:number
  repeated:number
  disputes:number
  sheets:number
  unassigned:number
  open_cases:number
}
export interface IndexRow {
  id:string
  run_id:string
  heading:string
  first_day:string
  last_day:string
  began:string
  operator:string
  state:string
  profile:string
  previous?:string
  notes?:string
  decision?:string
  reviewed_by?:string
  reviewed_at?:string
  summary:Totals
}
export interface Measure {
  key:string
  label:string
  format:string
  tolerance?:number
  rate_bp?:number
}
export interface Page {
  id:string
  series:string
  book:Book
  kind:string
  heading:string
  basis:string
  premises:string
  opposing:string
  currency:Currency
  measured_at:string
  controls:{keys:Measure[];columns:Measure[];paired:string}
  n_source:number
  n_target:number
  n_compared:number
  n_agreed:number
  n_allowed:number
  n_missing:number
  n_added:number
  n_changed:number
  n_repeated:number
}
export interface Review extends IndexRow {
  sheets:Page[]
  next:{id:string;began:string;operator:string;state:string}[]
}
export interface Evidence {
  sheet:string
  position:number
  local_key:string
  reference:string
  situation:string
  branch_count:number
  center_count:number
  summary:string
  case_id?:string
}
export interface Origin { line:number; reference:string; stamp?:string }
export interface Comparison extends Evidence {
  source_record:Record<string,unknown>
  target_record:Record<string,unknown>
  source_trace:Origin[]
  target_trace:Origin[]
  changes:{
    key_name:string; title:string; format:string; source_value:unknown; center_value:unknown
    amount:number|null; allowance:number|null; accepted:number
  }[]
  columns:Measure[]
  sheet_name:string
}
export interface Details extends Page {
  distribution:{situation:string;entries:number;refs:number}[]
  columns:{key_name:string;title:string;format:string;entries:number;accepted:number;net:number;exposure:number;peak:number}[]
}
export interface Changes {
  previous:string
  comparison:string
  totals:Record<string,number>
  items:{status:string;kind:string;key:string;previous:Evidence&{heading:string}|null;current:Evidence&{heading:string}|null}[]
}
export interface TableOption {
  code:string
  title:string
  area:Book
  dimensions:string[]
  source:string
}
export interface Catalogue {profiles:Record<string,string[]>;items:TableOption[]}
export interface Policy {
  id:string
  title:string
  state:string
  created_by:string
  created_at:string
  decided_by?:string
  decided_at?:string
  start_date:string
  end_date?:string
  note?:string
  items:{kind:string;column_name:string;tolerance:number;rate_bp:number;reason?:string}[]
}
export interface Case {
  id:string
  series:string
  run_id:string
  department:Book
  classification:string
  title:string
  state:string
  responsible:string
  created_at:string
  due_date?:string
  closed_at?:string
  issuer:string
  recommendation?:string
  reason?:string
  remedy?:string
  previous?:string
  entries:number
}
export interface CaseFile extends Omit<Case,'entries'> {
  entries:(Evidence&{heading:string;book:string;kind:string})[]
  next:string[]
  history:{
    seq:number; action:string; operator:string; changed_at:string; note:string; reference?:string
    original_state?:string;current_state?:string;decision?:Record<string,unknown>
  }[]
  overdue:boolean
  attachments:{position:number;type:string;source:string;title:string;supplied_by:string;added_at:string}[]
}
export interface Check {
  count:number
  unresolved:number
  comparison:string
  items:{kind:string; key:string; before:string; after:string; settled:boolean; prior:Comparison; current?:Comparison}[]
}
export interface Performance {
  department:Book
  responsible:string
  received:number
  waiting:number
  processing:number
  checked:number
  accepted:number
  finished:number
  late:number
}
export interface ActionSummary {series:string; items:Performance[]; totals:Performance}
export const states:Glossary={
  open:['待复阅','blue'], confirmed:['确认','green'], follow:['跟踪','orange'], returned:['退回','red']
}
export const compared:Glossary={
  match:['相符','green'], accepted:['容许尾差','teal'], different:['有差额','orange'],
  left:['仅左表','purple'], right:['仅右表','blue'], repeated:['重号','red'],
}
export const sheets:Record<string,string>={
  morning:'晨会快核',closing:'当班结账',merchandise:'库存核对',customers:'会员权益',all:'全部账册',
}
export const motion:Glossary={
  pending:['仍有差异','orange'], settled:['已消差','green'], omitted:['未复查',''], new:['本次新增','blue']
}
export const caseStates:Glossary={
  new:['待接办','blue'],working:['经办中','teal'], returned:['退回','orange'], answered:['已答复','blue'],
  checked:['已复查','teal'],closed:['已办结','green'],accepted:['照录',''],
}
export const transition:Record<string,string>={
  working:'开始办理', returned:'退回', answered:'提交答复', checked:'复查', closed:'办结', accepted:'照录',
}
export const stepNames:Record<string,string>={
  file:'新办',include:'增加项目',attach:'提交附件',assign:'转办',collect:'取证',supplement:'补交',
  split:'拆单',combine:'合并办结',absorb:'纳入本单',state:'变更进度',
}
export function countOpen(sheet:Page) {
  return sheet.n_missing+sheet.n_added+sheet.n_changed+sheet.n_repeated
}
export function refOf(item:Evidence) {
  return {sheet:item.sheet,position:item.position}
}
export function identity(item:Evidence) {
  return item.sheet+'/'+item.position
}
