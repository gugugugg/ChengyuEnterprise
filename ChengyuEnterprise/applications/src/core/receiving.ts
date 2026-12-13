import { computed, toValue, type MaybeRefOrGetter } from 'vue'
import { get, post, type Query } from './rpc'
import { depotId,depotStore,operator,workstation } from './station'
import type { Glossary } from './labels'
import { numeric,qty,type Currency } from './format'
import { printSheets } from './paper'

export const stages:Glossary={
  pending:['待排期','orange'],booked:['待入场','blue'],waiting:['候卸','purple'],active:['卸车中','teal'],
  verified:['验收完成','green'],cleared:['已离场',''],void:['已取消',''],absent:['失约','red'],
}
export const areas:Record<string,string>={
  ambient:'常温',chilled:'冷藏',cool:'蔬果',frozen:'冷冻',mixed:'混合',
}
export const actions:Record<string,string>={
  ...Object.fromEntries(Object.entries(stages).map(([k,v])=>[k,v[0]])),
  rescheduled:'改约',check:'验货',held:'已预留',placed:'已上架',release:'释放货位',reserve:'预排库位',released:'已释放',
}
export const chargeStates:Glossary={pending:['待对账','orange'],confirmed:['已对账','green']}
export const routable=['pending','booked','waiting','active']
export function dockQuery(extra:Query={}) {
  return {store_id:depotStore.value.id,warehouse_id:depotId.value,...extra}
}
export function dockScope(extra:MaybeRefOrGetter<Query>={}) {
  return computed(()=>dockQuery(toValue(extra)))
}
export function ask<T>(path:string,filter:Query={}) {
  return get<T>('inbound/'+path,dockQuery(filter))
}
export function postDock<T>(path:string,data:object={}) {
  return post<T>('inbound/'+path,{...dockQuery(),operator:operator.value,...data})
}
export function change<T=Visit>(key:string,action:string,data:object={}) {
  return postDock<T>('visits/'+key+'/'+action,data)
}
export function way(view='dock') {
  return '/'+workstation.role+'/'+view
}
export function clock(minutes?:number){
  if(minutes==null)return '—'
  const digits=(n:number)=>String(n).padStart(2,'0')
  return digits(Math.floor(minutes/60))+':'+digits(minutes%60)
}
export const cube=(v:number)=>numeric(v/1e9)
export const kilograms=(g:number)=>numeric(g/1000)
export const percent=(n?:number)=>n==null?'—':numeric(n/100)+'%'

