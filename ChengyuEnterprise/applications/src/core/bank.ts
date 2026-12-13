import { type Currency,fromMinor,toMinor,stamp } from './format'
import type { Glossary } from './labels'
import { saveSheet } from './export'

export interface ChannelItem {
  order_id:string
  created_at:string
  amount:number
  currency:Currency
  reference?:string
  business_date?:string
  refund_id?:string
}
export interface Channel {
  from:string
  to:string
  method:string
  payments:ChannelItem[]
  refunds:ChannelItem[]
  net:number
}
export interface Statement {
  id:string
  store_id:string
  method:string
  currency:Currency
  start_date:string
  end_date:string
  batch:string
  source:string
  status:string
  created_at:string
  operator:string
}
export interface SettlementLine {
  position:number
  reference:string
  order_id?:string
  amount:number
  fee:number
  settled_at?:string
  match_type:string
  matched_ticket?:string
  expected?:number
  variance?:number
  reason?:string
}
export interface SettlementRecord extends Statement {
  amount:number
  fees:number
  received:number
  pending:number
  variance:number
  lines:SettlementLine[]
  voucher?:string
}
export const statementStates:Glossary={
  loaded:['待匹配','blue'],review:['复核中','orange'],settled:['已结清','green'],void:['已撤销',''],
}
export const matchStates:Glossary={
  matched:['一致','green'],unmatched:['未匹配','orange'],difference:['有差异','red'],accepted:['已认领','blue'],
}
export const bankChannels:Record<string,string>={card:'银行卡',wallet:'移动支付',platform:'平台收款'}
export const bankHeaders=['渠道流水号','销售小票号','交易金额','手续费','清算日期']
export interface ImportedTransfer {
  reference:string
  order_id:string
  amount:string
  fee:string
  settled_at:string
}
export function emptyLine(date:string):ImportedTransfer {
  return {reference:'',order_id:'',amount:'',fee:'',settled_at:date}
}

/** 收单机构的带引号 CSV 与网银工作表复制出的制表符分隔文本共用一处解析。 */
export function tableRows(source:string) {
  const input=source.replace(/^\uFEFF/,'').replace(/\r\n?/g,'\n')
  const delimiter=input.split('\n',1)[0]?.includes('\t')?'\t':','
  const rows:string[][]=[]
  let row:string[]=[]
  let cell=''
  let inside=false
  for (let i=0;i<input.length;i++) {
    const ch=input[i]
    if (ch==='"') {
      if (inside&&input[i+1]==='"') {cell+='"';i++}
      else inside=!inside
    } else if (!inside&&(ch===delimiter||ch==='\n')) {
      row.push(cell.trim())
      cell=''
      if (ch==='\n') {
        if (row.some(Boolean)) rows.push(row)
        row=[]
      }
    } else cell+=ch
  }
  row.push(cell.trim())
  if (row.some(Boolean)) rows.push(row)
  return rows
}
function bankAmount(value:string,unit:Currency,line:number) {
  const text=value.replace(/[,，￥¥$()\s]/g,'')
  const negative=text.endsWith('-')
  const parsed=negative?-Number(text.slice(0,-1)):Number(text)
  if (!Number.isFinite(parsed)) throw Error('请核对第 '+line+' 行的金额')
  return fromMinor(toMinor(parsed,unit),unit)
}
export function parseTransfers(text:string,date:string,unit:Currency) {
  const rows=tableRows(text)
  const header=rows[0]
  if (!header) throw Error('没有找到明细')
  const hasCaption=header.includes(bankHeaders[2])
  const positions=bankHeaders.map((k,i)=>hasCaption?header.indexOf(k):i)
  if (hasCaption) rows.shift()
  return rows.map((row,i)=>{
    const value=(index:number)=>row[positions[index]]||''
    const number=i+(hasCaption?2:1)
    if (!value(2)) throw Error('第 '+number+' 行未填写交易金额')
    return {
      reference:value(0),order_id:value(1),amount:bankAmount(value(2),unit,number),
      fee:bankAmount(value(3),unit,number),settled_at:value(4)?.slice(0,10).replaceAll('/','-')||date,
    }
  })
}
export function exportRecord(doc:SettlementRecord) {
  const amount=(n?:number)=>n==null?'':fromMinor(n,doc.currency)
  saveSheet(doc.batch+'_渠道核对',[
    '对账单','批次','货币','行',...bankHeaders,'核对结果','匹配小票','账面金额','差异','说明',
  ],doc.lines.map(r=>[
    doc.id,doc.batch,doc.currency,r.position,r.reference,r.order_id,amount(r.amount),amount(r.fee),
    r.settled_at,matchStates[r.match_type]?.[0],r.matched_ticket,amount(r.expected),amount(r.variance),r.reason,
  ]))
}
export function exportChannel(summary:Channel) {
  const data=[...summary.payments,...summary.refunds].sort((a,b)=>a.created_at.localeCompare(b.created_at))
  saveSheet(bankChannels[summary.method]+'_门店流水_'+summary.to,[
    '登记时间','类型','销售小票号','退款单','渠道流水号','币种','金额',
  ],data.map(item=>[
    stamp(item.created_at),item.refund_id?'退款':'收款',item.order_id,item.refund_id,item.reference,item.currency,
    fromMinor(item.refund_id?-item.amount:item.amount,item.currency),
  ]))
}
