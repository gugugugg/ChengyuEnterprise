import { type Currency, fromMinor } from '@/core/format'
import { saveSheet } from '@/core/export'

export interface Position {
  products:number
  empty:number
  low_stock:number
  inactive:number
  negative:number
  qty_milli:number
  reserved_milli:number
  blocked_milli:number
  available_milli:number
  shortage_milli:number
  value:number
  retail:number
  available_value:number
  reserved_value:number
  blocked_value:number
  realizable:number
  margin_bp:number|null
  availability_bp:number|null
}

export interface PositionRow extends Position {
  code:string
  name:string
  share_bp:number|null
}

export interface WarehouseRow extends Position {
  id:string
  name:string
  currency:Currency
  region:string
}

export interface PositionTable {
  date:string
  size:number
  warehouse_id:string
  group:string
  currency:Currency
  rows:PositionRow[]
  totals:Position
}

export const criteria:Record<string,string>={
  category:'商品部门',supplier:'供应商',sku:'商品',brand:'品牌',origin:'产地',buyer:'采购员',
  section:'库区',temperature:'温区',bin:'货位',
}

export function exportBalances(title:string,field:string,items:Array<Position&{code:string;name:string;currency:Currency}>) {
  saveSheet(title,[
    '编号',field,'币种','品项','库存数量','冻结','预留','可用','库存成本','零售总额','预计毛利','预计毛利率','可用成本','冻结成本','预留成本',
    '低库存品项','零库存品项','停售品项','补货缺口',
  ],items.map(r=>{
    const amount=(n:number)=>fromMinor(n,r.currency)
    return [r.code,r.name,r.currency,r.products,r.qty_milli/1000,r.blocked_milli/1000,r.reserved_milli/1000,r.available_milli/1000,
      amount(r.value),amount(r.retail),amount(r.realizable),r.margin_bp==null?'':r.margin_bp/100+'%',amount(r.available_value),
      amount(r.blocked_value),amount(r.reserved_value),r.low_stock,r.empty,r.inactive,r.shortage_milli/1000]
  }))
}
