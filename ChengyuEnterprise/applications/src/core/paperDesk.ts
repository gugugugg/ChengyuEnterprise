import { readPages } from './rpc'
import { storeQuery } from './catalog'
import { shortDate } from './format'

export interface Roll {
  id:string
  name:string
  status:string
  left_mm:number
  length_mm:number
  consumed:number
  jobs:number
  serial:string
  installed:string
}
export interface Stub {
  seq:number
  printer:string
  serial:string
  print_id:string
  copy_index:number
  receipt:string
  body:string
  at_time:string
  length_mm:number
  state:string
  reprint:number
}
export interface PrintJob {
  id:string
  printer:string
  order_id:string
  template:string
  source:string
  copies:number
  printed:number
  text:string
  status:string
  attempts:number
  sends:number
  created_at:string
  completed_at?:string
  last_error?:string
  reason?:string
  operator:string
}
export interface JobDetail extends PrintJob {
  stubs:Stub[]
}
export interface JobView {
  title:string
  lines:string[]
  length_mm:number
}
export const printTitles:Record<string,string>={
  sale:'销售小票',refund:'退货单',shift:'交班记录',scale:'称重标签',shelf:'货架价签',
}
export const printSource:Record<string,string>={
  counter:'前台',auto:'结账自动出单',reprint:'补印',task:'后台作业',
}
export interface DailyUse {
  printer:string
  serial:string
  good:number
  reprints:number
  scrap:number
  length:number
  late:string
}
export async function paperUsage(date:string) {
  const summary=new Map<string,DailyUse>()
  for await(const batch of readPages<Stub>('devices/stubs',storeQuery())) {
    for(const row of batch.items) {
      const when=shortDate(row.at_time)
      if(when<date) return Array.from(summary.values())
      if(when!==date) continue
      let stats=summary.get(row.serial)
      if(!stats) {
        stats={printer:row.printer,serial:row.serial,good:0,reprints:0,scrap:0,length:0,late:row.at_time}
        summary.set(row.serial,stats)
      }
      if(row.state==='void') {
        stats.scrap++
        continue
      }
      if(row.reprint) stats.reprints++
      stats.good++
      stats.length+=row.length_mm
    }
  }
  return Array.from(summary.values())
}
