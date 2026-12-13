import type { Currency } from './format'
import type { Glossary } from './labels'

export const noteStates:Glossary={
  ready:['待配车','blue'],held:['暂缓','orange'],scheduled:['已排车','teal'],transit:['配送中','teal'],
  received:['已签收','green'],exception:['异常','red'],waiting:['待安排','blue'],
}
export const runStates:Glossary={
  scheduled:['待装车','blue'],loading:['装车中','orange'],transit:['已出发','teal'],
  returned:['已归队','green'],cancelled:['已撤销',''],
}
export const stopStates:Glossary={
  scheduled:['已计划',''],transit:['前往中','blue'],visiting:['已到达','teal'],partial:['部分签收','orange'],
  delivered:['已送达','green'],exception:['已报异常','red'],
}
export const loadStates:Glossary={
  yard:['场内',''],loaded:['已装车','teal'],received:['已签收','green'],return:['退回','orange'],
}
export const objectives:Record<string,string>={arrival:'优先准时送达',distance:'优先最短路程',priority:'优先高等级订单'}

export interface Area {
  id:string
  title:string
  point:string
  east:number
  north:number
  hub_km:number
  open_at:string
  close_at:string
  dwell:number
  restricted:string
}
export interface Note {
  id:string
  origin:string
  order_id:string
  tracking:string
  warehouse_id:string
  route_id:string|null
  recipient:string
  receiver_phone:string
  address:string
  weight_grams:number
  fee:number
  currency:Currency
  status:string
  area:string|null
  east:number
  north:number
  opens:string
  shuts:string
  service_minutes:number
  cold:number
  frozen:number
  crates:number
  priority:number
  contactless:number
  remark:string
  promised:string
  area_name:string|null
  point:string|null
}
export interface NoteInfo extends Note {
  visits:{id:string;status:string;round_id:string;planned_in:string;completed_at:string|null}[]
  proofs:{id:string;customer:string;recipient:string;relation:string;crates:number;occurred:string}[]
}
export interface Driver {
  id:string
  station:string
  name:string
  mobile:string
  start_at:string
  end_at:string
  maximum_stops:number
  status:string
  vehicle:string
  plate:string
  kind:string
}
export interface Van {
  id:string
  plate:string
  kind:string
  capacity_grams:number
  cold_grams:number
  frozen_grams:number
  boxes:number
  distance_km:number
  mileage:number
  state:string
}
export interface Itinerary {
  day:string
  start_at:string
  planned_end:string
  schedule_minutes:number
  planned_meters:number
  late_minutes:number
  load_grams:number
  cold_grams:number
  frozen_grams:number
  crates:number
  drops:number
  objective:string
  driver_name:string
  plate:string
  driver:string
  van:string
}
export interface Waypoint {
  position:number
  note:string
  tracking:string
  address:string
  customer:string
  phone:string
  east:number
  north:number
  leg_meters:number
  drive_minutes:number
  planned_in:string
  planned_out:string
  late_minutes:number
  load_order:number
  weight_grams:number
  crates:number
}
export interface Preview extends Itinerary {
  stops:Waypoint[]
  conflicts:{field:string;label?:string;note?:string}[]
  overtime:number
}
export interface Route extends Itinerary {
  id:string
  store_id:string
  name:string
  manifest:string
  actual_meters:number|null
  started:string|null
  finished:string|null
  state:string
  dispatcher:string
  delivered:number
  carrier_name:string
}
export interface Station extends Waypoint {
  id:string
  order_id:string
  status:string
  visited_at:string|null
  completed_at:string|null
  received_by:string|null
  contactless:number
  opens:string
  shuts:string
  problem:string|null
}
export interface Carton {
  id:string
  stop_id:string
  grams:number
  class:string
  seal:string|null
  sequence_label:string
  position:number
  load_order:number
  load_state:string
  address:string
}
export interface RouteInfo extends Route {
  stops:Station[]
  boxes:Carton[]
  issues:number
  loaded:number
  mobile:string
}
