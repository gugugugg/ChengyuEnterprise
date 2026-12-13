import { post,doc } from './rpc'
import { storeForm } from './catalog'
import type { Glossary } from './labels'

export type Peripheral='printer'|'scale'|'scanner'|'terminal'
export interface Device {
  id:string
  name:string
  model:string
  port:string
  serial:string
  kind:Peripheral
  revision:number
  updated_at:string
  registered_at:string
  status:string
  count:number
  profile:Record<string,string|number|boolean|string[]>
}
export interface Operation {
  id:string
  kind:Peripheral
  device_id:string
  operation:string
  result:string
  request_ref:string|null
  happened:string
  detail?:string
  operator:string
}
export interface Summary {
  items:Device[]
  date:string
}
export const equipmentNames={
  printer:'小票机',scale:'计价秤',scanner:'扫描器',terminal:'收单终端',
}
export const deviceStates:Glossary={
  ready:['就绪','green'],offline:['已断开','red'],paper_out:['缺纸','orange'],
  maintenance:['检修中','orange'],busy:['占用中','blue'],deferred:['等候设备','orange'],
  waiting:['待取回执','orange'],ok:['成功','green'],saved:['已保存','green'],
  drift:['超差','red'],void:['已作废',''],approved:['已成功','green'],
  declined:['已拒绝','red'],sent:['待取回执','blue'],voided:['已撤销',''],
}
export const operations:Record<string,string>={
  weigh:'称重',verify:'示值校验',download:'更新秤价','set-plu':'设置快捷键',
  scan:'读取条码',sequence:'连续扫码',dispatch:'打印','load-roll':'换纸',spoil:'作废存根',
  pay:'收款',refund:'原路退款',void:'撤销收款',settle:'批结算',
  replace:'更换主机',settings:'调整设置',switch:'状态切换',
}
export function hardware(key:string,action:string,values:Record<string,unknown>) {
  return post<Device>(doc('devices',key,action),{...storeForm(),...values})
}

export interface Scan {
  code:string
  sku:string
  name:string
  unit:string
  source:'item'|'pack'|'scale'
  qty_milli:number
  amount:number
  price:number
  label_id?:string
}
export function scanBarcode(barcode:string,count=1) {
  return post<Scan>('devices/scan',{...storeForm(),barcode,count})
}
export interface ScalePreset {
  plu:number
  sku:string
  name:string
  unit:string
  price:number
  tare_grams:number
  mode:string
  pack_label:string
  pack_until:number
  changed_at:string
}
export interface Weight {
  id:string
  sku:string
  name:string
  plu:number
  price:number
  mode:string
  gross_grams:number
  tare_grams:number
  qty_milli:number
  amount:number
  barcode:string
  created_at:string
  best_before?:string
  ticket?:string
}
export const scaleCodes:Record<string,string>={gross:'毛重码',net:'净重码',amount:'金额码',count:'计数码'}
export function weigh(sku:string,gross:number,tare?:number,mode?:string) {
  return post<Weight>('devices/weigh',{
    ...storeForm(),sku,gross_grams:gross,tare_grams:tare,mode:mode||undefined,
  })
}
export interface Payment {
  id:string
  order_id?:string
  method:string
  amount:number
  action:string
  local_state:string
  authorisation?:string
  device:string
  received:number
  request_time:string
  finish_time?:string
  operator:string
  original_id?:string
}
export interface Gateway {
  id:string
  transaction_id:string
  reference:string
  result:string
  action:string
  amount:number
  at_time:string
  order_id?:string
  batch?:string
}
export interface PaymentRecord extends Payment {
  changes:Payment[]
  gateway:Gateway[]
}
export function collect(method:string,amount:number,delayed=false) {
  return post<Payment>('devices/terminal/collect',{
    ...storeForm(),method,amount,receipt:delayed?'later':'direct',
  })
}
export function paymentAction(key:string,action:'check'|'retry'|'cancel'|'refund',amount?:number) {
  return post<Payment>(doc('devices/payments',key,action),{...storeForm(),amount})
}
