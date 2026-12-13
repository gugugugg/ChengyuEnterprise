import { doc,get } from './rpc'
import type { Glossary } from './labels'
import { type Currency,numeric,money,qty,joinText } from './format'
import { shopId } from './station'

export interface Member {
  id:string
  name:string
  phone:string
  email?:string
  store_id:string
  favorite_store:string
  region:string
  currency:Currency
  tier:string
  points:number
  balance:number
  lifetime_spend:number
  lifetime_visits:number
  joined_at:string
  updated_at?:string
  last_sale?:string
  birthday?:string
  status:string
  merged_into?:string
  source:string
  note?:string
  opt_in:number
}
export interface IdentityCard {
  number:string
  kind:string
  opened:string
  status:string
  closed?:string
  successor?:string
  remark?:string
}
export interface Address {
  id:string
  member_id:string
  name:string
  phone:string
  region:string
  city:string
  street:string
  postcode?:string
  label:string
  preferred:number
}
export interface Profile extends Member {
  cards:IdentityCard[]
  coupon_count:number
  next_expiry?:string
  addresses:Address[]
}
export interface Tier {
  name:string
  threshold:number
  discount_bp:number
}
export interface TierHistory {
  tier:string
  next?:Tier
  to_next:number
  records:{
    id:string
    old_tier:string
    tier:string
    start:string
    until:string
    reason:string
    created_at:string
  }[]
}
export interface MemberTotals {
  store_id:string
  from:string
  to:string
  customers:number
  acquired:number
  points:number
  balance:number
  active:number
  tickets:number
  shoppers:number
  total:number
  club_sales:number
  member_tickets:number
  member_returns:number
  member_net:number
  penetration_bp:number
}
export interface CustomerActivity {
  visits:{store_id:string;visits:number;total:number;last_visit:string}[]
  categories:{category:string;amount:number;quantity_milli:number;tickets:number}[]
  frequent:{sku:string;name:string;times:number;qty_milli:number;amount:number}[]
  from:string
  to:string
  currency:Currency
  returns:number
  tickets:number
  visiting_days:number
  sales:number
  savings:number
  points_used:number
  net:number
}
export interface AccountEntry {
  id:string
  member_id:string
  store_id:string
  kind:string
  delta:number
  balance:number
  reason:string
  ref:string
  created_at:string
  operator:string
  expiry?:string
  method?:string
  currency?:Currency
  voucher_id?:string
}
export interface PointAging {
  points:number
  until:string
  expiring:number
  batches:{expiry:string;amount:number}[]
}
export interface Coupon {
  code:string
  member_id:string
  promotion_id:string
  name:string
  threshold:number
  amount:number
  expires:string
  starts:string
  category?:string
  sku?:string
  status:string
  issued_at:string
  store_id:string
  used_at?:string
  order_id?:string
}
export interface Award {
  id:string
  name:string
  sku:string
  product:string
  unit:string
  required:number
  extra:number
  qty_milli:number
  starts:string
  ends:string
  stock:number
  limit_per_member:number|null
  store_id:string
  enabled:number
}
export interface Redemption {
  id:string
  name:string
  sku:string
  award:string
  member_id:string
  pieces:number
  points:number
  extra:number
  movement:string
  status:string
  created_at:string
  operator:string
  warehouse:string
  completed?:string
}
export interface Household {
  id:string
  title:string
  owner_id:string
  shared:number
  available:number
  note?:string
  members:{
    member_id:string
    name:string
    tier:string
    points:number
    relation:string
    status:string
    allowance:number|null
    joined:string
  }[]
}

export const tierNames=['普通','银卡','金卡','铂金']
export const memberStatus:Glossary={
  active:['正常','green'],frozen:['已冻结','orange'],merged:['已合并',''],
}
export const cardStatus:Glossary={
  active:['有效','green'],lost:['已挂失','orange'],replaced:['已换卡',''],closed:['已注销',''],
}
export const sources:Record<string,string>={
  counter:'门店',legacy:'卡表导入',online:'线上',migration:'历史迁入',
}
export const journalKinds:Record<string,string>={
  opening:'期初',topup:'充值',withdraw:'退款',reversal:'撤销充值',adjust:'人工调整',
  payment:'结算',sale:'消费',refund:'售后返还',earn:'消费赠分',spend:'积分抵扣',
  redeem:'兑换礼品','cancel-award':'取消兑礼',expire:'积分失效',share:'家庭转出',receive:'家庭转入',
  'merge-credit':'合并转入','merge-debit':'合并转出',
}
export const cardKinds:Record<string,string>={plastic:'实体卡',mobile:'电子卡',virtual:'电子卡',legacy:'历史卡'}
export const memberName=(r:Member)=>r.name+'　'+r.tier
export const memberInfo=(r:Member)=>joinText([r.id,r.phone])
export const memberRight=(r:Member)=>numeric(r.points)+' 分'
export const walletAmount=(r:Member)=>money(r.balance,r.currency,true)
export const awardDetail=(r:Award)=>joinText([r.product,qty(r.qty_milli)+r.unit])
export function profile(id:string) {
  return get<Profile>(doc('members',id),{store_id:shopId.value})
}
export function identify(number:string) {
  return get<Profile>('club/identify',{number,store_id:shopId.value})
}
