import type { Glossary } from './labels'
import { read } from './district'
import { saveBlob } from './export'
import { showError } from './notices'

export const identities:Glossary={
  matched:['已匹配','teal'],manual:['已认领','blue'],repeat:['已有记录',''],
  unknown:['待查','orange'],posted:['已签入','green'],draft:['待签收','orange'],
  returned:['已退回','red'],signed:['已签收','teal'],
}
export const rosterStates:Glossary={
  historical:['已归档',''],draft:['草拟',''],submitted:['待审批','orange'],published:['已发布','teal'],
  archived:['已归档',''],cancelled:['已撤销',''],assigned:['已安排','green'],unfilled:['待补','orange'],
  prepared:['待签','orange'],returned:['退回','red'],void:['作废',''],confirmed:['已签','green'],
}
export const payrollStates:Glossary={
  draft:['试算','orange'],signed:['已签','teal'],posted:['已入账','green'],cancelled:['已撤销',''],
}
export const eventNames:Record<string,string>={
  in:'到岗',out:'离岗',pause:'休息',resume:'返岗',briefing:'班会',return:'散会',
}
export const modes:Record<string,string>={cartridge:'抄盘',serial:'串口',file:'外来盘'}
export const dates:Record<string,string>={today:'当日',week:'本周',month:'本月'}
export function duration(n:number){
  if(!n)return '0 分钟'
  const t=Math.abs(n)
  const min=t%60
  const hours=Math.floor(t/60)
  return (n<0?'−':'')+[hours?hours+' 小时':'',min?min+' 分钟':''].filter(Boolean).join(' ')
}
export async function downloadList(path:string) {
  try{
    const result=await read<{name:string;text:string}>(path)
    saveBlob(result.name,new Blob(['\ufeff',result.text],{type:'text/csv;charset=utf-8'}))
  }catch(e){showError(e)}
}

export interface Worker {
  code:string; name:string; role:string; store_id:string; area:string; since:string
  job_grade:string; hourly:number; active:number; kind:string; progress:string; till_name?:string
}
export interface Badge {
  id:string; staff:string; badge:string; name:string; role:string; base:string
  issued:string; valid_from:string; through?:string; retired?:string; operator:string; note?:string
}
export interface Reader {
  code:string; name:string; revision:number; model:string; adjustment:number; enabled:number
  speed:number; rows_per_page:number; reel:number; number:number; capacity:number
  marks:number; pending:number; badges:number; first?:string; last?:string; last_read?:string
}
export interface Desk { items:Reader[]; models:Record<number,string>; pending:number; online:number }
export interface ReaderBook extends Reader {
  books:{reel:number; first:number; last:number; marks:number; copied:number; opened:string; finished:string}[]
  copies:{id:string; subject:string; state:string; opened:string; events:number; pages:number}[]
}
export interface Mark {
  device:string; reel:number; seq:number; badge:string; event:string; wall:string; saved:string; copy?:string
}
export interface Collection {
  id:string; origin:string; day:string; opened:string; operator:string; state:string; subject:string; memo?:string
  detailed:number; consoles:number; presented:number; total:number; repeats:number; matched:number
  unassigned:number; posted:number; signature?:string; signed?:string
}
export interface Spool {
  device:string; revision:number; pages:number; scanned:number; events:number; repeated:number
  bytes?:number; source?:string; summary:{page:number; bytes:number; count:number; first:string; last:string}[]
}
export interface TimeEntry {
  line:number; device:string; page:number; badge:string; token:string; event:string
  wall:string; local:string; staff?:string; name?:string; duty?:string; record?:string
  state:string; approved_by?:string; explanation?:string
}
export interface Bundle extends Collection {
  spools:Spool[]; items:TimeEntry[]
  log:{id:number; line?:number; stamp:string; operator:string; kind:string; detail:string}[]
}
export interface CrossCheck {
  missing:{device:string; token:string; badge:string; wall:string}[]
  corrections:{device:string; token:string; applied:number; current:number}[]
  wrong:{device:string; token:string; record:string; fields:string[]}[]
  aligned:number; total:number
}

export interface Pattern {
  code:string; name:string; area:string; role:string; starts:string; ends:string
  rest:{start:string; minutes:number; paid:boolean}[]; skills:string[]
}
export interface Schedule {
  id:string; name:string; begins:string; ends:string; revision:number; method:string; clerk:string
  created:string; submitted?:string; approver?:string; approved?:string; target?:number
  source:string; stage:string; duties:number; note?:string
}
export interface Duty {
  id:string; plan:string; day:string; pattern:string; title:string; area:string; role:string
  staff?:string; staff_name?:string; starts:string; ends:string; minutes:number; paid:number
  locked:number; allowance:number; state:string; note?:string; skills:string[]
}
export interface Availability {
  staff:string; name:string; grade:string; home:string; hourly:number; cost:number; week_minutes:number
  target_week:number; day_minutes:number; ok:boolean; messages:string[]
}
export interface Count {
  day:string; shifts:number; minutes:number; filled:number; open:number; paid:number; cost:number
}
export interface Plan extends Omit<Schedule,'duties'> {
  duties:Duty[]; days:Count[]
  summary:Count & {employees:number;coverage_bp:number}
}
export interface Audit {vacancies:unknown[];exceptions:unknown[];total:number;over_budget:boolean}
export interface Clock {
  id:string; staff:string; event:string; at:string; local:string; channel:string; duty?:string
  name?:string; effective:number; token?:string; correction_of?:string; reason?:string
}
export interface ClockSheet {
  duty:string; day:string; name:string; staff:string; planned:number; actual:number; service:number
  late:number; early:number; on_site:number; rest:number; paid_break:number; overtime:number; missing:number
  start?:string; finish?:string; events:Clock[]; exceptions:{id?:string; issue:string}[]
}
export interface Attendance { rows:ClockSheet[]; totals:ClockSheet; employees:number; exceptions:number }
export interface Timecard {
  id:string; staff:string; name:string; duty_id:string; duty:string; start:string; finish:string
  scheduled:string; pay_minutes:number; planned:number; actual:number; rest:number; business_date:string
  role:string; state:string; sheet?:string; clock_entries:string[]; clock?:ClockSheet; changed?:boolean
  overtime:number; adjustment:number; carry:number; late:number; early:number; reason:string
  confirmed_by?:string; confirmed?:string
}
export interface Payroll {
  id:string; starts:string; ends:string; title:string; prepared:string; creator:string; state:string
  approver?:string; confirmed?:string; amount:number; posted?:string; expense?:string
}
export interface WageRow {
  staff:string; name:string; role:string; workdays:number; minutes:number; basic:number; premium:number
  allowances:number; commission:number; amendments:number; total:number; overtime:number
  details:{card:string;date:string;duty:string;starts:string;ends:string;hourly:number;minutes:number;total:number}[]
}
export interface Wage extends Payroll {
  rows:WageRow[]; changes:{id:string;staff:string;amount:number;reason:string;clerk:string;created:string}[]
  headcount:number
}
