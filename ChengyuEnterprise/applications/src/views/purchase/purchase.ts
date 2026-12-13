import { money, fromMinor, qty, stamp, joinText, type Currency } from '@/core/format'
import { type Glossary } from '@/core/labels'
import { printSheets } from '@/core/paper'
import { warehouseName, workstation } from '@/core/station'
import type { ColumnSpec } from '@/core/export'

export interface Vendor {
  id: string
  name: string
  contact: string
  phone: string
  region: string
  address: string
  tax_no: string
  status: string
  grade: string
  terms: number
  currency: Currency
  lead_days: number
  freight_threshold: number
  minimum_order: number
  updated_at?: string
}

export interface Agreement {
  id: string
  supplier_id: string
  sku: string
  name: string
  price: number
  start: string
  end: string
  min_milli: number
  pack: number
  delivery_days: number
  priority: number
  status: string
}

export interface VendorProfile extends Vendor {
  products: number
  pending: number
  unresolved: number
  agreements: Agreement[]
}

export interface Performance {
  id: string
  supplier: string
  purchasing: {
    orders: number
    ordered_value: number
    receipts: number
    delivered: number
    on_time: number
    on_time_bp: number | null
    late: number
  }
  claims: {
    claims: number
    amount: number
  }
}

export interface Offer {
  supplier_id: string
  supplier_name: string
  agreement?: string
  sku: string
  price: number
  pack: number
  grade: string
  delivery_days: number
  expected: string
  currency: Currency
  terms: number
  free_freight: boolean
}

export interface OrderHeader {
  id: string
  warehouse_id: string
  supplier_id: string
  supplier_name: string
  status: string
  created_at: string
  delivered_at?: string
  expected: string
  operator: string
  freight: number
  discount: number
  total: number
  received_cost: number
  ref?: string
  notes?: string
  reason?: string
  currency: Currency
  terms: number
}
export interface QuoteLine {
  position: number
  sku: string
  name: string
  unit: string
  qty_milli: number
  cost: number
  total: number
  expected: string
  agreement?: string
}

export interface OrderLine extends QuoteLine {
  outstanding_milli: number
  rejected_milli: number
  received_milli: number
  returned_milli: number
  barcode: string
  weighted: number
  size: string
}

export interface Outstanding {
  id: string
  supplier_name: string
  warehouse_id: string
  position: number
  sku: string
  name: string
  unit: string
  due_milli: number
  expected: string
  cost: number
}

export interface Quote {
  warehouse_id: string
  supplier_id: string
  supplier_name: string
  status: string
  created_at: string
  expected: string
  operator: string
  subtotal: number
  freight: number
  discount: number
  total: number
  ref?: string
  notes?: string
  currency: Currency
  terms: number
  lines: QuoteLine[]
}

export interface Purchase extends OrderHeader {
  lines: OrderLine[]
  receipts: ReceiptRow[]
  claims: VendorClaim[]
  note_id?: string
}
export interface ReceiptRow {
  id: string
  purchase_id: string
  warehouse_id: string
  supplier_id: string
  supplier_name?: string
  operator: string
  created_at: string
  carrier?: string
  waybill?: string
  ref?: string
  accepted_cost: number
  rejected_cost: number
}

export interface Receipt extends ReceiptRow {
  lines: {
    position: number
    po_index: number
    sku: string
    name: string
    unit: string
    qty_milli: number
    rejected_milli: number
    batch: string
    expires: string
    reason?: string
    condition: string
    amount: number
    cost: number
    movement_id?: string
  }[]
}

export interface VendorClaim {
  id:string
  purchase_id:string
  position:number
  sku:string
  lot_id:string
  supplier_id:string
  warehouse_id:string
  reason:string
  qty_milli:number
  amount:number
  created_at:string
  operator:string
  status:string
  method?:string
  settled_at?:string
}

export const orderStates: Glossary = {
  ordered:['待收货','blue'],
  partial:['部分收货','orange'],
  received:['已收齐','green'],
  closed:['短收结案',''],
  cancelled:['已取消',''],
}
export const claimStates: Glossary = {open:['待销账','orange'],settled:['已销账','green']}
export const claimMethods: Record<string,string> = {rebate:'货款冲抵',cash:'退还款项',replace:'补发商品'}
export const vendorStates: Glossary = {active:['正常','green'],paused:['暂停采购','orange']}

export function vendorName(row: Vendor) {
  return row.name
}
export function vendorCaption(row:Vendor) {
  return joinText([row.id,row.contact,row.region])
}
export function vendorTerms(row:Vendor) {
  return row.terms ? row.terms+' 天账期' : '现结'
}
export function vendorRoute() {
  return '/'+workstation.role+'/suppliers'
}
export function printable(header: Purchase) {
  printSheets({
    title:'采购订单',
    meta:[
      header.id+'　'+header.supplier_name+'　'+stamp(header.created_at),
      warehouseName(header.warehouse_id)+'　预计到货 '+header.expected+'　账期 '+header.terms+' 天　'+header.currency,
    ],
    columns:['行','货号','商品','规格','单位','采购量','单价','金额','预计交期'],
    rows:header.lines.map(r=>[
      r.position,r.sku,r.name,r.size,r.unit,qty(r.qty_milli),money(r.cost,header.currency),
      money(r.total,header.currency),r.expected,
    ]),
    after:[
      '运费 '+money(header.freight,header.currency)+'　折让 '+money(header.discount,header.currency)+'　订单金额 '+money(header.total,header.currency,true),
      joinText([header.ref,header.notes]), '采购员　'+header.operator+'　　　　　供货方签章',
    ],
  })
}

export const orderColumns: ColumnSpec<OrderHeader>[] = [
  ['采购单',r=>r.id],['下单时间',r=>r.created_at],['交期',r=>r.expected],
  ['仓库',r=>warehouseName(r.warehouse_id)],['供应商编码',r=>r.supplier_id],['供应商',r=>r.supplier_name],
  ['经办',r=>r.operator],['单据状态',r=>orderStates[r.status]?.[0]],['币种',r=>r.currency],
  ['运费',r=>fromMinor(r.freight,r.currency)],['折让',r=>fromMinor(r.discount,r.currency)],
  ['订单金额',r=>fromMinor(r.total,r.currency)],['已收成本',r=>fromMinor(r.received_cost,r.currency)],
  ['外部单号',r=>r.ref],['备注',r=>r.notes],
]
