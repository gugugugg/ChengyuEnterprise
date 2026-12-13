import { doc,type Page } from '@/core/rpc'
import { type Glossary } from '@/core/labels'
import { type Currency,fromMinor,qty } from '@/core/format'
import { saveSheet } from '@/core/export'
import { warehouseName } from '@/core/station'

export const methods:Record<string,string>={
  daily:'日均',weekday:'星期权重',level_trend:'水平趋势',intermittent:'间歇需求',
}
export const signals:Glossary={
  urgent:['紧缺','red'],supplier:['待核供方','orange'],late:['进货逾期','red'],
  capped:['已封顶','teal'],initial:['首批','blue'],short_life:['短保','orange'],
}
export const stages:Glossary={
  draft:['待议',''],submitted:['待审','orange'],approved:['已签','blue'],
  issued:['已交采购','teal'],partial:['部分发出','purple'],finished:['办结','green'],cancelled:['撤回',''],
}

export interface Demand {
  sku:string
  name:string
  unit:string
  weighted:number
  category:string
  bin:string
  cost:number
  supplier:string
  supplier_name:string
  on_hand_milli:number
  blocked_milli:number
  reserved_milli:number
  reorder_milli:number
  vendor_currency:Currency
  shelf_days:number
  available_milli:number
  issued_milli:number
  on_order_milli:number
  late_milli:number
  delivery:string
  policy:{
    method:string
    history_days:number
    lead_days:number
    review_days:number
    trend_bp:number
    safety_bp:number
    season_bp:number
    pack_milli:number
    face_milli:number
  }
  advice_milli:number
  amount:number
  markers:string[]
  due_days:number
  coverage_milli:number
  need_milli:number
  closing_milli:number
  difference_milli:number
  history_length:number
}
export interface Advice extends Page<Demand> {
  as_of:string
  totals:{requested:number;positive:number;urgent:number;quantity_milli:number;value:number;late_milli:number}
  suppliers:{id:string;name:string;value:number;qty_milli:number;items:number;minimum:number;remaining:number;exempt:boolean}[]
}
export interface PlanningDetail extends Demand {
  source:{id:string;title:string}[]
  stores:string[]
  as_of:string
  planning:{
    lead_need:number
    cycle_need:number
    safety:number
    presentation:number
    zero_days:number
    missing_days:number
    history:{date:string;sold:number|null;normalized:number;included:boolean}[]
    calendar:{date:string;baseline:number;seasonal:number;inbound:number;running:number}[]
  }
}
export interface Scenario {
  name:string
  method:string
  advice_milli:number
  amount:number
  arrival:string
  need_milli:number
  gap:number
  cover_days:number
  safety:number
}
export interface Review {
  id:string
  name:string
  stage:string
  warehouse_id:string
  as_of:string
  currency:Currency
  author:string
  supervisor:string|null
  ceiling:number|null
  created:string
  updated:string
  approved:string|null
  reason:string|null
  items:number
  edits:number
  revision:number
  signed_amount:number|null
}

export interface PlanRow {
  position:number
  sku:string
  name:string
  unit:string
  category:string
  current_milli:number
  available_milli:number
  incoming_milli:number
  suggested_milli:number
  planned_milli:number
  issued_milli:number
  remaining_milli:number
  price:number
  supplier:string
  from_warehouse:string
  pack_milli:number
  expected:string
  amount:number
  edited:boolean
  explanation:string|null
  packs:number
  source:'purchase'|'transfer'
  selection:'include'|'ignore'
  reference:string
  detail:Demand
}
export interface Plan extends Review {
  stage_name:string
  lines:PlanRow[]
  remaining:number
  totals:{
    items:number
    included:number
    adjusted:number
    quantity_milli:number
    issued_milli:number
    remainder_milli:number
    purchase:number
    transfer:number
    total:number
    suppliers:number
  }
  batches:{
    key:string;name:string;source:string;details:number[];short_by:number;freight_by:number;expected:string
    items:number;quantity_milli:number;total:number
  }[]
  movements:{id:string;reference:string;kind:string}[]
}

export function planDoc(plan:Review,op?:string) {
  return doc('planning/reviews',plan.id,op)
}

export function party(row:PlanRow) {
  if(row.source==='transfer') return warehouseName(row.from_warehouse)
  return row.supplier===row.detail.supplier?row.detail.supplier_name:row.supplier
}

export function planCsv(plan:Plan) {
  saveSheet(plan.name+'_'+plan.id,[
    '计划单号','版本','序号','货号','商品','可用','在途','系统建议','本次订量','单位','每件规格','件数','交期','供货方式',
    '供应方','币种','单价','金额','选用','已下发','剩余','修改说明',
  ],plan.lines.map(r=>[
    plan.id,plan.revision,r.position,r.sku,r.name,r.available_milli/1000,r.incoming_milli/1000,r.suggested_milli/1000,
    r.planned_milli/1000,r.unit,qty(r.pack_milli)+r.unit,r.packs,r.expected,r.source==='transfer'?'调拨':'采购',
    party(r),plan.currency,fromMinor(r.price,plan.currency),fromMinor(r.amount,plan.currency),r.selection==='include'?'是':'否',
    r.issued_milli/1000,r.remaining_milli/1000,r.explanation,
  ]))
}
