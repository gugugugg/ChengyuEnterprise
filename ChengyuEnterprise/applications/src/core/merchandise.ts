import type { Glossary } from './labels'

export const bases={
  sku:'货号',category:'品类',brand:'品牌',supplier:'供应商',buyer:'买手',origin:'产地',
}
export const pairOrder={
  together:'同购笔数',confidence_bp:'置信度',lift_bp:'提升度',support_bp:'支持度',
  related_margin:'关联毛利',related_total:'关联销售',basket_total:'整篮实收',
}
export const bridges:Record<string,string>={
  volume:'销量',price:'成交价',procurement:'进货成本',added:'新增',removed:'退出',
  adjustment:'其他调整',rounding:'尾差',
}
export const reviewStage:Glossary={
  draft:['拟案',''],submitted:['待签批','orange'],approved:['已批准','blue'],
  issued:['已执行','teal'],closed:['已办结','green'],
}
export const actions:Record<string,string>={
  hold:'维持停销',protect:'固定保留',clear:'清货',terms:'重谈条件',expand:'扩大排面',
  introduce:'安排陈列',remove:'门店退市',reduce:'缩小排面',replenish:'优先补货',keep:'维持原状',restore:'恢复销售',
}
export const sorting={
  score:'综合分',sku:'货号',available_milli:'可售量',inactive_days:'未售天数',stock_value:'库存额',
  net:'净销售',margin:'毛利额',margin_bp:'毛利率',cover:'覆盖天数',faces:'排面数',margin_per_face:'面均毛利',
  sales_per_face:'面均净额',position:'贡献名次',cost_turns_bp:'周转',
}
export const criteria={
  net:'净销售',margin:'毛利',quantity:'销量',tickets:'小票数',member_sales:'会员销售',unit_price:'成交单价',
}
export interface Sample {
  baskets:number
  distinct_items:number
  single:number
  shared:number
  amount:number
  margin:number
  average:number|null
  shared_bp:number|null
  adjusted:number
}
export interface Article {
  article:string
  name:string
  visits:number
  alone:number
  shared:number
  quantity:number
  net:number
  margin:number
  incidence_bp:number|null
  penetration_bp:number|null
  basket_average:number|null
}
export interface Pair {
  base:string
  related:string
  base_name:string
  related_name:string
  together:number
  exposure:number
  coverage:number
  confidence_bp:number
  lift_bp:number
  support_bp:number
  related_margin:number
  basket_total:number
  related_total:number
}
export interface Bill {
  ticket:string
  store:string
  member:string|null
  at:string
  total:number
  margin:number
  distinct:number
  quantity:number
  lines:{line:number;sku:string;name:string;unit:string;quantity:number;net:number;margin:number}[]
}
export interface PairChange {
  base:string
  related:string
  current:number
  previous:number
  delta:number
  confidence_change:number
  lift_change:number
  margin_change:number
  stage:string
}
interface MoneyFlow {
  opening:number
  closing:number
  movement:number
  volume:number
  price:number
  procurement:number
  added:number
  removed:number
  adjustment:number
  rounding:number
}
export interface Bridge {
  comparison:{from:string;to:string}
  stages:{kind:string;before:number;amount:number;after:number}[]
  difference:number
  assortment:(MoneyFlow&{stage:string;count:number})[]
}
export interface Movement extends MoneyFlow {
  code:string
  name:string
  main:string
  old_quantity:number
  new_quantity:number
  old_net:number
  new_net:number
}
export interface Summary {
  count:number
  listed:number
  displayed:number
  faces:number
  net:number
  margin:number
  quantity:number
  sales_count:number
  stock:number
  profit_bp:number|null
  assortment_bp:number|null
  coverage_bp:number|null
  sales_bp:number|null
}
export interface Table {
  scanned:number
  analyzed:number
  periods:{from:string;to:string}[]
  totals:Summary
  grid:(Summary&{type:string})[]
  actions:(Summary&{action:string;title:string})[]
}
export interface Portfolio {
  rows:(Summary&{key:string;main:number;pending:number;slow:number;sales_per_face:number|null;margin_per_article:number|null})[]
}
export interface Appraisal {
  sku:string
  name:string
  brand:string
  supplier:string
  category:string
  unit:string
  pack:number
  active:boolean
  quantity:number
  cost:number
  margin:number
  net:number
  tickets:number
  margin_bp:number|null
  unit_price:number|null
  refunds:number
  return_bp:number|null
  members:number
  member_sales:number
  first_sale:string|null
  last_sale:string|null
  inactive_days:number
  active_days:number
  volume:number[]
  stock_value:number
  available_milli:number
  qty_milli:number
  cost_turns_bp:number|null
  yield_bp:number|null
  cv_bp:number|null
  cover:number|null
  per_day:number|null
  faces:number
  capacity:number
  locked:boolean
  positions:string[]
  margin_per_face:number|null
  sales_per_face:number|null
  position:number
  sample_size:number
  percentage:number|null
  accumulated:number|null
  score:number
  description:string
  suggestion:string
  choice_name:string
  group:string
}
export interface Evaluation {
  id:string
  title:string
  starts:string
  ends:string
  author:string
  state:string
  created:string
  approver:string|null
  confirmed:string|null
  executed:string|null
  department:string|null
  note:string|null
}
export interface Decision {
  position:number
  sku:string
  reason:string
  score:number
  suggested:string
  choice:string
  remarks:string|null
  start_date:string
  action_name:string
  data:Appraisal&{
    destination?:string
    face?:number
    depth?:number
    price?:number
    safety_days?:number
    minimum?:number
  }
  result:{
    state:string
    recipient?:string
    receipt?:string
    reference?:string
    rate?:string
    fixture?:string
    face?:number
    effective?:string
    listed?:boolean
    closed?:string[]
  }|null
}
export interface Review extends Evaluation {
  statistics:Record<string,number>
  recommendations:Record<string,number>
  entries:number
  alerts:{sku:string;text:string}[]
}
export interface Collection {
  pending:number
  groups:Record<string,{
    sku:string;name:string;reference:string;choice:string;remarks:string|null;day:string;required:number|null;position:number
  }[]>
}
export interface Availability {
  sku:string
  name:string
  effective:string
  active:number
  origin:string
  reason:string
  title:string
  approver:string
  confirmed:string
}
