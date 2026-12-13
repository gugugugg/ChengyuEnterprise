import type { Currency } from './format'
import type { Glossary } from './labels'
import type { Disposition } from './aftercare'

export const steps:Glossary={
  received:['待验货','orange'],checking:['已清点','blue'],sealed:['已交班','teal'],
  paid:['已入库','green'],declined:['已退回',''],returned:['已退回',''],
}
export const delivery:Record<string,string>={counter:'柜台交回',courier:'快递送回',transfer:'店间送回'}
export const operations:Record<string,string>={
  arrive:'签收',inspect:'清点',seal:'交班',payment:'退款入库',decline:'退回',
}
export interface Batch {
  id:string
  outlet:string
  original:string
  document:string
  incoming?:string
  clerk:string
  receive_at:string
  state:string
  memo?:string
  inspection?:string
  ticket:string
  handling:string
  closed_at?:string
  refund_no?:string
}
export interface Inspection extends Batch {
  operator:string
  amount:number
  currency:Currency
  pieces:number
  received:number
}
export interface ParcelItem {
  line:number
  original:number
  sku:string
  qty_milli:number
  received_milli:number
  article:string
  unit:string
  appearance?:string
  result?:Disposition
  lot?:string
  made_on?:string
  expires?:string
  notes?:string
}
export interface Parcel extends Batch {
  items:ParcelItem[]
  totals:{
    wanted:number;received:number;unchecked:number;available:number;inspect:number
    damaged:number;short:number;excess:number;complete:boolean
  }
  history:{
    seq:number;clerk:string;occurred:string;topic:string;after_state:string;comments?:string
  }[]
}
export type InventoryNote=Omit<ParcelItem,'original'>&Batch&{movement?:string}