export interface Slot {
  code:string; name:string; area:string
  trailer_max:number; opens:number; closes:number; cleanup:number
  lift:number; crew:string; status:string
}
export interface Lane extends Slot {
  utilization_bp:number
  used:number
  open_minutes:number
  longest:number
  arrivals:Card[]
  closures:{ref:string;start:number;end:number;reason:string}[]
  gaps:{start:string;end:string;minutes:number}[]
  overlaps:{first:string;second:string;minutes:number}[]
}
export interface Diary {
  date:string
  total:number
  lanes:Lane[]
  stages:Record<string,number>
  overlaps:number
  pending:Card[]
}
export interface Plan {
  calendar:{
    ref:string;bay:string;start:number;finish:number;release:number;waiting:number;
    sender:string;waybill:string;plate:string;arrival:string;departure:string
  }[]
  backlog:string[]
  waiting:Card[]
  waiting_minutes:number
  count:number
  date:string
}
export interface Card {
  id:string
  warehouse_id:string
  day:string
  area:string
  supplier:string
  sender:string
  carrier:string
  trailer:number
  plate:string
  driver:string
  waybill:string
  from:string
  to:string
  earliest:number
  latest:number
  duration:number
  lift:number
  urgency:number
  bay:string
  appointment:number
  planned_end:number
  release_at:number
  stage:string
  gate_in:string
  work_start:string
  work_finish:string
  gate_out:string
  handling_fee:number
  agent:string
  created:string
  notes:string
  count:number
  quantity_milli:number
  arrival:string
  finish:string
  release:string
}
export interface Load {
  sequence:number
  purchase:string
  position:number
  sku:string
  quantity:number
  batch:string
  manufactured:string
  expiry:string
  inspection:number
  accepted_milli:number|null
  rejected_milli:number|null
  water:number
  temperature:number|null
  grade:string
  memo:string
  receipt:string
  name:string
  category:string
  unit:string
  weighted:number
  sale_pack:number
  shelf_days:number
  cost:number
  expected:string
  outstanding_milli:number
}
export interface Visit extends Card {
  lines:Load[]
  history:{seq:number;stage:string;operator:string;stamp:string;reason:string;changes:Record<string,unknown>}[]
  locations:Move[]
  charges:(Invoice&{fee:string})[]
  pieces:number
  notes_issued?:string[]
}
export interface Carton {
  sku:string; name:string; family:string; area:string
  gross:number; length:number; width:number; height:number; per_case:number
  max_stack:number; above_max:number; upright:number; rotate:number
  dedicated:number; pick_face:number; temp_low:number; temp_high:number
  updated:string; operator:string
}
export interface Board {
  layout:{axis:string;runs:number;across:number;length:number;width:number;height:number}[]
  layers:number; per_layer:number; capacity:number; loaded:number
  used_layers:number; unfilled_last_layer:number; unused_mm2:number; weight:number
}
export interface Packing {
  sku:string
  name:string
  cartons:number
  last_milli:number
  area:string
  per_case:number
  volume:number
  fit:boolean
  pallets:number
  full_pallets:number
  full:Board
  last:Board|null
  freight_weight:number
  gross_per_full:number
}
export interface Pallets {
  rows:(Packing&{line:number;batch:string})[]
  totals:{volume:number;cartons:number;boards:number;gross:number;unplanned:number}
}
export interface Position {
  code:string; depth:number; width:number; height:number; max_load:number
  route:number; fixed:string; allowed:string[]; low:number; high:number; block_mixing:number
}
export interface Move {
  line:number
  piece:number
  sku:string
  batch:string
  bay:string
  cartons:number
  qty_milli:number
  weight:number
  volume:number
  status:string
  route:number
}
export interface Proposal {
  moves:Move[]
  unplaced:{line:number;sku:string;name:string;qty_milli:number;cartons:number;conditions:Record<string,number>}[]
  quantity_milli:number
}
export interface Route {
  visit:string
  dock:string
  day:string
  route:{bay:string;area:string;tasks:(Move&{name:string;unit:string;purchase:string;inspection:number;expiry:string})[]}[]
  bins:number
  tasks:number
  quantity_milli:number
}
export interface Bin {
  area:string; code:string; route:number; status:string
  load:number; weight_left:number; volume:number; space_left:number; used_bp:number
  items:number; batches:number; committed:number; fixed:string
}
export interface Capacity {
  areas:{
    area:string;bins:number;open:number;capacity:number;space_left:number;weight_left:number;committed:number;occupied:number
  }[]
  items:Bin[]
  total:number
}
export interface Fee {
  on_site:{waiting:number;handling:number;clearance:number;minutes:number;early:number;late:number}
  cartons:number; quantity_milli:number; rejected_milli:number; excess:number; steps:number
  entry:number; handling:number; waiting:number; cooling:number; total:number; currency:Currency
}
export interface Invoice {
  id:string
  visit:string
  carrier:string
  day:string
  currency:Currency
  amount:number
  created:string
  status:string
  reference:string
}
export interface Charge extends Invoice {
  bay:string; plate:string; waybill:string; driver:string; sender:string
  gate_in:string; gate_out:string; expense:string; progress:string
}
export interface Statement {
  currency:Currency
  rows:{carrier:string;amount:number;visits:number;unconfirmed?:number;due?:number;filed?:number}[]
  items:Charge[]
}
export interface Turn {
  group:string
  bookings:number
  arrivals?:number
  scheduled_milli:number
  accepted_milli:number
  refused_milli:number
  cost:number
  receipts:number
  vehicles:number
  late_arrivals:number
  late_minutes:number
  waiting_average:number
  p90_wait:number
  turn_average:number
  unload_average:number
  on_time_bp:number
  present_bp:number
  units_per_hour:number
  cost_per_arrival:number
}
export function printRoute(doc:Route) {
  printSheets({
    title:'收货上架交接单',
    meta:[doc.visit+'　'+doc.day+'　月台 '+doc.dock,doc.bins+' 个货位　'+doc.tasks+' 项'],
    columns:['拣选顺序','货位','货号','品名','批次','数量','箱数','毛重 kg','到期日','检验'],
    rows:doc.route.flatMap(l=>l.tasks.map(r=>[
      r.route,l.bay,r.sku,r.name,r.batch,qty(r.qty_milli)+' '+r.unit,r.cartons,kilograms(r.weight),
      r.expiry,r.inspection?'待检':'',
    ])),
    after:['收货员　　　　　　　　　　　　上架员　　　　　　　　　　　　质管员'],
  })
}
