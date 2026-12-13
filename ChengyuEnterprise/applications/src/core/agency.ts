import { amountStep, fromMinor, toMinor, type Currency } from './format'
import type { Glossary } from './labels'
import type { Book, Stage } from './district'

export type Policy='central' | 'compare' | 'branch' | 'suspend'
export type MandateState='draft' | 'signed' | 'suspended' | 'withdrawn' | 'cancelled'

export const mandateStates:Glossary={
  draft:['待签发','orange'], signed:['已签发','green'], suspended:['暂停','orange'],
  withdrawn:['已撤回',''], cancelled:['已取消',''],
}
export const routeNames:Glossary={
  central:['区域主办','teal'],branch:['门店办理',''],compare:['双栏试用','blue'],suspend:['暂交门店','orange'],
}
export const instructions:Record<MandateState,MandateState[]>={
  draft:['signed','cancelled'],signed:['suspended','withdrawn'],
  suspended:['signed','withdrawn'],withdrawn:[],cancelled:[],
}
export const decision:Record<MandateState,string>={
  draft:'拟稿',signed:'签发通知',suspended:'暂停办理',withdrawn:'撤回通知',cancelled:'取消拟稿',
}

export interface Chair {
  book:Book
  office:string
  clerk:string
  mode:Policy
  validity:number
  allowance:number
  accepts_remote:boolean
  scope_id:string
  notes?:string
}
export interface DraftChair extends Omit<Chair,'allowance'|'scope_id'> {
  limit:string
  active:boolean
  step:string|number
}
export function editChair(chair:Partial<Chair>&{book:Book},currency:Currency):DraftChair {
  return {
    book:chair.book,office:chair.office||'',clerk:chair.clerk||'',
    mode:chair.mode||'central',validity:chair.validity??3,
    limit:String(fromMinor(chair.allowance||0,currency)),step:amountStep(currency),
    active:true,accepts_remote:chair.accepts_remote??true,
  }
}
export function seatPayload(chair:DraftChair,currency:Currency) {
  return {
    book:chair.book,office:chair.office,clerk:chair.clerk,mode:chair.mode,
    allowance:toMinor(chair.limit,currency),validity:chair.validity,accepts_remote:chair.accepts_remote,
  }
}
export interface Authority {
  id:string
  home:string
  label:string
  run_id:string
  currency:Currency
  warehouse:string
  issuer:string
  contact?:string
  state:MandateState
  effective:string
  valid_until?:string
  comparison?:string
  started:string
  rule_note?:string
  review_note?:string
  reviewed_by?:string
  progress?:Stage
  seats?:number
  confirmed?:string
  checked_at?:string
}
export interface ReviewStep {
  seq:number
  acted:string
  operator:string
  action:string
  business?:Book
  before_state?:string
  after_state?:string
  notes?:string
}
export interface Notice extends Authority {
  items:Chair[]
  history:ReviewStep[]
  sales:{applications:number;settled:number;cash:number}
}
export interface Assignment {
  home:string
  name:string
  area:string
  book:Book
  on_date:string
  currency:Currency
  outlet:string
  mandate?:string
  clerk?:string
  setting?:Policy
  office?:string
  allowance?:number
  validity?:number
  coordinator?:string
  label?:string
  run_id?:string
  contact?:string
  comparison?:string
  effective?:string
  valid_until?:string
  stage?:Stage
  as_of?:string
  route:Policy
  remote:boolean
  basis:string
}
export interface Network {
  items:{
    store_id:string
    region:string
    name:string
    currency:Currency
    warehouse:string
    central:number
    parallel:number
    branch:number
    items:Record<Book,Assignment>
  }[]
  counts:Partial<Record<Policy,number>>
  branches:number
  date:string
}
