import { post } from './rpc'
import { storeForm } from './catalog'
import type { Glossary } from './labels'

export const transferModes:Record<string,string> = {
  direct:'实时直连', batch:'批量交换', manual:'手动交换',
}
export const messageTypes:Record<string,string> = {
  sale:'销售小票',refund:'退货单',contact:'业务函件','tender-correction':'收款更正',
  shift:'班次',close:'日结',member:'会籍',redeem:'兑换',
}
export const exchangeStates:Glossary = {
  queued:['待回传','blue'],sent:['已送达','green'],pending:['待取回执','orange'],
  conflict:['待裁决','orange'],applied:['已采用','green'],resolved:['已裁决','teal'],
  failed:['未送达','red'],open:['待处理','orange'],closed:['已完成','green'],
  packed:['已封箱','blue'],received:['已签收','green'],complete:['已完成','green'],
  partial:['有未完成项','orange'],replied:['已复函','green'],delivered:['已收取','green'],
}
export const choices:Record<string,string> = {
  head_office:'总部价',local:'保留店价',custom:'重新定价',
}
export const adjustments:Record<string,string> = {
  add:'合并差量',office:'采用中心数',local:'采用实存数',stocktake:'重新实盘',
}

export function copyOperation<T>(path:string, values:object={}) {
  return post<T>('sync/'+path,{...storeForm(),...values})
}
export interface Connection {
  online:boolean
  mode:string
  last_sync?:string
  pending:number
  unconfirmed:number
  conflicts:number
  sent:number
  received:number
}
export interface Message {
  seq:number
  id:string
  kind:string
  ref:string
  status:string
  created_at:string
  delivered_at?:string
  attempts:number
}
export interface MessageDetail extends Message {
  error?:string
  acks:{delivery:string;arrived:string}[]
  payload:Record<string,unknown>
}
export interface Announcement {
  seq:number
  sku:string
  destination:string
  active_from:string
  new_price:number
  source:string
  announced_at:string
  note:string
}
export interface PriceMessage {
  message_id:number
  sku:string
  revision:number
  effective:string
  new_price:number
  source:string
  announced_at:string
  note?:string
  accepted:string
  state:string
  decision?:string
  conflicting?:string
  price_id?:string
  resolved_by?:string
}
export interface Snapshot {
  sku:string
  name:string
  unit:string
  observed_at:string
  baseline_milli:number
  current_milli:number
  central_milli:number
}
export interface Conflict {
  id:string
  sku:string
  created_at:string
  baseline_milli:number
  local_milli:number
  hub_milli:number
  suggestion:number
  state:string
  solution?:string
  qty_milli:number
}
interface CheckAmount {
  tickets:number
  sales:number
  refunds:number
}
export interface RegionalBalance {
  local:CheckAmount
  received:CheckAmount
  balanced:boolean
  missing:{id:string;created_at:string;net:number;refunded:number}[]
  differences:{id:string;shop_net:number;hq_net:number;shop_refunds:number;hq_refunds:number}[]
}
