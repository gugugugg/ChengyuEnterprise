import type { Glossary } from '@/core/labels'
import type { Stock, Lot } from './stock'
import { joinText, qty, stamp } from '@/core/format'
import { warehouseName } from '@/core/station'
import { printSheets } from '@/core/paper'

export interface DispatchItem {
  key: number
  stock: Stock
  qty_milli: number
  lot?: Lot
}
export interface TransferHeader {
  id: string
  warehouse_id: string
  to_warehouse_id: string
  operator: string
  status: string
  created_at: string
  received_at: string | null
  received_by: string
  reference: string
  courier: string
  reason: string
  notes: string
}
export interface TransferLine {
  position: number
  sku: string
  name: string
  unit: string
  weighted: number
  qty_milli: number
  received_milli: number
  rejected_milli: number
  sender_movement: string
  receiver_movement?: string
  cost: number
}
export interface Transfer extends TransferHeader {
  in_transit_milli: number
  lines: TransferLine[]
}
export interface RouteLoad {
  warehouse_id:string
  to_warehouse_id:string
  loads:number
  remaining_milli:number
  book_value:number
}

export interface Hold {
  id: string
  sku: string
  name: string
  unit: string
  warehouse_id: string
  channel: string
  ref: string
  qty_milli: number
  used_milli: number
  released_milli: number
  status: string
  created_at: string
  expires_at: string
  updated_at: string
}
export interface Pick {
  hold: string
  sku: string
  name: string
  unit: string
  bin: string
  batch: string
  expires?: string
  lot: string
  qty_milli: number
}

export const transferStates: Glossary = {
  transit:['在途','blue'], received:['已签收','green'], cancelled:['已取消',''],
}
export const holdStates: Glossary = {
  held:['待拣','orange'], released:['已释放',''], picked:['已出库','green'], expired:['到期释放',''],
}
export const channels: Record<string,string> = {
  group:'团购',
  contract:'大客户',
  campaign:'促销备货',
  web:'线上订单',
  sample:'陈列样品',
}
export function direction(row:PickDirection) {
  return warehouseName(row.warehouse_id)+' → '+warehouseName(row.to_warehouse_id)
}
type PickDirection = {warehouse_id:string;to_warehouse_id:string}
export function remaining(row:TransferLine) {
  return row.qty_milli-row.received_milli-row.rejected_milli
}
export function holding(row:Hold) {
  return row.qty_milli-row.used_milli-row.released_milli
}
export function printTransfer(form:Transfer) {
  printSheets({
    title:'仓间调拨单',
    meta:[
      form.id+'　'+direction(form),
      joinText([stamp(form.created_at),form.operator,form.courier,form.reference]),
    ],
    columns:['行','货号','品名','单位','发出','累计收货','退回','待签收','本次签收'],
    rows:form.lines.map(r=>[
      r.position,r.sku,r.name,r.unit,qty(r.qty_milli),qty(r.received_milli),
      qty(r.rejected_milli),qty(remaining(r)),'',
    ]),
    after:[form.notes||'', '发货人　　　　　　　　　承运人　　　　　　　　　签收人'],
  })
}
