import type { Desk } from './editions'
import type { Glossary } from './labels'
import type { Sheet } from './register'

export const phases:Glossary={
  draft:['拟定',''],shadow:['并行核对','blue'],pilot:['试用','purple'],
  live:['推广','green'],paused:['暂停','orange'],closed:['结束',''],
}
export const instructions:Record<string,string>={
  shadow:'按原有资料营业，同时记录柜组新册的查询结果。',
  pilot:'按试用名单、岗位和时段使用新册，未纳入的仍用原档。',
  live:'安排的岗位全面启用，仅保留排除的号码和条件。',
  paused:'原柜恢复使用，已装订资料留存。',
  closed:'结束后不再参与柜组取号，既有营业记录继续留存。',
  resume:'按暂停前的阶段恢复办理。',
}
export const channels:Record<string,string>={
  counter:'收银柜台',scanner:'扫描枪',club:'顾客中心',web:'商城',purchasing:'采购比价',
}
export const criteria:Record<string,string>={
  number:'本店编号',section:'部组',clerk:'柜员',terminal:'机号',brand:'品牌',
  unit:'单位',supplier:'供应商',status:'状态',
}
export const origins:Record<string,string>={
  legacy:'原档',desk:'在柜册页',edition:'新册',fallback:'回原档',missing:'未查到',
}
export const conclusions:Glossary={
  match:['一致','green'],changed:['有差异','orange'],unlisted:['柜组缺项','red'],introduced:['新收录','blue'],
  absent:['未领到','red'],added:['新收录','blue'],
}
export const scopes:Record<string,string>={installed:'逐项核新册',catalogue:'按门店主档',all:'两边并集'}
export const impacts:Record<string,string>={value:'营业口径',form:'资料栏',coverage:'整项',relation:'关联项'}
export const remedies:Glossary={
  open:['待处理','orange'],assigned:['已转办','blue'],accepted:['认可差异','teal'],
  exclude:['留原柜',''],reissue:['已补交','purple'],price:['已改价','purple'],settled:['已办结','green'],
}
export const actionLabels:Record<string,string>={
  assigned:'转办',accepted:'认可差异',exclude:'留在原柜',reissue:'生成补交簿',
  price:'按新册办理店价',settled:'办结',open:'重新办理',
}
export interface Options {
  assignments:Record<string,string[]>
  phases:Record<string,string[]>
}
export interface Rule {
  family:string
  kind:string
  value:string
  disposition:string
}
export interface Trial {
  id:string
  desk:string
  name:string
  state:string
  previous?:string
  owner:string
  from_date:string
  to_date?:string
  starts?:string
  ends?:string
  priority:number
  fallback:number
  created:string
  changed:string
  note?:string
}
export interface Plan extends Trial {
  services:{family:string;channel:string}[]
  rules:Rule[]
  next:string[]
  history:{
    seq:number;action:string;previous?:string;target:string;reason?:string;changed_at:string;operator:string
  }[]
  copies:Desk[]
  surveys:Survey[]
}
export interface Routing {
  family:string
  channel:string
  items:(Trial&{rules:Rule[];applies:boolean})[]
}
export interface Lookup {
  id:number
  family:string
  channel:string
  clerk?:string
  mode:string
  token:string
  local_no:string
  object_id?:number
  revision?:number
  source:string
  result:string
  registered_at:string
  previous_value?:Sheet
  proposed_value?:Sheet
  receipt?:string
}
export interface Activity {
  start:string
  end:string
  tickets:number
  net:number
  discounts:number
  items:{
    family:string;channel:string;source:string;mode:string;lookups:number;receipts:number
    objects:number;agreed:number;changed:number;unlisted:number;introduced:number
  }[]
}
export interface Survey {
  id:string
  trial:string
  family:string
  operation:string
  as_of:string
  created_at:string
  clerk:string
  inspected:number
  agreed:number
  absent:number
  added:number
  changed:number
  last_release:number
  name:string
  desk:string
}
export interface Report extends Survey {
  criteria:Sheet
  review:{resolution:string;impact:string;entries:number;subjects:number}[]
  questions:number
  pending:number
}
export interface Question {
  survey:string
  position:number
  local_no:string
  title:string
  category?:string
  outcome:string
  field:string
  source:unknown
  proposal:unknown
  impact:string
  resolution:string
  responsible?:string
  actioned?:string
  comment?:string
}
export interface Task extends Question {
  name:string
  desk:string
  family:string
  trial:string
}
export interface Remedy {
  id:string
  position:number
  remedy:string
  operator:string
  created_at:string
  description:string
  reference?:string
  local_no:string
  title:string
  field:string
}
export interface Enquiry extends Question {
  corrections:Remedy[]
  current:{local?:Sheet;desk?:Sheet}
  outstanding:[string,unknown,unknown,string][]|null
}
export interface Estimate {
  start:string
  end:string
  items:{
    position:number;local_no:string;title:string;category:string;source:number;proposal:number
    qty_milli:number;net:number;tickets:number;on_hand_milli:number;reserved_milli:number;blocked_milli:number
    price_gap:number;sales_gap:number;inventory_gap:number
  }[]
  totals:{qty_milli:number;net:number;sales_gap:number;inventory_gap:number}
}
export interface Progress {
  items:{
    local_no:string;title:string;category:string;questions:number;open:number;actions:number;last_touch?:string
  }[]
  releases:Sheet[]
  last_release:number
}
export function session(trial:Trial) {
  if(!trial.starts&&!trial.ends)return '全天'
  const overnight=trial.starts&&trial.ends&&trial.starts>trial.ends
  return (trial.starts||'00:00')+' 至 '+(overnight?'次日 ':'')+(trial.ends||'24:00')
}
