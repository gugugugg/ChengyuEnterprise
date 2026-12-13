import type { Glossary } from './labels'
import type { Slot } from './commerce'
import { depotId,operator } from './station'

export const batchStates:Glossary={
  planned:['待下发','orange'],released:['待领单','blue'],active:['作业中','teal'],closed:['已结批','green'],cancelled:['已撤销',''],
}
export const taskStates:Glossary={new:['未下发',''],ready:['待领单','blue'],picking:['拣货中','purple'],finished:['已交接','green']}
export const orderStates:Glossary={
  open:['待分货',''],checking:['分货复核','orange'],ready:['待出库','blue'],sent:['已移交','green'],dropped:['已剔除',''],
}
export const toteStates:Glossary={open:['装箱中','orange'],sealed:['已封签','teal'],sent:['已发运','green']}
export const transports:Record<string,string>={delivery:'送货上门',pickup:'门店自提',mixed:'混合'}
export const algorithms:Record<string,string>={fefo:'先到期先出',fifo:'先进先出'}

export function warehouseSite(store:string) {
  return {store_id:store,warehouse_id:depotId.value}
}
export function waveAction(store:string) {
  return {...warehouseSite(store),operator:operator.value}
}
export interface Candidate {
  id:string
  delivery:string
  channel:string
  weight_grams:number
  recipient:string
  created_at:string
  address:string
  detail_count:number
  zones:string[]
  slot?:Slot
}
export interface Suggestion {
  groups:{ids:string[];grams:number;lines:number;delivery:string}[]
  rejected:{id:string;reason:string}[]
}
export interface PlanLine {
  order_id:string
  position:number
  storage:string
  section:string
  bin:string
  route:number
  sku:string
  name:string
  unit:string
  batch:string
  expires:string|null
  lot:string
  quantity:number
  mass:number
  memo:string
}
export interface Distribution {
  stops:{route:number;section:string;bin:string;sku:string;batch:string;total:number;targets:{ref:string;qty:number}[]}[]
  eligible:number
  missing:{sku:string;name:string}[]
  lines:PlanLine[]
  sections:string[]
  grams:number
  complete:boolean
}
export interface Wave {
  id:string
  owner:string
  store_id:string
  warehouse_id:string
  label:string
  destination:string
  due:string|null
  mode:string
  state:string
  created_at:string
  released_at:string|null
  finished_at:string|null
  note:string|null
  capacity:number
}
export interface WaveSummary extends Wave {
  orders:number
  pending:number
}
export interface WaveOrder {
  order_id:string
  delivery:string
  lane:string
  recipient:string
  address:string
  state:string
  priority:number
  gross_grams:number
  starts:string|null
  ends:string|null
  remarks:string|null
  checked_by:string|null
  released:string|null
}
export interface Counters {
  bins:number
  orders:number
  grams:number
  lines:number
  units:number
  picked:number
  sorted:number
  remaining:number
  to_sort:number
}
export interface Assignment extends PlanLine {
  id:string
  picked:number
  sorted:number
  owner:string|null
  weighted:boolean|number
  barcode:string
  lane:string
  handover:string
  pending:number
  to_sort:number
}
export interface Task {
  section:string
  badge:string|null
  operator:string|null
  started:string|null
  finished:string|null
  status:string
  summary:Counters
}
export interface Shortage {
  id:string
  assignment:string
  order_id:string
  sku:string
  bin:string
  state:string
  missing:number
  reason:string
  requester:string
  handling:string|null
  note:string|null
}
export interface Alternate extends Shortage {
  alternatives:{id:string;bin:string;batch:string;expires:string;usable:number}[]
}
export interface Tote {
  id:string
  order_id:string
  label:string
  storage:string
  max_grams:number
  tare:number
  state:string
  scan_code:string|null
  weight:number|null
  checker:string|null
  output:string|null
}
export interface ToteDetail extends Tote {
  net_grams:number
  expected:number
  free:number
  contents:{assignment:string;sku:string;name:string;bin:string;batch:string;quantity:number;mass:number;unit:string}[]
}
export interface Batch extends Wave {
  orders:WaveOrder[]
  lines:Assignment[]
  summary:Counters
  tasks:Task[]
  shortages:Shortage[]
  totes:Tote[]
}
