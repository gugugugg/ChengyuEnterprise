import { qty,money,percent,numeric } from './format'
import type { Glossary } from './labels'
import { currency,storeName } from './station'

export interface EntryRule {
  cap?:number
  valid_days?:number
  transferable?:boolean
  repeat?:boolean
  pack_milli?:number
  levels?:{min:number;amount:number;rate_bp:number}[]
}
export interface Campaign {
  id:string
  name:string
  kind:string
  type_name:string
  store_id:string|null
  starts:string
  ends:string
  clock_from?:string
  clock_to?:string
  days:number[]
  status:string
  threshold:number
  amount:number
  rate_bp:number
  rule:EntryRule
  priority:number
  category?:string
  tier?:string
  sku?:string
  stackable:boolean
  budget:number|null
  quota:number|null
  max_per_member:number|null
  issued:number
  spent:number
  created_at:string
  created_by:string
  remark?:string
}
export interface Qualifier {
  sku:string
  name:string
  relation:string
  qty_milli:number
  weighted?:boolean
}
export interface CampaignDetail extends Campaign {
  products:Qualifier[]
  stores:string[]
  history:{
    id:string
    operator:string
    note:string
    created_at:string
    old_state?:string
    new_state?:string
  }[]
}
export interface Performance {
  spent:number
  budget:number|null
  issued:number
  by_store:{store_id:string;amount:number;tickets:number}[]
  coupons:{status:string;quantity:number}[]
  performance:{orders:number;members:number;gross:number;returns:number}
}
export type SegmentFilter=Record<string,string|number|boolean|string[]|undefined>
export interface Audience {
  id:string
  title:string
  store_id:string
  member_filter:SegmentFilter
  description:string
  owner:string
  created_at:string
}
export interface Launch {
  id:string
  segment_id:string
  campaign_id:string
  promo_title:string
  store_id:string
  started_at:string
  sent:number
  skipped:number
}
export interface LaunchResult extends Launch {
  used:number
  sales:number
  refunds:number
  use_bp:number
}
export const stages:Glossary={
  active:['进行中','green'],scheduled:['待开始','blue'],paused:['已暂停','orange'],expired:['已结束',''],
}
export const mechanisms:Record<string,string>={
  minus:'满额立减',rate:'比例折让',coupon:'定额券',bundle:'组合购买',
  ladder:'阶梯优惠',pair:'第二件特惠',points:'积分加赠',price:'专享价',
}
export const relations:Record<string,string>={include:'参与商品',exclude:'排除商品',required:'必须购买'}
export const week=['周一','周二','周三','周四','周五','周六','周日']
export function scope(c:Campaign) {
  return c.store_id?storeName(c.store_id):'全部门店'
}
export function brief(c:Campaign) {
  const fmt=(value:number)=>money(value,currency.value,true)
  const prefix=c.threshold?'满 '+fmt(c.threshold)+' ':''
  switch(c.kind) {
    case 'rate': return prefix+'减 '+percent(c.rate_bp)
    case 'pair': return prefix+'第二件减 '+percent(c.rate_bp)
    case 'points': return prefix+'赠 '+numeric(c.amount)+' 积分'
    case 'price': return prefix+'专享价 '+fmt(c.amount)
    case 'ladder': return (c.rule.levels?.length||0)+' 档阶梯让利'
    case 'bundle': return prefix+'每 '+qty(c.rule.pack_milli||3000)+' 件减 '+fmt(c.amount)
    case 'coupon': return prefix+'抵 '+fmt(c.amount)
    default: return (c.rule.repeat?'每':'')+prefix+'减 '+fmt(c.amount)
  }
}
export function schedule(c:Campaign) {
  const days=c.days.length?c.days.map(n=>week[n-1]).join('、'):'每天'
  return c.clock_from||c.clock_to?days+' '+(c.clock_from||'00:00')+'–'+(c.clock_to||'23:59'):days
}
export function face(c:Campaign) {
  return c.id+' · 至 '+c.ends+(c.tier?' · '+c.tier:'')
}
export const activityName=(r:Campaign)=>r.name
export const couponValid=(c:Campaign)=>c.kind==='coupon'&&['active','scheduled'].includes(c.status)
