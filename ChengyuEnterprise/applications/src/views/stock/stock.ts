import { type ColumnSpec } from '@/core/export'
import { fromMinor, qty, numeric, joinText, stamp } from '@/core/format'
import { movementNames } from '@/core/labels'
import { depotId, depotCurrency, operator, workstation } from '@/core/station'
import { get, type Page } from '@/core/rpc'

export interface Stock {
  warehouse_id: string
  sku: string
  barcode: string
  name: string
  category: string
  unit: string
  bin: string
  weighted: number
  cost: number
  sale_pack: number
  on_hand_milli: number
  available_milli: number
  reserved_milli: number
  blocked_milli: number
  reorder_milli: number
  last_counted: string | null
  modified_at: string | null
  size: string
  active: number
}

export interface Lot {
  id: string
  warehouse_id: string
  sku: string
  name: string
  unit: string
  batch: string
  qty_milli: number
  start_milli: number
  bin: string
  expires: string
  status: string
  received_at: string
  receipt: string
  cost: number
  made: string
  supplier_id: string
  grade: string
  inspection_id: string | null
}

export interface StockMovement {
  id: string
  warehouse_id: string
  sku: string
  name: string
  unit: string
  kind: string
  delta_milli: number
  balance_milli: number
  cost: number
  ref: string
  batch: string
  reason: string
  operator: string
  created_at: string
}

export interface TraceItem {
  position: number
  lot_id: string
  batch: string
  bin: string
  cost: number
  qty_milli: number
  expires: string
}

export interface Overview {
  warehouse_id: string
  products: number
  on_hand_milli: number
  reserved_milli: number
  blocked_milli: number
  value: number
  low: number
  in_transit: number
  open_orders: number
  by_category: {
    category: string
    products: number
    qty_milli: number
    value: number
  }[]
}

export interface Replenishment {
  sku: string
  warehouse_id: string
  sales: number[]
  dates: string[]
  lead_days: number
  review_days: number
  incoming_milli: number
  on_hand_milli: number
  pack_size: number
  suggestion_milli: number
}

export function depotQuery() {
  return { warehouse_id: depotId.value }
}

export function depotForm() {
  return { ...depotQuery(), operator: operator.value }
}

export async function findStock(sku: string, warehouse = depotId.value) {
  const result = await get<Page<Stock>>('stock', {sku, warehouse_id:warehouse})
  if (!result.total) throw new Error('找不到 ' + sku + ' 的库存账')
  return result.items[0]
}

export const skuName = (r: Stock) => r.name
export const skuDetails = (r: Stock) => joinText([r.sku, r.size, r.bin])
export const skuAvailable = (r: Stock) => '可用 ' + qty(r.available_milli) + r.unit
export const skuCost = (r: Stock) => '成本 ' + fromMinor(r.cost,depotCurrency.value)
export const valuation = (milli: number, cost: number) => Math.round(milli * cost / 1000)
export const byWarehouse = () => workstation.role === 'warehouse'
export const purchasingRoute = () => byWarehouse() ? '/warehouse/purchases' : '/hq/sourcing'
export const inventoryRoute = () => byWarehouse() ? '/warehouse/inventory' : '/hq/inventory'
export function movementLabel(kind: string) {
  return movementNames[kind] || kind
}

export function busyQty(row: Stock) {
  if (row.available_milli <= 0) return '缺货'
  if (row.available_milli <= row.reorder_milli) return '低库存'
  if (!row.active) return '已停售'
  return ''
}

export function statusText(row: Stock) {
  return joinText([row.category, row.size, '每包装 ' + numeric(row.sale_pack) + row.unit])
}

export const inventoryColumns: ColumnSpec<Stock>[] = [
  ['仓库', row => row.warehouse_id],
  ['货号', row => row.sku],
  ['条码', row => row.barcode],
  ['商品', row => row.name],
  ['分类', row => row.category],
  ['规格', row => row.size],
  ['单位', row => row.unit],
  ['主货位', row => row.bin],
  ['账面量', row => row.on_hand_milli/1000],
  ['预留量', row => row.reserved_milli/1000],
  ['冻结量', row => row.blocked_milli/1000],
  ['可用量', row => row.available_milli/1000],
  ['补货点', row => row.reorder_milli/1000],
  ['成本', row => fromMinor(row.cost,depotCurrency.value)],
  ['库存金额', row => fromMinor(valuation(row.on_hand_milli,row.cost),depotCurrency.value)],
  ['上次盘点', row => stamp(row.last_counted)],
]
