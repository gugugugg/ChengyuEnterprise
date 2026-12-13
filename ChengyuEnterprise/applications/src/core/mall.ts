import type { Glossary } from './labels'
import { numeric, type Currency } from './format'
import type { Sheet } from './register'

export const units:Record<string,string>={
  shop:'专厅',stall:'档口',island:'中岛',service:'服务柜',display:'展台',kiosk:'小亭',counter:'专柜',
}
export const progress:Glossary={
  vacant:['空铺','green'],shared:['分租','teal'],full:['满租','blue'],
  applied:['申请中','orange'],reserved:['已预留','blue'],operating:['营业中','green'],
  withdrawn:['已撤回',''],leaving:['离场中','orange'],ended:['已退铺',''],
  draft:['待签','orange'],signed:['已签约','green'],returned:['已退回','red'],
  checking:['点验中','blue'],closed:['已交清','teal'],cancelled:['已撤销',''],
  agreed:['相符','green'],dispute:['待协商','red'],settled:['已协商','teal'],read:['已抄表','blue'],
  pending:['待点',''],open:['待核','orange'],valid:['生效','green'],expired:['已止',''],
  active:['有效','green'],approved:['已核准','green'],review:['待复核','orange'],
}
export const handovers:Record<string,string>={enter:'入场',check:'中期点验',leave:'离场'}
export const targets:Record<string,string>={sku:'货号',brand:'品牌',category:'品类',supplier:'供应商'}
export const accounts:Record<string,string>={bank:'银行',cash:'现金',card:'结算卡',transfer:'转账'}
export const termNames:Record<string,string>={
  commission_bp:'扣率‱',hold_bp:'留存‱',payment_days:'账期',hold_days:'返还日数',service_bp:'服务费‱',
  monthly_fee:'月租',minimum_sales:'月保底销售',top_up_bp:'补扣率‱',billing_group:'计租组',
  minimum:'最低扣款',maximum:'最高扣款',counter:'柜号',contract_number:'合同号',seller:'商户',
  start:'起日',end:'讫日',ref:'签约单',label:'招牌',plan:'方案',active:'启用',sequence:'版次',
  include_tax:'按含税额',ignore_refunds:'扣费忽略退款',net_credit:'负数抵扣',bank_days:'银行工作日',
  cycle:'周期',month_day:'结算日',reserve_start:'留存起算',ceiling_held:'留存上限',pricing:'计价方式',
}
export function sqm(value?:number){
  return value==null?'—':numeric(value/100)
}
export function period(from:string,to?:string){
  return from+' 至 '+(to||'长期')
}
export interface Right {
  id:string
  unit:string
  tenant:string
  trade_name:string
  external_code:string
  starts:string
  ends?:string
  space:number
  status:string
  countersign?:string
  agreement?:string
  memo?:string
  handler:string
  store_id:string
}
export interface Unit {
  code:string
  floor:string
  zone:string
  name:string
  kind:string
  area:number
  frontage?:number
  location:string
  line_leader:string
  start_date:string
  end_date?:string
  facilities:string[]
}
export interface Shopfront extends Unit {
  leases:Right[]
  occupied:number
  available:number
  state:string
  brands:string[]
  utilization_bp:number
}
export interface Capacity {
  units:number
  total_area:number
  assigned:number
  available:number
  counters:number
  empty:number
}
export interface Plan {
  date:string
  rows:Shopfront[]
  floors:(Capacity&{floor:string;utilization_bp:number})[]
  totals:Capacity
}
export interface Offer extends Unit {
  available:number
  excess:number
  occupied_bp:number
  neighbours:number
}
export interface Calendar {
  unit:Unit
  first:string
  last:string
  leases:Right[]
  segments:{from:string;to:string;days:number;assigned:number;free:number;tenants:{id:string;title:string;area:number}[]}[]
  leased_area_days:number
  free_area_days:number
  occupied_bp:number
  available:number
}
export interface Tenant {
  id:string
  name:string
  alias:string
  registration:string
  category:string
  base_currency:Currency
  group_code:string
  address?:string
  legal_name?:string
  opened:string
  ended?:string
  contact:string
  phone?:string
  status:string
  collector:string
  minimum:number
  combine:number
  hold:number
  shops:number
  counters:number
}
export interface BankOrder {
  id:string
  currency:Currency
  channel:string
  account_name:string
  reference:string
  bank?:string
  branch?:string
  valid_from:string
  valid_to?:string
  state:string
  applicant:string
  signer?:string
  signed?:string
  comment?:string
}
export interface Enterprise extends Omit<Tenant,'counters'> {
  destinations:BankOrder[]
  terms:{accounts:Record<string,string>;approved:boolean;stop_payments:boolean}
  counters:Right[]
}
export interface Lease extends Right {
  floor:string
  zone:string
  line_leader:string
  enterprise:string
}
export interface LeaseBook extends Lease {
  legal:string
  alias:string
  contact:string
  total_area:number
  location:string
  location_name:string
  contracts:Terms[]
  assignments:Assignment[]
  handover:Inspection[]
}
export interface Assignment {
  id:string
  lease:string
  effective:string
  expires?:string
  kind:string
  value:string
  source?:string
  priority:number
  share_bp:number
  status:string
  operator:string
  notes?:string
}
export interface Award {
  sku:string
  name:string
  category:string
  brand:string
  matches:(Assignment&{trade_name:string;external_code:string})[]
  awarded:{lease:string;rule_id:string;counter:string;tenant:string;contract:string;share_bp:number}[]
  share_bp:number
  self_bp:number
  collision:boolean
  date:string
}
export interface Terms {
  id:string
  revision:number
  reference:string
  starts:string
  ends?:string
  plan:string
  status:string
  approved?:string
  signed?:string
}
export interface Contract extends Terms {
  lease:string
  profile:string
  currency:Currency
  prepared:string
  created:string
  note?:string
  trade_name:string
  terms:Sheet
  effective:Sheet
}
export interface Tariff {
  code:string
  title:string
  commission_bp:number
  hold_bp:number
  delay:number
  hold_days:number
  minimum:number
}
export interface Inspection {
  id:string
  lease:string
  kind:string
  status:string
  effective:string
  notified:string
  operator:string
  received?:string
  completed?:string
  notes?:string
}
export interface Fixture {
  id:string
  kind:string
  name:string
  unit:string
  agreed?:number
  actual?:number
  damage:number
  state:string
  notes?:string
}
export interface Handover extends Inspection {
  items:Fixture[]
  todo:number
  damage:number
}
export const dailyState:Glossary={
  pending:['待签回','orange'],approved:['已签回','green'],returned:['已退回','red'],
  withdrawn:['已冲销',''],reversed:['已冲销',''],replaced:['已改报',''],
  same:['相符','green'],missing:['漏报','red'],additional:['多报','red'],changed:['不符','orange'],
  duplicate:['重复','red'],different:['不符','orange'],
}
export const equipment:Record<string,string>={classic:'老式柜机',current:'现行柜机'}
export interface SalePart {
  ticket:string
  counter:string
  lease:string
  contract:string
  tenant:string
  operator:string
  rule_id:string
  source:string
  sku:string
  action:string
  net:number
  cost:number
  tax:number
  discount:number
  original:string
  at:string
}
export interface Turnover extends SalePart {
  name:string
  day:string
  unit:string
  line:number
  quantity:number
  share_bp:number
}
export interface Teller extends SalePart {
  folio:string
  row_no:number
  qty_milli:number
  description:string
  posting:number
  seq:number
  status:string
}
export interface Split {
  ticket:string
  date:string
  amount:number
  allocated:number
  assigned:{line:number;lease:string;rule_id:string;tenant:string;counter:string;contract:string;share_bp:number;amount:number}[]
  settlements:Teller[]
}
export interface Turn {
  sales:number
  refunds:number
  tickets:number
  cost:number
  tax:number
  net:number
  quantity:number
  commission:number
  retention:number
  payable:number
}
export interface Entry extends Turn {
  seq:number
  counter:string
  tenant:string
  contract:string
  lease:string
  return_tickets:number
  trade_name:string
  company:string
}
export interface Estimate extends Entry {
  brand:string
  estimate:Record<string,number>
  variance:number
  hold_bp:number
  commission_bp:number
}
export interface Day {
  date:string
  edition:string
  counters:number
  totals:Turn&{estimated:number;difference:number;service:number}
  rows:Estimate[]
}
export interface Folio {
  id:string
  business_date:string
  cycle:number
  edition:string
  origin:string
  counter_group:string
  status:string
  title:string
  creator:string
  created:string
  signer?:string
  decided?:string
  response?:string
  notes?:string
  counters:number
  net:number
}
export interface Summary extends Folio {
  original?:string
  vouchers:string[]
  rows:Entry[]
  totals:Turn
}
export interface Review {
  lines:{
    row:number;contract:string;lease:string;tenant:string;counter:string;reported:number
    estimate:Record<string,number>;difference:Record<string,number>
  }[]
  totals:{reported:number;payable:number;difference:number;differences:number;retention:number;fee:number}
  detail:{row:number;agrees:boolean;differences:Sheet}[]
  duplicates:Sheet[]
}
export interface DailyCheck {
  days:number
  counts:Record<string,number>
  rows:{date:string;lease:string;state:string;folios:string[];reported:Turn;till:Turn;differences:Turn}[]
}
export const chargeNames:Record<string,string>={goods:'货款',retention:'质保留存',cost:'费用',service:'服务费'}
export interface Balance {
  tenant:string
  name:string
  balance:number
  obligations:number
  deductions:number
  paid:number
  offset:number
  open:number
  frozen:number
  payable:number
  debit:number
  retention:number
  overdue:number
  book:number
  book_deposit:number
  variance:number
  allocated:number
  unallocated:number
}
export interface Obligation {
  id:string
  tenant:string
  lease:string
  contract:string
  counter:string
  currency:Currency
  kind:string
  origin:string
  source:string
  position:number
  posted:string
  issued:string
  due:string
  releases?:string
  amount:number
  account:string
  note?:string
  blocked:number
  status:string
  book:string
  enterprise:string
}
export interface Age {
  seller:string
  ref:string
  maturity:string
  age:number
  amount:number
  pending:number
  balance:number
  band:string
}
export interface Releases {
  ref:string
  seller:string
  counter:string
  contract:string
  source:string
  issued:string
  held:number
  due:string
  remaining:number
  ready:number
  restricted:number
  stopped:boolean
  period:string
}
export interface Schedule {
  lines:Releases[]
  schedule:{period:string;ready:number;restricted:number;balance:number;orders:number}[]
}
export interface History {
  ref:string
  issued:string
  source:string
  kind:string
  counter:string
  memo:string
  due:string
  maturity:string
  amount:number
  offset:number
  frozen:number
  deduction:number
  remaining:number
  net:number
  stopped:boolean
}
export const accountActions:Record<string,string>={
  approve:'核准指示',return:'退回修改',cancel:'注销指示',
}
