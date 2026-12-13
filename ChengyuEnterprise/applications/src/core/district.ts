import { computed, type MaybeRefOrGetter, toValue } from 'vue'
import { BadgeCent, BookText, Boxes, ContactRound, type LucideIcon } from 'lucide-vue-next'
import { operator, shopId, storeName, stores, storeShort } from './station'
import { get, post, type Query } from './rpc'
import { money, numeric, qty, type Currency } from './format'
import { saveBlob } from './export'
import type { Glossary } from './labels'

export type Book = 'sales' | 'ledger' | 'inventory' | 'club'
export type Stage = 'draft' | 'open' | 'parallel' | 'central' | 'retired' | 'paused'
export interface Library {
  code: Book
  name: string
  icon: LucideIcon
  scope: string
  sample: string
  receiving: string
}
export const books: Library[] = [
  {code:'sales',name:'零售流水',icon:BadgeCent,scope:'本店',sample:'销售、退款、实收',receiving:'顾客服务台'},
  {code:'ledger',name:'会计凭证',icon:BookText,scope:'本店',sample:'凭证、分录、冲回',receiving:'财务室'},
  {code:'inventory',name:'仓库账',icon:Boxes,scope:'作业仓',sample:'仓卡、出入库和批号',receiving:'配送中心'},
  {code:'club',name:'会籍权益',icon:ContactRound,scope:'同币种',sample:'卡底、积分和储值',receiving:'会员部'},
]
export const stages:Glossary = {
  draft:['未开账',''], open:['已开账','blue'], parallel:['并行办理','teal'],
  central:['区域主办','green'], paused:['已暂停','orange'], retired:['已结束',''],
}
export const transitions:Record<Stage, Stage[]> = {
  draft:['retired'], open:['parallel','paused','retired'], parallel:['central','paused','retired'],
  central:['parallel','paused','retired'], paused:['open','parallel','central','retired'], retired:[],
}
export const stageAction:Record<Stage, string> = {
  draft:'登记', open:'恢复开账', parallel:'转并行办理', central:'转区域主办', paused:'暂停交接', retired:'结束本期',
}
export const progress:Glossary = {
  waiting:['待封装','orange'], packed:['已封装','blue'], prepared:['待投递','orange'],
  received:['已收件','blue'], sent:['待回执','blue'], posted:['已入账','green'],
  held:['暂挂','orange'], void:['已拆封',''], partial:['部分暂挂','orange'], skipped:['未入账',''],
}
export const pageTypes:Record<string,string> = {
  client:'会员卡底', sale:'销售小票', refund:'退款凭证', points:'积分流水', purse:'储值流水',
  stock:'库存卡', move:'收发单', voucher:'会计凭证',
}
export const volumes:Record<string,string> = {opening:'期初', changes:'日间增量', supplement:'补交'}
export const actions:Record<string,string> = {
  create:'登记', transition:'转交', book:'分册调整', capture:'采集', pack:'封袋', send:'投递', ack:'回执',
  confirm:'签收', supplement:'补交', review:'审核', compare:'会核', delegate:'主办通知', 'balance-review':'复阅',
  dispatch:'投递', receipt:'回执', receive:'收件', release:'拆封', duplicate:'副件', open:'开账',
}
export function bookName(code: string) {
  return books.find(s => s.code === code)?.name || code
}
export function shortName(code: string) {
  const shop = stores.value.find(s => s.id === code)
  return shop ? storeShort(shop) : storeName(code)
}
export function criteria(values:Query = {}) {
  return {store_id:shopId.value,...values}
}
export function current(values:MaybeRefOrGetter<Query> = {}) {
  return computed(() => criteria(toValue(values)))
}
export function read<T>(path:string, values:Query = {}) {
  return get<T>(path,criteria(values))
}
export function issue<T>(path:string, values:object = {}) {
  return post<T>(path, {store_id:shopId.value, operator:operator.value, ...values})
}
export function display(value:unknown, format:string, currency:Currency) {
  if (value == null || value === '') return '—'
  if (format === 'money') return money(Number(value),currency)
  if (format === 'quantity') return qty(Number(value))
  if (format === 'integer') return numeric(Number(value))
  if (typeof value === 'boolean') return value ? '是' : '否'
  return String(value)
}
export interface PackageFile { content:string; mime:string; name:string }
export function deliver(file:PackageFile) {
  const bytes=Uint8Array.from(atob(file.content), s=>s.charCodeAt(0))
  saveBlob(file.name,new Blob([bytes],{type:file.mime}))
}

export interface Run {
  id:string
  label:string
  store_id:string
  owner:string
  warehouse:string
  currency:Currency
  first_day:string
  as_of:string
  opened:string
  changed:string
  last_notice:number
  state:Stage
  notes?:string
  last_check?:string
}
export interface Stream {
  book:Book
  title:string
  state:string
  position:number
  collected_at?:string
  baseline:number
  sent:number
  signed:number
  signed_through:number
  latest_receipt?:string
}
export interface Handoff extends Run {
  entries:{book:Book; state:string; records:number}[]
  books:Stream[]
}
export interface Pending {
  items:{book:Book; start:number; latest:number; changes:number; kinds:Record<string,number>}[]
}
export interface Envelope {
  id:string
  run_id:string
  book:Book
  kind:string
  origin:string
  state:string
  actor:string
  created:string
  sent?:string
  receipt?:string
  confirmed?:string
  entries:number
  low_mark:number
  high_mark:number
  attempts:number
  explanation?:string
}
export interface Notice {
  seq:number
  book:Book
  kind:string
  ref:string
  batch:string
  position?:number
  day:string
  occurred:string
  state:string
  packet?:string
  send_count:number
  received?:string
  confirmed?:string
  flag?:string
  reason?:string
}
export interface Dispatch {
  collected:number
  prepared:number
  packets:number
  sent:number
  posted:number
  held:number
}
export interface RegisterStep {
  seq:number
  book?:Book
  action:string
  prior?:Stage
  current?:Stage
  actor:string
  occurred:string
  note?:string
  reference?:string
}

export function components(run:Handoff, book:Book, stage:string) {
  return run.entries.filter(e=>e.book===book && e.state===stage)
    .reduce((n,x)=>n+x.records,0)
}

export function coverage(run?:Handoff) {
  const result={posted:0, sealed:0, waiting:0, returned:0, total:0}
  if (run) {
    for (const row of run.entries) {
      if (row.state==='posted') result.posted+=row.records
      else if (row.state==='waiting') result.waiting+=row.records
      else if (row.state==='held') result.returned+=row.records
      else result.sealed+=row.records
      result.total+=row.records
    }
  }
  return result
}
