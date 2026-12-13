import type { Currency } from './format'
import type { Glossary } from './labels'
import type { PackageFile } from './district'

export const faces:Record<string,string>={shelf:'标准夹条',paper:'纸卡套',double:'双栏夹条'}
export const measures:Record<string,string>={piece:'件',kg:'千克',jin:'500克','100g':'100克',pack:'组'}
export const editions:Record<string,string>={local:'门店售价',desk:'柜组册',scale:'秤台下载价'}
export const offers:Record<string,string>={
  standard:'正常',special:'促销',member:'会员',clear:'清货',pause:'摘牌',external:'外制',
}
export const sources:Record<string,string>={
  counter:'柜组',portable:'机读卡',reissue:'重编',walk:'巡签',night:'值班室',
}
export const states:Glossary={
  draft:['待复核','orange'],approved:['已核准','teal'],returned:['退回','red'],
  on_air:['送签中','blue'],withdrawn:['已撤回',''],partial:['部分写入','orange'],
  completed:['已完成','green'],cancelled:['已撤销',''],written:['已写入','teal'],
  waiting:['待恢复','orange'],posted:['待领','purple'],failed:['未写入','red'],
  open:['未发出',''],active:['在途','blue'],
}
export const inspections:Glossary={
  open:['待处理','orange'],closed:['已交回','teal'],pending:['未巡',''],
  agreed:['相符','teal'],changed:['已制单','blue'],referred:['已转办','purple'],
  resolved:['已核实','green'],
}
export const marks:Record<string,string>={
  sku:'货号',price:'基价',unit:'单位',alternate:'副栏价',currency:'币种',title:'品名',tail:'附注',
  missing:'缺签',inactive:'停售',barcode:'条码',visible:'显隐',ink:'色带',crossed:'划线价',
  removed:'已摘',binding:'换签位',product:'换货',rate:'调价',recent:'已有新版',
  paper:'纸签价',number:'签位号',nominal:'实显价',article:'机上货号',
}
export const motion:Record<string,string>={
  entry:'接入',amend:'调整',bind:'装夹条',reassign:'换货',leave:'摘下',cell:'换电',
  prepare:'编版',approve:'核准',return:'退回',withdraw:'撤销',copy:'领签',broadcast:'下发',
  reset:'重启',inspect:'巡签',refer:'转办',resolve:'核实',close:'交回',
}
export function position(addr:number) {
  return String(Math.floor(addr/100)).padStart(3,'0')+'-'+String(addr%100).padStart(2,'0')
}
export function remarks(items:string[]){
  return items.map(k=>marks[k]||k).join('、')
}
export interface Fixture { code:string; name:string; floor:string; area:string; location:string }
export interface Floor { aisles:Record<string,Fixture[]> }
export interface Movement {
  id:number; stamp:string; address?:number; kind:string; operator:string; document?:string
  memo?:string; previous:unknown; current:unknown
}
export interface Counts {
  sockets:number; blanks:number; battery_low:number; retained:number; awaiting:number
  orders:number; planned:number; differences:number; published:number
}
export interface BoxOverview extends Counts {
  code:string; name:string; channel:number; fixture:string; connected:number; generation:number
  latest?:string; last_appointment?:string; newest?:string
}
export interface Control { day:string; rows:BoxOverview[]; totals:Counts }
export interface Plan {
  day:string; total:number; pending:number
  items:{panel:string; pieces:number; products:number; prices:number; addresses:number[]; error?:string}[]
}
export interface Box {
  code:string; name:string; fixture:string; network:string; cabinet:number; channel:number; first:number
  face:string; bundle:number; workers:number; palette:number; trace:number; printer:string
  schedule:string; signoff:number; battery:number; desk:string; busy:number; generation:number
  operator:string; connected:number; updated:string; total:number; connected_labels:number
  sheets:number; blank:number; battery_low:number; products:number; replies_due:number
  items:Strip[]
}
export interface PriceLine {
  sku:string; title:string; currency:Currency; price:number; alternate:number; unit:string
}
export interface Screen extends PriceLine {
  crossed:number; printing:number; serial:number; number:number; address:number; marks:number
  tail:string; ink:number; day:string; visible:boolean; figure:string; other:string
}
export interface Strip {
  panel:string; address:number; sku:string; name:string; location:string; place:string; capacity:number
  face:string; unit:string; package_milli:number; edition:string; stock:string; heading:string
  tail:string; voltage:number; active:number; binding:number; operator:string; updated:string
  image?:Screen; booklet?:string; seen?:string; low:boolean
}
export interface Binding extends Strip {
  outstanding:{ticket:string; booklet:string; sku:string; state:string; issued:string}[]
  labels:{
    booklet:string; sku:string; display:number; amount:number; outcome:string
    position:number; compiled:string; generation:number
  }[]
}
export interface Model {
  sku:string; price:number; unit:string; face:string; title:string; reference:number; additional:number
  tail:string; first_day:string; last_day:string; package_milli:number
}
export interface Markup {
  address:number; article:string; sku:string; barcode:string; supply:string; source:string
  listed:number; expected:number; price:number; method:string; changed:string[]; price_change:boolean
}
export interface Artwork extends Markup { form:Model; image:Screen; previous?:Screen }
export interface Preview {
  panel:string; currency:Currency; day:string; generation:number; pieces:number; missing:number[]
  changed:number; price_changes:number; articles:number; items:Artwork[]; low:number[]
}
export interface Order {
  id:string; panel:string; store_id:string; title:string; day:string; compiled:string; issuer:string
  origin:string; template?:string; generation:number; pieces:number; price_changes:number
  caption?:string; original?:string; status:string; signer?:string; signature?:string; finding?:string
  started?:string; finished?:string; successes:number; exceptions:number; updated:string
}
export interface Letter {
  booklet:string; position:number; address:number; binding:number; sku:string; amount:number
  display:number; listed:number; method:string; outcome:string; instruction?:string; last_memo?:string
  prior?:Screen; desired:Model; source:Markup; samples:Screen; film?:Screen
}
export interface Booklet extends Order { items:Letter[]; cycles:Run[]; currency:Currency }
export interface Comparison {
  day:string; changes:number
  items:{position:number; address:number; sku:string; current?:string; rate?:string; issues:string[]
    price?:number; amount:number; price_change?:number; valid:boolean}[]
}
export interface Proof {
  id:string; day:string; pages:number; pieces:number; incorrect:number
  rows:{
    position:number; address:number; sku:string; title:string; unit:string
    price:number; basis:number; screen:number; paper?:number; display?:number
    differences:string[]; consistent:boolean
  }[]
}
export interface Paper extends PackageFile {
  bytes:number; pages:number; count:number; check:Preview
  items:{address:number; sku:string; amount:number; second?:number; price:number; currency:Currency
    visible:boolean; title:string; unit:string; tail:string}[]
}
export interface Run {
  id:string; started:string; ended?:string; operator:string; mode:string; total:number; status:string
  sequence:number; sent:number; held:number; failed:number
}
export interface Ticket {
  ticket:string; cycle:string; booklet:string; panel:string; address:number; place:number
  ordinal:number; page:number; coming:number; slot:number; printer:number; sku:string
  device?:Screen; state:string; issued:string; arrived?:string; signature?:string; memo?:string
}
export interface Delivery extends Run {
  panel:string; booklet:string; memo?:string; rows:Ticket[]
  stats:{pages:number; changed:number; waits:number; greatest:number; retired:number; ribbon:number; emitted:number}
  route:{channel:number; bundle:number; workers:number; trace:boolean}
}
export interface Walk {
  id:string; opened:string; panel:string; fixture:string; operator:string; business_day:string
  purpose:string; notes?:string; inspected:number; matched:number; differences:number
  skipped:number; closed?:string; signer?:string; status:string
}
export interface Reading {
  address:number; sku:string; barcode:string; source:string
  listed:{name:string; price:number; active:boolean; screen:number}
  expected:PriceLine; machine?:Screen; observed?:Partial<Screen>; phase:string; defects:string[]
  gap?:number; employee?:string; inspected?:string; memo?:string; remedy?:string
  reassigned?:string; resolved?:string
}
export interface Survey extends Walk {
  items:Reading[]; faults:Record<string,number>; phases:Record<string,number>; currency:Currency
}
export interface Sample {
  day:string; items:Reading[]; total:number; matched:number; faults:Record<string,number>
}
