import { type ColumnSpec } from './export'
import { type Currency, qty, money, fromMinor, joinText, percent, ratio } from './format'
import { currency, shopId, operator } from './station'
import { doc, get } from './rpc'

export interface Product {
  id:string
  sku:string
  barcode:string
  name:string
  category:string
  unit:string
  weighted:boolean
  price:number
  list_price:number
  cost:number
  tax_bp:number
  stock_milli:number
  active:boolean
  brand:string
  size:string
  origin:string
  sale_pack:number
  supplier?:string
  shelf_days?:number
  created_on:string
  modified_on?:string
}

export interface ItemCode {
  code:string
  ratio:number
  words?:string
}

export interface ItemDetails extends Product {
  codes:ItemCode[]
  scan_pack?:number
}

export interface ItemGroup {
  name:string
  items:number
}

export interface PriceChange {
  id:string
  sku:string
  store_id:string
  name:string
  old_price:number
  price:number
  effective:string
  operator:string
  reason:string
  created_at:string
  state:string
}

export interface PriceLabel {
  id:string
  sku:string
  store_id:string
  description:string
  price:number
  unit:string
  quantity:number
  created_at:string
  printed_at?:string
}

export function storeQuery() {
  return {store_id:shopId.value}
}
export function storeForm() {
  return {...storeQuery(),operator:operator.value}
}

export function productAt(code:string, location=shopId.value) {
  return get<ItemDetails>(doc('products',code),{store_id:location})
}
export const productName = (p:Product) => p.name
export const productDescription = (p:Product) => joinText([p.sku,p.size,p.unit])
export const productPrice = (p:Product) => money(p.price,currency.value,true)
export const productStatus = (p:Product) => p.active ? '在售' : '已停售'
export const availableText = (p:Product) => '可用 '+qty(p.stock_milli)+p.unit
export function marginRate(price:number,cost:number) {
  return price ? ratio(price-cost,price)+'%' : '—'
}

export function productColumns(unit:Currency, costs:boolean) {
  const columns:ColumnSpec<Product>[]=[
    ['货号',r=>r.sku],['商品条码',r=>r.barcode],['名称',r=>r.name],
    ['分类',r=>r.category],['品牌',r=>r.brand],['规格',r=>r.size],['产地',r=>r.origin],
    ['单位',r=>r.unit],['称重',r=>r.weighted?'是':'否'],['包装',r=>r.sale_pack],
    ['供应商',r=>r.supplier],['保质期(天)',r=>r.shelf_days],['可用量',r=>r.stock_milli/1000],
    ['币种',()=>unit],['目录价',r=>fromMinor(r.list_price,unit)],['门店价',r=>fromMinor(r.price,unit)],
    ['税率',r=>percent(r.tax_bp)],['状态',productStatus],
  ]
  if (costs) columns.push(['成本',r=>fromMinor(r.cost,unit)],['毛利率',r=>marginRate(r.price,r.cost)])
  return columns
}
