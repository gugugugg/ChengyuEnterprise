import { amountStep, fromMinor, milli, quantityInput, toMinor, type Currency } from './format'
import type { Glossary } from './labels'
import { reportNumber } from './reports'

export const stages:Glossary={
  draft:['拟案',''], submitted:['待批','orange'], approved:['已下达','teal'],
  replaced:['已改版','purple'], closed:['已结案','blue'], withdrawn:['已撤回','red'],
}
export const replies:Glossary={
  open:['待反馈','orange'], answered:['已反馈','blue'], closed:['已结案','teal'],
}
export const groups={
  store:'门店',item:'目标行',department:'品类',metric:'指标',day:'营业日',
  week:'周',weekday:'星期',month:'月',
}
export interface Options {
  metrics:Record<string,string>
  methods:Record<string,string>
  stages:Record<string,string>
}

export function amount(text:string,key:string,unit:Currency){
  if(key==='quantity')return milli(text)
  if(key==='tickets')return Number(text)
  return toMinor(text,unit)
}
export function display(n:number,key:string,unit:Currency){
  if(key==='quantity')return quantityInput(n)
  if(key==='tickets')return String(n)
  return fromMinor(n,unit)
}
export function step(key:string,unit:Currency){
  if(key==='quantity')return 0.001
  if(key==='tickets')return 1
  return amountStep(unit)
}
export function unitName(key:string,unit:Currency){
  if(key==='quantity')return '基本单位'
  if(key==='tickets')return '笔'
  return unit
}
export type Values=Record<string,number>
export interface Header {
  id:string
  name:string
  title:string
  starts:string
  ends:string
  author:string
  currency:Currency
  targets:Values
  version:number
  stage:string
  source:string|null
  created:string
  approver:string|null
  confirmed:string|null
  supersedes:string|null
  discussion:string|null
}
export interface Candidate extends Header {
  stores:string[]
}
export interface Component {
  ref:string
  metric:string
  department:string
  amount:number
  remarks:string
  method:string
  stores:string[]
  since:string
  through:string
  factor:Values
  fixed:{store:string;day:string;amount:number}[]
}
export interface Daily {
  store:string
  day:string
  weekday:number
  trading:boolean
  opens:string
  closes:string
  minutes:number
  weight:number
  changes:string[]
  history:number|null
  ref:string
  metric:string
  department:string
  manager:string
  fixed:boolean
  basis:number
  amount:number
  profile:number[]
  memo:string|null
  original:number
}
export interface Allocation {
  currency:Currency
  branches:string[]
  targets:Values
  allocated:Values
  stores:({store:string}&Values)[]
  daily:({day:string}&Values)[]
}
export interface Forecast extends Allocation {
  since:string
  through:string
  lines:Daily[]
  items:Component[]
  basis_days:number
  negative:string[]
  review:{ref:string;store:string;day:string;reason:string}[]
}
export interface Plan extends Header,Allocation {
  terms:{items:Component[];basis_days:number;review:{ref:string;store:string;day:string;reason:string}[]}
  items:Daily[]
  total:number
  manual:number
  unplaced:{ref:string;metric:string;amount:number;assigned:number;unplaced:number}[]
}
export interface Check {
  current:boolean
  calendar:{
    ref:string
    day:string
    store:string
    fields:Record<string,{original:unknown;current:unknown}>
    reasons:string[]
  }[]
  head_office:{ref:string;delta:number;central:number;applied:number}[]
}
export interface Change {
  ref:string
  store:string
  day:string
  metric:string
  department:string
  before:number
  after:number
  increase:number
  change_bp:number|null
  fixed:boolean
  was_fixed:boolean
}
export interface Score {
  value:string
  metric:string
  title:string
  planned:number
  expected:number
  posted:number
  delta:number
  ahead:number
  behind:number
  stores:number
  days:number
  achievement_bp:number|null
  pace_bp:number|null
  remaining:number
}
export interface Grouping {
  as_of:string
  rows:Score[]
  totals:Score[]
}
export interface Pace {
  at:string
  series:{
    metric:string
    points:{
      day:string
      planned:number
      posted:number
      expected:number
      cumulative:Values
      pace_bp:number|null
    }[]
  }[]
}
export interface Goal {
  ref:string
  store:string
  metric:string
  department:string
  applied:number
  planned:number
  posted:number
  pending:number
  minutes:number
  elapsed:number
  days_left:number
  work_days:number
  delta:number
  remaining:number
  achievement_bp:number|null
  pace_bp:number|null
  elapsed_bp:number|null
  projected:number|null
  needed_daily:number|null
  gap:number|null
}
export interface Progress {
  at:string
  targets:Goal[]
  stores:Goal[]
  slow:Goal[]
  items:DayScore[]
  total:number
}
export interface DayScore {
  ref:string
  store:string
  day:string
  metric:string
  department:string
  planned:number
  progress_bp:number
  expected:number
  posted:number
  delta:number
}
export interface Receipt {
  id:string
  at:string
  day:string
  shift:string
  operator:string
  source:string
  member:string|null
  net:number
  margin:number
  contribution:number
  items:number
  detail:{
    sku:string
    name:string
    action:string
    quantity:number
    sales:number
    discount:number
    net:number
    margin:number
    tax:number
    category:string
    unit:string
    original:string|null
    unit_price:number
  }[]
}
export interface TicketRun {
  metric:string
  posted:number
  total:number
  items:Receipt[]
}
export interface Assignment {
  task:string
  assignee:string
  due:string
  goal:number|null
  note:string|null
  result:string|null
  checked:boolean
  updated?:string
  by?:string
}
export interface Coaching {
  id:string
  target:string
  created:string
  store:string
  department:string
  day:string
  type:string
  item:string
  summary:Goal
  actions:Assignment[]
  owner:string
  due:string
  state:string
  response:string|null
}
export interface Response extends Coaching {
  late:boolean
  current:Goal
  change:Record<string,Compare>
}
export interface Compare {
  current:number
  previous:number
  planned:number
  variance:number
  shortfall:number
  achievement_bp:number|null
  growth_bp:number|null
}
export interface Paired extends Compare {
  store:string
  name:string
  region:string
  common_days:number
  pairs:(Compare&{current_day:string;old_day:string;shared:boolean})[]
}
export interface LikePeriod {
  current:{from:string;to:string}
  previous:{from:string;to:string}
  currency:Currency
  metric:string
  stores:Paired[]
  total:Compare
  excluded:{store:string;reason:string}[]
}
export function targetText(plan:Header,labels:Record<string,string>){
  return Object.entries(plan.targets).map(([key,n])=>labels[key]+' '+reportNumber(n,key,plan.currency)).join('　')
}
