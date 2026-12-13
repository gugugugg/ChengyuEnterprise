import type { Glossary } from './labels'
import type { Currency } from './format'
import type { Page } from './rpc'
import { read, deliver, type PackageFile } from './district'

export const categories:Record<string,string>={
  sale:'营业小票',refund:'退货单',invoice:'开票记录',voucher:'会计凭证',movement:'仓库收发',shift:'交班单',
}
export const films:Glossary={
  selected:['已选件','orange'],prepared:['待封卷','blue'],sealed:['已封卷','teal'],
  shelved:['在柜','green'],out:['借出','purple'],withdrawn:['已撤卷',''],
}
export const marks:Record<string,string>={
  reversed:'冲销',client:'顾客',cross:'异地',online:'线上',adjustment:'调整',
  cancelled:'作废',contains_tax:'含税',prior_day:'跨日',shift_end:'交班',
}
export const sections:Record<string,string>={
  catalog:'机内卡',frame:'分页接续',net:'汇总',print:'印文',titles:'题签',books:'营业簿',central:'总目',
}
export const purposes:Record<string,string>={original:'营业留存联',finance:'会计联',counter:'柜面副联'}
export const models:Record<string,string>={
  workroom:'财务室双栏',micro:'柜台微缩卷',jacket:'门店插片袋',silver:'银萍半栏机',east:'东湾营业档案机',
}
export const registerStates:Glossary={
  received:['待签收','orange'],listed:['已列册','green'],returned:['已退回','red'],
  superseded:['已有新册',''],suspended:['暂停','purple'],cancelled:['撤回',''],retired:['注销',''],
}
export const usage:Glossary={
  requested:['待核发','orange'],issued:['调阅中','teal'],withdrawn:['已撤回',''],
  declined:['已退回','red'],returned:['已交还','green'],
}
export const directions:Record<string,string>={
  assemble:'选件',prepare:'缩印',rescan:'重新取件',seal:'封卷',withdraw:'撤卷',store:'上架',transfer:'移柜',
  unfile:'移出',retain:'延长封存',release:'解除封存',assess:'复阅',lend:'外借',issue:'签发',
  extend:'续借',request:'申请调阅',view:'调阅',return:'归还',decline:'退回',print:'打印',
  duplicate:'复印',location:'更正位置',evidence:'交会核',attach:'补证',acknowledge:'领回执',
  cancel_request:'撤回调阅',return_issue:'交回调阅联',publish:'送总目',capture:'采集',
}

export function sizes(bytes:number) {
  if(bytes>=1048576) return (bytes/1048576).toFixed(2)+' MB'
  return bytes>=1024 ? (bytes/1024).toFixed(1)+' KB' : bytes+' B'
}
export function bounds(first:string,last:string) {
  return first===last ? first : first+' 至 '+(first.slice(0,4)===last.slice(0,4)?last.slice(5):last)
}
export function leaves(page:number,span:number) {
  return !page?'—':span>1?page+'–'+(page+span-1):String(page)
}
export const serial=(n:number)=>String(n).padStart(6,'0')
export async function download(url:string,format?:string) {
  deliver(await read<PackageFile>(url,{format}))
}

export interface Model {
  name:string
  code:string
  edition:number
  line_width:number
  encoding:string
  layout:{ height:number; columns:number; separate_day:boolean; separate_series?:boolean }
}
export interface MachineList {
  items:Model[]
  purposes:Record<string,string>
  orders:Record<string,string>
  kinds:Record<string,string>
}
export interface Values { amount:number; tax:number; qty_milli:number; currency:Currency }
export interface Category extends Values {
  kind:string
  title:string
  documents:number
  first_day:string
  last_day:string
}
export interface Slip extends Values {
  reference:string
  kind:string
  parent?:string
  title:string
  operator:string
  occurred:string
  day:string
  status:string
  subject:string
  marks:string[]
  client?:string
  shift?:string
}
export interface Selection extends Page<Slip> {
  categories:{title:string;kind:string;amount:number;tax:number;count:number}[]
}
export interface IndexSlip extends Slip {
  serial:number
  volume:string
  branch:string
  template:string
  box:string|null
  box_slot:number|null
  label:string
  row_count:number
  leaf:number
  span:number
  address:number
  caption:string
}
export interface Roll {
  id:string
  label:string
  branch:string
  warehouse:string
  currency:Currency
  edition:number
  template:string
  encoding:string
  purpose:string
  state:string
  order_by:string
  line_width:number
  scope:{kinds:string[];references:string[];author?:string;shift?:string;after?:string;through?:string}
  format:{columns:number;height:number}
  start_date:string
  end_date:string
  section:string
  hold_until?:string
  created:string
  creator:string
  sealed?:string
  keeper:string
  origin?:string
  originals:number
  leaves:number
  frames:number
  payload_bytes:number
  net:number
  tax:number
  box?:string
  box_slot?:number
  box_title?:string
  shelf_location?:string
  notes:string
}
export interface Film extends Roll {
  categories:Category[]
  access:{status:string;requests:number;copies:number}[]
  catalogue?:{issue_no:string;edition:number;confirmed?:string;summary:Catalogue}
  assessments:Inspection[]
  events:{id:number;event:string;occurred:string;actor:string;branch:string;reference?:string;notes?:string}[]
}
export interface Card extends Values {
  number:number
  kind:string
  store:string
  reference:string
  parent:string
  time:string
  day:string
  issue_day:string
  marks:string[]
  lines:number
  offset:number
  bytes:number
  leaf:number
  span:number
}
export interface Frame {
  serial:number
  leaf:number
  lane:number
  frame:number
  start_row:number
  start_line:number
  line_count:number
  resume:number
  next:number
}
export interface FullSlip extends Slip {
  volume:string
  serial:number
  frames:Frame[]
  links:{kind:string;reference:string;label:string;position:number}[]
  card?:Card
  text?:string[]
  caption?:string
  payload:Record<string,unknown>
}
export interface Leaf {
  leaf:number
  volume:string
  starts:number
  ends:number
  first_day:string
  last_day:string
  entries:number
  qty_milli:number
  refunded:number
  tax:number
  net:number
  lines:number
  blank:number
  continued:number
}
export interface Microfiche extends Leaf {
  items:(Frame&{reference:string;title:string;caption:string;text:string[]})[]
  title:string
  currency:Currency
  total:number
  layout:{height:number;columns:number;width:number;top:number;bottom:number}
}
export interface Slide extends Values {
  requested:number
  number:number
  reference:string
  text:string[]
  address:number
  leaf:number
  column:number
  length:number
}
export interface Projection {items:Slide[];total?:number;label?:string}

