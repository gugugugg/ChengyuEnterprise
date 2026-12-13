import { money, numeric, type Currency } from './format'
import type { Glossary } from './labels'

export const subjects:Record<string,string>={
  item:'商品',member:'会籍',vendor:'供应商',campaign:'活动',
}
export const transfer:Glossary={
  draft:['待封卷',''], sealed:['已封卷','blue'], delivering:['递送中','purple'],
  checking:['待复核','orange'],issued:['已核发','green'],void:['已撤回','red'],
}
export const verdicts:Glossary={
  new:['新建','blue'],same:['未变',''],check:['待核','orange'],
  join:['并号','teal'],amend:['修订','green'],skip:['留原簿',''],
}
export const marks:Record<string,string>={
  collect:'登记',amend:'修订',seal:'封卷',sent:'投递',deliver:'递送',assent:'会签',
  withdraw:'撤回',issue:'核发',join:'并号',skip:'留原簿',new:'新建',check:'复核',
}
export const numberTypes:Record<string,string>={
  barcode:'条码',package:'包装',local:'本店',card:'卡号',phone:'电话',account:'往来号',
  member:'会员',vendor:'供应商',campaign:'活动',sku:'货号',code:'编码',source:'原号',
}
export const columns:Record<string,string>={
  name:'名称',brand:'品牌',supplier:'供应商',category:'品类',unit:'单位',sku:'货号',
  barcode:'条码',barcodes:'对照条码',price:'售价',cost:'进价',retail:'零售',tax_bp:'税率‱',
  weighted:'计重',active:'上柜',status:'状态',origin:'产地',region:'区域',scale_plu:'秤号',
  aliases:'别号',external_code:'外码',id:'编号',tier:'会籍',member_id:'会员号',mobile:'手机',
  card_no:'卡号',joined:'入会日',home_store:'入会门店',birthday:'生日',points:'积分',
  balance:'储值',grade:'等级',supplier_id:'供应商号',terms:'账期',contact:'联系人',phone:'电话',
  address:'地址',currency:'币种',contracts:'合同',start_date:'起日',end_date:'讫日',
  discount_bp:'折扣‱',kind:'类型',amount:'金额',starts:'启用',ends:'结束',message:'说明',
  size:'规格',sale_pack:'销售包装',shelf_days:'保质天数',created_on:'建档日',list_price:'牌价',
  codes:'副码',scheduled:'后续变价',ratio:'换算倍数',words:'说明',fold:'折扣',source:'来源',
  first:'起始编号',last:'终止编号',numbers:'指定编号',q:'检索词',assortment:'门店品组',
  code:'编码',channel:'渠道',factor:'倍率',local_no:'本店编号',source_no:'原编号',
  object_id:'中心号',revision:'版次',effective:'生效日',ref_key:'归档依据',
}
export type Sheet=Record<string,unknown>
export type Delta=Record<string,{old?:unknown;new?:unknown}>
export function separate(text:string) {
  return text.split(/[,，、\s]+/).map(t=>t.trim()).filter(Boolean)
}
export const currencyFields=new Set(['price','cost','balance','amount','retail','value_minor','list_price'])
export function fieldText(field:string,value:unknown,unit:Currency):string {
  if(value==null||value==='')return '—'
  if(typeof value==='number')return currencyFields.has(field)?money(value,unit,true):numeric(value)
  if(typeof value==='boolean')return value?'是':'否'
  if(Array.isArray(value))return value.map(item=>fieldText(field,item,unit)).join('、')
  if(typeof value==='object')return Object.entries(value).map(([k,v])=>(columns[k]||k)+' '+fieldText(k,v,unit)).join('　')
  return String(value)
}

export interface Format {
  profile:string
  name:string
  family:string
  encoding:string
  columns:[string,string][]
  separator:string
  dates:string
}
export interface Preview {
  profile:string
  count:number
  items:{line:number;source:Sheet;record:Sheet}[]
}
export interface Exported {
  profile:string
  count:number
  encoding:string
  size:number
  data:string
}
export interface Book {
  id:string
  family:string
  source:string
  title:string
  as_of:string
  label?:string
  file_name?:string
  status:string
  collector:string
  collected_at:string
  expected:number
  part_rows:number
  sealed_at?:string
  submitted_at?:string
  confirmed_at?:string
  confirmed_by?:string
  notes?:string
}
export interface RecordBook extends Book {
  criteria:Sheet
  parts:{part_no:number;begin_line:number;end_line:number;received:number;updated_at?:string}[]
  history:{
    seq:number
    kind:string
    line_no?:number
    clerk:string
    occurred_at:string
    description:string
    original?:string
    amended?:string
  }[]
  central?:{
    state:string; planned:number; received:number; pending:number
    counts:{outcome:string;flag:string;n:number}[]
  }
}
export interface BookRow {
  line_no:number
  source_no:string
  title:string
  body:Sheet
  source_sheet?:Sheet
}
export interface CheckRow {
  seq:number
  line_no:number
  source_no:string
  source_title:string
  ref_key:string
  outcome:string
  flag:string
  comment_text?:string
  destination?:number
  base_revision?:number
  checked_by?:string
  checked_at?:string
  local_no?:string
  registered_title?:string
  revision?:number
}
export interface IssueRow extends CheckRow {
  body:Sheet
  proposal:Sheet
  changes?:Delta
  registered?:Subject&{body:Sheet}
  related:Subject[]
  opinions:{no:number;action_name:string;operator:string;discussed:string;memo:string;target?:number}[]
}
export interface Catalogue {
  families:{family:string;objects:number;active:number;recent:string;amended:number}[]
  last_release:number
  identities:{source:string;family:string;numbers:number;objects:number}[]
  open:{id:string;title:string;state:string;planned:number;received:number}[]
}
export interface Subject {
  object_id:number
  family:string
  title:string
  ref_key:string
  local_no:string
  state:string
  revision:number
  effective:string
  last_batch:string
}
export interface Alias {
  assignment:number
  channel:string
  token:string
  display_text:string
  factor:number
  starts:string
  ends?:string
  origin:string
  issuer:string
  local_no:string
  title:string
  object_id:number
}
export interface Dossier extends Subject {
  body:Sheet
  identities:{source:string;source_no:string;first_batch:string;current_batch:string}[]
  aliases:Alias[]
  editions:{revision:number;batch_id:string;effective:string;editor:string;changed_at:string;reason:string}[]
}
export interface Comparison {
  current:Sheet
  previous?:Sheet
  changes:Delta
}
export interface Resolved {
  object_id:number
  channel:string
  factor:number
  display_text:string
  origin:string
  starts:string
  ends?:string
  local_no:string
  body:Sheet
  revision:number
  effective:string
}
export interface Distribution {
  no:number
  kind:string
  family:string
  document:string
  effective:string
  publisher:string
  ready_at:string
  object_id:number
  revision:number
  local_no:string
  body:Sheet
}
export const releaseNames:Record<string,string>={
  new:'新建档案',amend:'修订资料',join:'并号',alias:'添加对照',retire:'停用对照',register:'核发',
}
export const masterStates:Glossary={
  active:['在用','green'],inactive:['停用',''],frozen:['冻结','orange'],closed:['已关闭',''],
  expired:['已截止',''],draft:['拟定','blue'],published:['已发布','green'],open:['有效','green'],
}
