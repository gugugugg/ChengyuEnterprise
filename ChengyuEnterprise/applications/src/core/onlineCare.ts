import type { Glossary } from './labels'
import type { Currency } from './format'
import type { Charge,RefundDetail } from './trade'

export const stages:Glossary={
  new:['待受理','orange'],working:['跟进中','blue'],approved:['已同意','teal'],shipping:['回程中','purple'],
  inspected:['待退款','orange'],credited:['已退款','green'],declined:['未通过','red'],withdrawn:['已撤销',''],
}
export const modes:Record<string,string>={counter:'门店退回',pickup:'上门取件',parcel:'寄回'}
export const reverseStages:Glossary={booked:['待揽件','blue'],shipping:['运输中','teal'],received:['已签收','green']}
export const progress:Record<string,string>={
  open:'提出申请',assign:'指派客服',message:'联系顾客',approve:'同意退回',close:'终止受理',reopen:'重开',
  arrange:'安排回程',pickup:'交给揽件员',inspect:'收货验收',settle:'原路退款',
}
export interface AvailableLine {
  position:number
  sku:string
  name:string
  unit:string
  qty_milli:number
  returned_milli:number
  net:number
  refunded:number
  outstanding:number
  available:number
}
export interface Available {
  remaining:number
  items:AvailableLine[]
}
export interface Request {
  id:string
  store_id:string
  order_id:string
  member_id:string|null
  mode:string
  reason:string
  owner:string|null
  phone:string
  address:string
  state:string
  currency:Currency
  requested:number
  authorised:number
  settled:number
  issued:string
  expires:string
  changed:string
  completed:string|null
  disposition:string
  decision:string|null
  counter_ref:string|null
}
export interface RequestItem {
  position:number
  sold_position:number
  sku:string
  name:string
  unit:string
  qty_milli:number
  accepted_milli:number
  amount:number
  approved_amount:number
  paid:number
  tax:number
  warehouse_id:string
  disposition:string
  quality_note:string|null
}
export interface ReturnPackage {
  id:string
  tracking:string
  carrier:string
  appointment:string|null
  customer:string
  phone:string
  pickup_address:string
  cartons:number
  fee:number
  who_pays:string
  state:string
}
export interface RequestDetail extends Request {
  lines:RequestItem[]
  events:{seq:number;action:string;happened:string;operator:string;content:string}[]
  collection:ReturnPackage[]
}
export interface Credit {
  id:string
  authorised:number
  total:number
  variance:number
  methods:Charge[]
}
export interface Result {
  note:RefundDetail
  counter_total:number
  central_total:number
  channel_total:number
  credited:number
  reconciliation:boolean
}