export interface Inspection {
  id:string
  volume:string
  observed:string
  clerk:string
  rows:number
  differences:number
  remarks:string
}
export interface Variance {
  position:number
  serial:number
  field:string
  reference:string
  category:string
  recorded:string
  actual:string
}
export interface Check extends Inspection {
  label:string
  currency:Currency
  terms:Record<string,string>
  sections:string[]
  summary:{groups:{category:string;title:string;checked:number;differences:number}[]}
}
export interface Catalogue {
  code:string
  volume:string
  version_no:number
  home:string
  label:string
  section?:string
  currency:Currency
  edition:number
  model:string
  purpose:string
  start_day:string
  through:string
  submitted:string
  sender:string
  signed?:string
  signed_by?:string
  net:number
  tax:number
  paper_net:number
  paper_tax:number
  box?:string
  slot?:number
  hold_until?:string
  leaves:number
  originals:number
  bytes_used:number
  gap:number
  status:string
  borrowed?:number
  memo:string
}
export interface Registered extends Catalogue {
  tax_gap:number
  history:{serial:number;kind:string;user_name:string;changed:string;note:string;new_status:string}[]
  parts:{kind:string;entries:number;amount:number;tax:number;first_page:number;last_page:number}[]
  versions:{code:string;status:string;submitted:string;version_no:number}[]
  issues:{notice:string;outlet:string;reader:string;issued:string;status:string;impressions:number}[]
}
export interface CentralSlip {
  serial_no:number
  home:string
  volume:string
  label:string
  folder:string
  trading_day:string
  actual_day:string
  clock_time:string
  kind:string
  model:string
  parent?:string
  reference:string
  currency:Currency
  amount:number
  tax:number
  units:number
  first_page:number
  pages:number
  box?:string
  slot?:number
}
export interface RequestInfo {
  volume:string
  label:string
  source:string
  related?:string
  folder?:string
  serials:number[]
  references:string[]
}
export interface Borrower {
  id:string
  volume:string
  store_id:string
  branch:string
  reader:string
  label:string
  currency:Currency
  source:string
  opened:string
  reason:string
  related?:string
  reply?:string
  status:string
  issued?:string
  reviewer?:string
  expires?:string
  returned?:string
  originals:number
  copies:number
  view_count:number
  print_count:number
  edition?:string
  acknowledged?:string
  pending_since?:string
  first_slip:string
}
export interface Chosen {
  position:number
  serial:number
  reference:string
  leaf:number
  span:number
  label:string
  kind:string
  amount:number
  tax:number
  day:string
  ordered:number
}
export interface Loan extends Borrower {
  items:Chosen[]
  overdue:boolean
  note?:string
  summary:{documents:number;pages:number;sheets:number[];net:number;tax:number;billed:number;posted:number}
  mirror?:Notice
  actions:{line:number;event:string;position?:number;occurred:string;operator:string;store_id:string;job?:string;copies?:number;memo?:string}[]
}
export interface Notice {
  notice:string
  origin:string
  outlet:string
  folder:string
  issued:string
  reader:string
  label:string
  volume:string
  currency:Currency
  amount:number
  status:string
  originals:number
  pages:number
  impressions:number
  expires?:string
}
export interface Cabinet {
  id:string
  store_id:string
  title:string
  location:string
  custodian:string
  current_limit:number
  assigned:number
  issued:number
  in_stock:number
  available:number
  closed_at?:string
  created_at:string
  counted_at?:string
  notes?:string
}
export interface Position extends Roll {
  slot:number
  ticket?:string
  borrower?:string
  due?:string
  issue_no?:string
}
export interface StockCheck {
  id:string
  carried_out:string
  clerk:string
  expected:number
  counted:number
  issued:number
  named:number
  missing:number
  misplaced:number
  extra:number
  notes:string
}
export interface Box extends Cabinet {
  items:Position[]
  positions:number[]
  originals:number
  leaves:number
  overdue:number
  checks:StockCheck[]
  exchanges:Change[]
}
export interface Change {
  id:string
  volume:string
  happened:string
  action:string
  before_box?:string
  before_slot?:number
  after_box?:string
  after_slot?:number
  custodian:string
  label?:string
  notes?:string
}
export interface Ticket {
  id:string
  volume:string
  label:string
  box_name:string
  box_slot:number
  location:string
  purpose:string
  authorized_by:string
  borrower:string
  receiving?:string
  left_at:string
  due:string
  days_due:number
  returned?:string
  condition?:string
}
export interface Hold {
  id:string
  reason:string
  docket?:string
  raised:string
  issued_by:string
  prior?:string
  extended_to?:string
  handler?:string
  resolution?:string
  released?:string
}
export interface Custody {
  volume:string
  box?:Cabinet
  slot?:number
  state:string
  hold_until?:string
  tickets:Ticket[]
  holds:Hold[]
  custody:Change[]
}
