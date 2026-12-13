import { type Currency,money,numeric,qty,percent,fromMinor } from './format'
import { saveSheet } from './export'

export interface Period {
  from:string
  to:string
  days:number
}
export interface Figures {
  sales:number
  refunds:number
  tax:number
  gross:number
  discount:number
  tickets:number
  cost:number
  refund_count:number
  members:number
  return_milli:number
  qty_milli:number
  quantity:number
  net:number
  ex_tax:number
  margin:number
  average:number|null
  margin_bp:number|null
  discount_bp:number|null
  return_bp:number|null
  share_bp:number|null
}
export interface SalesPoint extends Figures {
  date:string
  active:number
}
export interface Branch extends Figures {
  store_id:string
  name:string
  region:string
  format:string
  currency:Currency
  open_days:number
  warehouse_id:string
  cny_sales:number
  cny_refunds:number
  cny_cost:number
  cny_net:number
  cny_margin:number
  cny_tax:number
  previous:number
  previous_cny:number
  change:number
  growth_bp:number|null
  local_growth_bp:number|null
  daily_cny:number|null
  rank:number
}
export interface Region extends Figures {
  region:string
  name:string
  previous:number
  growth_bp:number|null
}
export interface Network extends Period {
  currency:Currency
  group:string
  mode:string
  comparison:Period
  rows:Branch[]
  regions:Region[]
  trend:SalesPoint[]
  previous_trend:SalesPoint[]
  totals:Figures&{growth_bp:number|null;active:number}
  previous:Figures
}
export interface TrendValue {
  label:string
  value:number|null
}
export interface SalesRow extends Figures {
  name:string
  code:string
}
export interface SalesReport extends Period {
  title:string
  size:number
  currency:Currency
  store_id:string
  group:string
  rows:SalesRow[]
  totals:Figures
}
export interface Dimensions {
  dimensions:{id:string;name:string;chronological:boolean;goods:boolean}[]
  methods:Record<string,string>
  sources:Record<string,string>
  departments:{name:string;code:string;buyer:string}[]
}
export interface Delta {
  current:number
  previous:number
  variance:number
  growth_bp:number|null
}
export interface Comparison {
  current:Period
  previous:Period
  group:string
  currency:Currency
  rows:{code:string;name:string;previous_code:string|null;measures:Record<string,Delta>}[]
  totals:Record<string,Delta>
}
export interface Reading {
  id:string
  business_date:string
  created_at:string
  operator:string
  source:string
  member_id?:string
  sale_id:string
  position:number
  sku:string
  name:string
  qty_milli:number
  cost:number
  amount:number
  tax:number
}
export interface CrossTable extends Period {
  currency:Currency
  vertical:string
  horizontal:string
  measure:string
  rows:{code:string;name:string;values:(number|null)[];total:number|null}[]
  columns:{code:string;name:string;total:number|null}[]
  total:number|null
}
export const comparisons:Record<string,string>={
  previous:'上期',month:'上月同期',year:'去年同期',weekday:'去年同周',week:'上周同期',
}
export const indicators:Record<keyof Figures,string>={
  sales:'收款额',refunds:'退款额',net:'净销售额',gross:'原价金额',discount:'优惠额',cost:'成本',
  tax:'税额',margin:'毛利',ex_tax:'未税净额',tickets:'交易笔数',members:'会员交易',
  refund_count:'退货笔数',qty_milli:'销售数量',return_milli:'退货数量',quantity:'净销量',
  average:'客单价',share_bp:'销售占比',discount_bp:'折扣率',return_bp:'退款率',margin_bp:'毛利率',
}
export type Metric=keyof typeof indicators
export const summaryKeys:Metric[]=['net','tickets','average','margin']
export const compareKeys:Metric[]=['net','sales','refunds','tax','margin','tickets','quantity','cost','discount','average']
export const rankKeys:Metric[]=['net','sales','refunds','tickets','quantity','cost','margin','average','margin_bp']
const counts=new Set(['tickets','members','refund_count'])
function quantityField(k:string) {
  return k.endsWith('_milli')||k==='quantity'
}
export function reportNumber(v:number|null,key:string,currency:Currency='CNY',symbol=false) {
  if(v==null) return '—'
  if(key.endsWith('_bp')) return percent(v)
  if(counts.has(key)) return numeric(v)
  if(quantityField(key)) return qty(v)
  return money(v,currency,symbol)
}
export function reportExport(v:number|null,key:string,currency:Currency='CNY') {
  if(v==null) return ''
  if(key.endsWith('_bp')) return (v/100).toFixed(2)+'%'
  if(counts.has(key)) return v
  if(quantityField(key)) return String(v/1000)
  return fromMinor(v,currency)
}
export function briefNumber(v:number,key:string,currency:Currency='CNY') {
  const n=Number.parseFloat(String(reportExport(v,key,currency)))
  if(Math.abs(n)>=100000000) return numeric(n/100000000)+'亿'
  if(Math.abs(n)>=10000) return numeric(n/10000)+'万'
  return numeric(n)+(key.endsWith('_bp')?'%':'')
}
export function rate(now:number|null,then:number|null) {
  if(now==null||!then) return null
  return Math.round(10000*(now-then)/Math.abs(then))
}
export function changeText(bp:number|null) {
  return bp==null?'—':(bp>0?'+':'')+percent(bp)
}
export function branchExport(data:Network) {
  saveSheet('门店排行_'+data.from+'_'+data.to,[
    '名次','门店编号','门店','区域','币种','本币净销售额','人民币净销售额','上期折合人民币',
    '增长','交易笔数','营业天数','人民币毛利','人民币退回','销售占比',
  ],data.rows.map(r=>[
    r.rank,r.store_id,r.name,r.region,r.currency,fromMinor(r.net,r.currency),fromMinor(r.cny_net,'CNY'),
    fromMinor(r.previous_cny,'CNY'),percent(r.growth_bp),r.tickets,r.open_days,
    fromMinor(r.cny_margin,'CNY'),fromMinor(r.cny_refunds,'CNY'),percent(r.share_bp),
  ]))
}
