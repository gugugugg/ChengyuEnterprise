import type { Glossary } from '@/core/labels'
import { depotId } from '@/core/station'
import { qty, shortDate, daysBetween } from '@/core/format'
import type { Lot } from './stock'

export interface BinInfo {
  warehouse_id: string
  section: string
  code: string
  temperature: string
  picking: number
  max_milli: number
  status: string
  used_milli: number
  products: number
}

export interface Condition {
  id: string
  previous: string
  status: string
  lot_id: string
  created_at: string
  operator: string
  reason: string
}

export type LogLine = Condition & Pick<Lot,'sku'|'batch'|'warehouse_id'|'name'>
export interface Putaway {
  id: string
  lot_id: string
  target_lot: string
  origin: string
  destination: string
  created_at: string
  qty_milli: number
  operator: string
}

export interface LotTrace extends Lot {
  conditions: Condition[]
  movements: {
    id: string
    created_at: string
    kind: string
    ref: string
    operator: string
    qty_milli: number
  }[]
  relocation: Putaway[]
}

export interface Recall {
  sku: string
  batch: string
  logs: string[]
  warehouses: Record<string,number>
  total_milli: number
}

export type BatchLine = Pick<Lot, 'id'|'warehouse_id'|'batch'|'sku'|'name'|'receipt'|'status'|'supplier_id'|'qty_milli'|'bin'|'expires'>

export interface BatchTrace {
  batch: string
  lots: BatchLine[]
  sold: {ref:string;sku:string;created_at:string;qty_milli:number;lot_id:string}[]
  remaining_milli: number
  sold_milli: number
}

export const qualityTerms: Glossary = {
  available:['已放行','green'],
  inspect:['待检','blue'],
  held:['冻结','orange'],
  recalled:['已召回','red'],
}
export const temperatures: Record<string,string> = {
  ambient:'常温', cool:'阴凉', chilled:'冷藏', frozen:'冷冻', mixed:'混合',
}

export function condition(value:string) {
  return qualityTerms[value]?.[0] || value
}
export function temperature(value:string) {
  return temperatures[value] || value
}
export function binName(row:BinInfo) {
  return row.code + '　' + row.section
}
export function binAvailable(row:BinInfo) {
  return row.status === 'open' ? '空余 ' + qty(row.max_milli-row.used_milli) : '已关闭'
}
export function binNotes(row:BinInfo) {
  return temperature(row.temperature)+(row.picking ? ' · 可拣选' : ' · 存储')
}
export function lotName(row:Lot) {
  return row.batch+' · '+row.bin
}
export function lotDetail(row:Lot) {
  return (row.expires ? '到期 '+shortDate(row.expires) : '无效期')+' · '+condition(row.status)
}
export function lotAvailable(row:Lot) {
  return qty(row.qty_milli)+' '+row.unit
}
export function lotQuery(sku:string) {
  return {warehouse_id:depotId.value,sku,status:'available'}
}
export function remainingDays(value:string, reference:string) {
  if (!value) return ''
  const days = daysBetween(reference,value)
  if (days < 0) return '过期 '+(-days)+' 天'
  if (days === 0) return '今天到期'
  return days <= 30 ? '剩 '+days+' 天' : ''
}
