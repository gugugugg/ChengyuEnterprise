import { type Currency,fromMinor,qty,stamp,money } from './format'
import { type Product } from './catalog'
import { type PricedItem,type Charge,type QuoteHead } from './trade'
import { type Glossary } from './labels'
import type { ColumnSpec } from './export'
import { operator,storeName,workstation } from './station'
import { printSheets } from './paper'

export const phases:Glossary={
  created:['待付款','orange'],paid:['待拣货','blue'],picking:['拣货中','purple'],
  shipped:['已出库','teal'],completed:['已交付','green'],cancelled:['已取消',''],
}
export const boxStates:Glossary={
  packed:['已装箱','purple'],waiting:['待自提','blue'],transit:['配送中','teal'],received:['已交付','green'],
}
export const collectStates:Glossary={waiting:['待提货','blue'],collected:['已领取','green']}
export const serviceModes:Record<string,string>={pickup:'门店自提',delivery:'送货上门'}
export const marketplaces:Record<string,string>={online:'网上商城',phone:'电话订货',mini:'小程序',partner:'合作平台',counter:'门店代客'}
export const sections:Record<string,string>={N:'常温',C:'冷藏',F:'冷冻',G:'易碎'}
export const replacement:Record<string,string>={contact:'联系顾客',replace:'可替换',cancel:'缺货取消'}
export const moves:Record<string,string>={
  create:'下单',pay:'收款',pick:'拣货装箱',ship:'出库',complete:'交付',
  cancel:'取消',move:'变更自提点',address:'修改联系方式',repack:'重新装箱',reschedule:'改约',
}
export const channelNames:Record<string,string>={wallet:'移动支付',card:'银行卡',gift:'购物卡',cash:'现金',balance:'会员储值'}

export function command(id:string) {
  return {store_id:id,operator:operator.value}
}
export function webPath() {
  return workstation.role==='pos'?'/pos/pickup':'/'+workstation.role+'/web'
}
export interface Item extends Product {
  currency:Currency
  available_milli:number
  storage:string
  unit_grams:number
  deliverable:boolean
}
interface Custom {
  storage:string
  substitute:string
  notes:string
}
export interface RequestLine extends Custom {
  product:Item
  qty_milli:number
}
export interface PlanItem extends PricedItem,Custom {
  warehouse_id:string
  available_milli:number
  weight_grams:number
}
export interface Plan extends QuoteHead {
  lines:PlanItem[]
  available:boolean
  shipping:number
  goods:number
  weight_grams:number
  tariff?:{fee:number;parts:{title:string;amount:number;units:number}[]}
}
export interface OrderItem extends PlanItem {
  packed_milli:number
  received_milli:number
  refunded:number
  reservation:string
}
export interface WebOrder extends QuoteHead {
  id:string
  revision:number
  store_id:string
  warehouse_id:string
  member_id:string|null
  channel:string
  external_id:string|null
  recipient:string
  phone:string
  delivery:'pickup'|'delivery'
  address:string|null
  postcode:string|null
  district:string|null
  location_code:string|null
  due_from:string|null
  due_to:string|null
  slot_id:string|null
  status:keyof typeof phases
  shipping:number
  captured:number
  refunded:number
  coupon:string|null
  weight_grams:number
  order_day:string
  created_at:string
  changed_at:string
  paid_at:string|null
  picked_at:string|null
  shipped_at:string|null
  completed_at:string|null
  cancelled_at:string|null
  deadline:string
  tracking:string|null
  carrier:string|null
  note:string|null
  operator:string
  contactless:boolean
  counter_ref:string
}
export interface OnlinePayment extends Charge {
  id:string
  order_id:string
  action:string
  state:string
  currency:Currency
  merchant:string
  created_at:string
  batch_id:string|null
  settled_at:string|null
  operator:string
}
export interface Pickup {
  order_id:string
  store_id:string
  point:string
  shelf:string|null
  owner:string
  notify_to:string
  available_at:string
  due_at:string
  collected_at:string|null
  collector:string|null
  status:string
  tracking:string
  net:number
  currency:Currency
}
export interface Slot {
  id:string
  store_id:string
  service:string
  day:string
  starts:string
  ends:string
  zone:string|null
  capacity:number
  booked:number
  in_route:number
  delivered:number
  remaining:number
  cutoff:string
  notes:string|null
  enabled:boolean
}
export interface Tariff {
  id:string
  store_id:string
  service:string
  name:string
  currency:Currency
  base_amount:number
  included_grams:number
  step_grams:number
  step_amount:number
  cold_amount:number
  free_at:number
  remote_bp:number
  chilled_free:boolean
  start_on:string
  end_on:string|null
  state:string
}
export interface Piece {
  position:number
  sku:string
  qty_milli:number
  weight_grams:number
}
export interface Parcel {
  id:string
  area:string
  contents:Piece[]
  weight_grams:number
  parcel_no:number
  status:string
  operator:string
  packed_at:string
  tracking:string|null
  seal:string|null
}
export interface PackingPlan {
  capacity_grams:number
  weight_grams:number
  parcels:{stencil:string;number:number;storage:string;weight_grams:number;items:Piece[]}[]
}
export interface OrderInfo extends WebOrder {
  lines:OrderItem[]
  payments:OnlinePayment[]
  events:{seq:number;action:string;operator:string;created_at:string;reason:string|null;status:string}[]
  parcels:Parcel[]
  receivable:number
  refundable:number
  slot?:Slot
  pickup?:Pickup
}
export interface OnlineCompare {
  consistent:boolean
  differences:{field:string;sku?:string;office:string|number;store:string|number}[]
  local_status:string
  central_status:string
  reservations:{
    id:string;warehouse_id:string;sku:string;qty_milli:number;used_milli:number;released_milli:number;status:string
  }[]
  invoice:string|null
}
export interface Backlog {
  date:string
  states:{status:string;entries:number;sales:number;paid:number;returns_total:number}[]
  expired:{id:string}[]
  to_pick:{id:string}[]
  to_ship:{id:string}[]
}

