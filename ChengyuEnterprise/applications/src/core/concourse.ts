import type { Glossary } from './labels'
import type { Turn } from './mall'
import { read, deliver } from './district'

export const desks:Glossary={
  review:['待签收','orange'],received:['已签收','green'],rejected:['已退件','red'],
  ready:['已装卷','blue'],partial:['部分签回','orange'],acknowledged:['已回执','green'],
  missing:['柜号未认领','red'],external:['外柜','purple'],agrees:['相符','green'],
  variance:['有差异','orange'],no_contract:['待签约','orange'],approved:['已签账','green'],
}
export const decisions:Record<string,string>={confirm:'只核对',accept:'接账',exclude:'不接账',query:'待询'}
export const fields:Record<string,string>={
  sales:'销售额',refunds:'退货额',tickets:'票数',cost:'成本',commission:'扣点',retention:'留存',
  payable:'货款',margin:'毛利',net:'净额',lease:'经营登记',business_day:'营业日',station:'发出岗位',
  edition:'机型',step:'业务',rows:'明细',records:'明细行',bytes:'字节',original:'原单',slot:'序号',
  status:'状态',approval:'签账',arrival:'到件号',folio:'日报号',decision:'处理',reference:'交接单号',
}
export function upload(file:File):Promise<string>{
  return new Promise((resolve,reject)=>{
    const input=new FileReader()
    input.onload=()=>resolve(String(input.result).split(',')[1])
    input.onerror=()=>reject(input.error)
    input.readAsDataURL(file)
  })
}
export async function saveCopy(path:string) {
  const file=await read<{name:string;content:string}>(path+'/download')
  deliver({...file,mime:'application/octet-stream'})
}
export interface Arrival {
  id:string
  machine:string
  reference:string
  name:string
  arrived:string
  operator:string
  business_date:string
  rows:number
  total:number
  encoding:string
  folio?:string
  status:string
  signer?:string
  note?:string
  repeat?:boolean
}
export interface Contrast {
  line:number
  origin:Turn&{code:string}
  lease?:string
  tenant?:string
  state:string
  contract?:string
  differences:Record<string,number>
}
export interface Scan {
  items:Contrast[]
  machine:string
  source:{business_day:string;edition:string;store:string}
}
export interface Entry {
  line:number
  cabinet:string
  lease?:string
  difference:Contrast
  decision?:string
  response?:string
  mapped?:string
  operator?:string
}
export interface Report extends Arrival {
  items:Entry[]
  pending:number
}
export interface Alias {
  id:string
  terminal:string
  printed:string
  lease:string
  starts:string
  ends?:string
  operator:string
  note?:string
  trade_name:string
  tenant:string
  unit:string
}
export interface Volume {
  id:string
  reference:string
  machine:string
  source_date:string
  direction:string
  arrived:string
  status:string
  sheets:number
  positions:number
  net:number
  operator:string
  bytes:number
}
export interface Folder extends Volume {
  items:{
    id:string;slot:number;reference:string;prior?:string;generation:number;action:string;station:string;
    state:string;printed:string;arrival?:string;receiving?:string;internal?:string;approved?:string
  }[]
}
export interface Contents {
  machine:string
  reference:string
  day:string
  records:number
  bytes:number
  documents:{
    ref:string;business_day:string;edition:string;bytes:number;records:number;step:string;
    sequence:number;revision:number;totals:{net:number}
  }[]
}
