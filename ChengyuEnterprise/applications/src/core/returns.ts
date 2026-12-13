import type { PricedItem,Receipt,ServiceDetail } from './trade'
import { rest } from './trade'

export interface Choice extends PricedItem {
  selected:boolean
  amount:number
  quality:string
}
export function selections(receipt:Receipt,service?:ServiceDetail):Choice[] {
  return receipt.lines.filter(line=>rest(line)>0).map(line=>{
    const issue=service?.lines.find(r=>r.original_position===line.position)
    return {
      ...line,selected:!!issue,amount:Math.min(rest(line),issue?.qty_milli||rest(line)),
      quality:issue?.condition||'available',
    }
  })
}
export function toItems(rows:Choice[]) {
  return rows.filter(r=>r.selected).map(row=>({
    sku:row.sku,position:row.position,qty_milli:row.amount,kind:row.quality,
  }))
}
export function byWeight(line:PricedItem) {
  return ['kg','公斤','千克','斤','克','g'].includes(line.unit)||line.qty_milli%1000!==0
}