export function stateOf(item:WebOrder) {
  return item.status==='shipped'?(item.delivery==='pickup'?'待自提':'配送中'):phases[item.status][0]
}
export function nextStage(item:WebOrder) {
  switch (item.status) {
    case 'created':return {key:'pay',name:'确认收款'}
    case 'paid':return {key:'pick',name:'拣货装箱'}
    case 'picking':return {key:'ship',name:item.delivery==='pickup'?'转到自提点':'发货出库'}
    case 'shipped':return {key:'complete',name:item.delivery==='pickup'?'办理自提':'登记签收'}
    default:return undefined
  }
}
export function timeText(s:Slot) {
  return s.day+' '+s.starts.slice(0,5)+'–'+s.ends.slice(0,5)+(s.zone?' · '+s.zone:'')
}
export function slotText(s:Slot) {
  return timeText(s)+' · 余 '+s.remaining+' 单'
}

export const orderColumns:ColumnSpec<WebOrder>[]=[
  ['订单号',r=>r.id],['门店',r=>storeName(r.store_id)],['来源',r=>marketplaces[r.channel]||r.channel],
  ['外部单号',r=>r.external_id],['营业日',r=>r.order_day],['创建时间',r=>r.created_at],
  ['状态',r=>stateOf(r)],['履约方式',r=>serviceModes[r.delivery]],['收货人',r=>r.recipient],
  ['币种',r=>r.currency],['运费',r=>fromMinor(r.shipping,r.currency)],['应收',r=>fromMinor(r.net,r.currency)],
  ['已收',r=>fromMinor(r.captured,r.currency)],['已退',r=>fromMinor(r.refunded,r.currency)],
  ['运单号',r=>r.tracking],['提货点',r=>r.location_code],['交付时间',r=>r.completed_at],['经办人',r=>r.operator],
]
export function printOrder(r:OrderInfo) {
  printSheets({
    title:serviceModes[r.delivery]+'备货单',
    meta:[r.id+'　'+storeName(r.store_id)+'　'+stamp(r.created_at),
      r.recipient+'　'+r.phone+'　'+(r.address||r.location_code||''),
      (r.slot?timeText(r.slot):'')+'　'+(r.note||'')],
    columns:['货号','品名','数量','单位','温区','缺货处理','备注'],
    rows:r.lines.map(i=>[i.sku,i.name,qty(i.qty_milli),i.unit,sections[i.storage],replacement[i.substitute],i.notes]),
    after:['运费 '+money(r.shipping,r.currency)+'　应收 '+money(r.net,r.currency)+' '+r.currency,'备货 __________　复核 __________　签收 __________'],
  })
}
export function printParcel(r:OrderInfo,list:Parcel[]) {
  printSheets(...list.map(p=>({
    title:'分箱标签 '+p.parcel_no+'/'+r.parcels.length,
    compact:true,
    meta:[p.id,storeName(r.store_id)+'　'+p.area+'　'+qty(p.weight_grams)+' kg',
      r.recipient+'　'+r.phone,r.address||r.location_code||'到店自提',p.seal?'封签 '+p.seal:''],
    columns:['品名','数量'],
    rows:p.contents.map(c=>{
      const product=r.lines.find(i=>i.position===c.position)!
      return [product.name,qty(c.qty_milli)+product.unit]
    }),
    after:[p.tracking||r.counter_ref],
  })))
}
