import { fromMinor, money, type Currency } from './format'
import { storeName } from './station'
import { type Glossary } from './labels'
import type { ColumnSpec } from './export'

export const streams:Record<string,string>={
  retail:'营业牌价',treasury:'资金清算',buying:'采购订货',report:'合并报表',
}
export const fields:Record<string,string>={
  net:'净额',sales:'销售额',refunds:'退回',tickets:'销售笔数',refund_count:'退款笔数',
  tax:'税额',discount:'优惠',cost:'销售成本',exchange_rate:'结算汇率',
  rate_id:'牌价单',rate_date:'牌价日期',pending:'待上传单据',
  cny_net:'折合净额',cny_sales:'折合销售',cny_refunds:'折合退回',cny_tax:'折合税额',
  cny_cost:'折合成本',
}
export const statuses:Glossary={
  published:['已发布','green'],draft:['草稿',''],withdrawn:['已撤回','orange'],superseded:['已替换',''],
}
export const calculation:Record<string,string>={
  closing:'月末牌价',daily:'逐日折算',average:'期间均价',
}
export const activity:Record<string,string>={
  draft:'首次编制',confirm:'财务确认',refresh:'重新计算',cancel:'作废',reopen:'重开',
}
export interface Rate {
  id:string
  date:string
  region:string
  base:'CNY'
  currency:Currency
  rate:string
  bid:string
  ask:string
  stream:string
  source:string
  source_ref:string|null
  batch:string|null
  author:string
  issued:string
  status:string
  reason:string|null
  version:number
}
export interface Board {
  currency:Currency
  date:string
  region:string
  stream:string
  rates:(Rate & {name:string; carried:boolean})[]
}
export interface RateDetail extends Rate {
  history:Pick<Rate,'id'|'version'|'issued'|'author'|'source'|'rate'|'status'|'reason'>[]
  documents:Pick<Statement,'id'|'store_id'|'status'|'month'|'net'|'cny_net'>[]
}
export interface MoneyResult {
  source:Currency
  target:Currency
  source_rate:string
  target_rate:string
  source_ref:string
  target_ref:string
  date:string
  side:string
  market:string
  rate:string
  amount:number
  booked:number
  cash:number
  adjustment:number
  fee:number
  charged:number
  retained:number
  credited:number
}
export interface BatchConversion {
  balance:number
  currency:Currency
  fees:number
  lines:(MoneyResult & {line:number; ref:string; balance:number})[]
  summary:{currency:Currency; amount:number; rows:number; credited:number; fees:number}[]
}
export interface ReportingAmounts {
  cny_sales:number
  cny_refunds:number
  cny_net:number
  cny_tax:number
  cny_cost:number
}
interface Measures extends ReportingAmounts {
  tickets:number
  sales:number
  discount:number
  refunds:number
  net:number
  tax:number
  cost:number
  exchange_rate:string
}
export interface SettlementDay extends Measures {
  day:string
  quote_id:string
  variance:number
  credits?:number
  refund_count?:number
}
export interface SettlementChannel {
  method:string
  received:number
  change:number
  paid_back:number
  credits:number
  tenders:number
  net:number
  cny_net:number
}
export interface StoreTotals extends Measures {
  store_id:string
  month:string
  currency:Currency
  cutoff:string
  regional_date:string
  rate_date:string
  rate_id:string
  method:string
  refund_count:number
  pending:number
  difference:number
}
export interface Estimate extends StoreTotals {
  days:SettlementDay[]
  channels:SettlementChannel[]
  translated_by_day:ReportingAmounts
  translated_by_month:ReportingAmounts
}
export interface Statement extends StoreTotals {
  id:string
  revision:number
  status:'draft'|'confirmed'|'cancelled'
  note:string|null
  reason:string|null
  created_at:string
  computed_at:string
  confirmed_at:string|null
  confirmed_by:string|null
  operator:string
  exported:number
}
interface Difference {
  item:string
  actual:number
  expected:number
  variance:number
}
export interface StatementDetail extends Statement {
  days:SettlementDay[]
  channels:SettlementChannel[]
  differences:Difference[]
  history:{seq:number; operator:string; action:string; memo:string|null; moment:string}[]
  translated_by_day:ReportingAmounts
  margin:number
  cny_margin:number
}
export interface LiveComparison {
  id:string
  equal:boolean
  changes:{field?:string;day?:string;original:string|number|SettlementDay|null;live:string|number|SettlementDay|null}[]
  stored:string
  now:string
}
export interface SettlementReceipt {
  id:string
  operator:string
  day:string
  created_at:string
  currency:Currency
  net:number
  tax:number
  kind:string
  shift_id:string
  source:string
  member_id:string|null
  original:string
  base_net:number
}

export function comparisonAmount(raw:string|number|SettlementDay|null,column:string|undefined,unit:Currency) {
  if (raw===null) return '—'
  if (typeof raw==='object') return money(raw.net,unit)+' / '+money(raw.cny_net,'CNY')
  if (typeof raw==='string'||column==='pending'||column==='tickets'||column==='refund_count') return String(raw)
  return column?.startsWith('cny_')?money(raw,'CNY'):money(raw,unit)
}

export const statementColumns:ColumnSpec<Statement>[]=[
  ['单号',s=>s.id],['机构',s=>s.store_id],['门店',s=>storeName(s.store_id)],
  ['月份',s=>s.month],['截止日',s=>s.cutoff],['折算方式',s=>calculation[s.method]],['原币',s=>s.currency],
  ['汇率',s=>s.exchange_rate],['原币净额',s=>fromMinor(s.net,s.currency)],
  ['折合人民币',s=>fromMinor(s.cny_net,'CNY')],['逐日差异',s=>fromMinor(s.difference,'CNY')],
  ['状态',s=>({draft:'草稿',confirmed:'已确认',cancelled:'已取消'})[s.status]],
  ['版本',s=>s.revision],['编制人',s=>s.operator],['确认人',s=>s.confirmed_by],['确认时间',s=>s.confirmed_at],
]

export const rateColumns:ColumnSpec<Rate>[]=[
  ['牌价单',r=>r.id],['日期',r=>r.date],['地区',r=>r.region],['用途',r=>streams[r.stream]],
  ['币种',r=>r.currency],['汇率',r=>r.rate],['买入',r=>r.bid],['卖出',r=>r.ask],
  ['版本',r=>r.version],['状态',r=>statuses[r.status][0]],['来源',r=>r.source],
  ['原始单号',r=>r.source_ref],['经办人',r=>r.author],['录入时间',r=>r.issued],
]
