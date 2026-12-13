import { computed,onMounted,onBeforeUnmount,provide,inject,type InjectionKey,type Ref } from 'vue'
import { workstation,shop,depotStore,operator } from './station'
import { doc,get,post } from './rpc'
import type { Glossary } from './labels'
import { saveBlob } from './export'
import { useRead } from './lists'
import { money,qty,type Currency } from './format'

export const jobStore=computed(()=>workstation.role==='warehouse'?depotStore.value:shop.value)
export const workQuery=()=>({store_id:jobStore.value.id})
export const workForm=()=>({...workQuery(),operator:operator.value})
export const workPost=<T>(path:string,body:object={})=>post<T>(path,{...workForm(),...body})
export type Cell=string|number|boolean|null
export type RecordLine=Record<string,Cell>
export interface TypeCard {
  kind:string
  title:string
  lane:string
  priority:number
  unit:string
  document:string
}
export interface Job {
  id:string
  store_id:string
  kind:string
  title:string
  lane:string
  status:string
  step:string
  priority:number
  attempt:number
  operator:string
  batch?:string
  due_at?:string
  created_at:string
  started_at?:string
  finished_at?:string
  changed_at:string
  review?:string
  progress:number
  repeats:number
  output_name?:string
  error?:string
  worker?:string
}
export interface JobDetail extends Job {
  note?:string
  params:Record<string,unknown>
  source:string
  schedule?:string
  callback?:string
  result?:{document_id?:string;count?:number;sample?:RecordLine[]}
  dependencies:{id:string;title:string;status:string;priority:number;policy:string}[]
  history:{id:number;phase:string;state:string;operator:string;happened:string;note?:string;attempt:number}[]
  runs:{id:string;started:string;finished?:string;agent:string;state:string;consumed?:number;error?:string}[]
  documents:JobDocument[]
}
export interface JobLane {
  id:string
  title:string
  mode:string
  capacity:number
  counts:Record<string,number>
  last_work?:string
  latest_error?:string
  permissions:number
  slots:{station:string;task?:string;activity:string;completed:number;failed:number;live:boolean}[]
}
export interface Overview {
  day:string
  total:number
  waiting:number
  active:number
  complete:number
  attempts:{agent:string;n:number;duration:number;longest:number;rejected:number}[]
}
export interface JobDocument {
  id:string
  task:string
  name:string
  format:string
  kind:string
  creator:string
  created_at:string
  version:number
  rows:number
  bytes:number
  note?:string
}
export interface Published {
  name:string
  document:string
  source:string
  publisher:string
  changed:string
  kind:string
  version:number
  rows:number
  format:string
  bytes:number
}
export interface ReportPreview extends JobDocument {
  filename:string
  headers:[string,string][]
  items:RecordLine[]
  total:number
}
export interface Review {
  id:string
  task:string
  store_id:string
  status:string
  title:string
  summary:{headings?:string[];fields?:string[];count?:number;sample?:RecordLine[];document_id?:string}
  issued:string
  actor?:string
  decision?:string
  handled?:string
  memo?:string
}
export interface Notice {
  seq:number
  task:string
  kind:string
  owner:string
  desk:string
  emitted:string
  state:string
  body:{title:string;status:string;error?:string;count:number;completed:string;document_id?:string}
}
export const jobStates:Glossary={
  queued:['排队中','blue'],running:['执行中','teal'],done:['已完成','green'],
  failed:['执行失败','red'],cancelled:['已撤销',''],partial:['部分失败','orange'],
  waiting:['待复核','orange'],handled:['已处理','green'],new:['未读','blue'],read:['已读',''],
  review:['待复核','orange'],dependency:['等待前置','orange'],
}
export const phases:Record<string,string>={
  queued:'入队',ready:'待派工',accepted:'已领取',read:'读取业务',prepared:'准备交接',review:'主管复核',
  reviewed:'已复核',publish:'发布',complete:'已完成',move:'调整计划',depend:'增加前置',detach:'移除前置',
  retry:'重试',failed:'失败',cancelled:'取消',stopped:'已终止',dependency:'等待前置',idle:'空闲',held:'等候派工',
  running:'执行中',paused:'暂停',waiting:'等待',writing:'写入',prepare:'准备中',blocked:'等待前置',
}
export const laneModes:Record<string,string>={auto:'自动派工',manual:'手动派工',pause:'暂停'}
export const cycles:Record<string,string>={once:'单次',day:'按天',business:'营业日',week:'每周',month:'按月',minutes:'按分钟'}
export const week=['一','二','三','四','五','六','日']
const amounts=new Set('price old_price cost net sales tax discount refunds amount total gross margin fee commission paid received original payment_amount reverse_amount balance charge base change refunded remaining debit credit accepted_cost rejected_cost value tenders approved difference opening expected actual over_short'.split(' '))
export function reportValue(value:Cell,key:string,currency:Currency,kind?:string) {
  if(value==null) return '—'
  if(typeof value==='boolean') return value?'是':'否'
  if(typeof value==='number') {
    if(key.endsWith('_milli')||key==='lots') return qty(value)
    if(key==='delta') return kind==='write_off'?qty(value):money(value,currency)
    if(amounts.has(key)) return money(value,currency)

  }
  return String(value)
}
export async function downloadReport(key:string) {
  const info=await get<{content:string;filename:string}>(doc('work/documents',key,'download'),workQuery())
  const bytes=Uint8Array.from(atob(info.content),c=>c.charCodeAt(0))
  saveBlob(info.filename,new Blob([bytes],{type:'application/octet-stream'}))
}

interface WorkSpace {
  types:Ref<TypeCard[]|undefined>
  lanes:Ref<JobLane[]|undefined>
  laneName:(id:string)=>string
  typeName:(key:string)=>string
  job:(id:string)=>void
  document:(id:string)=>void
  review:(job:string)=>void
  refresh:()=>void
}
const key:InjectionKey<WorkSpace>=Symbol('work')
export function setupWork(actions:Pick<WorkSpace,'job'|'document'|'review'|'refresh'>) {
  const catalog=useRead<TypeCard[]>('work/types',workQuery)
  const board=useRead<JobLane[]>('work/lanes',workQuery)
  const service={
    ...actions,types:catalog.data,lanes:board.data,
    laneName:(id:string)=>board.data.value?.find(r=>r.id===id)?.title||id,
    typeName:(id:string)=>catalog.data.value?.find(r=>r.kind===id)?.title||id,
  }
  provide(key,service)
  return {...service,catalog,board}
}
export const useWork=()=>inject(key)!
export function followJob(refresh:()=>void,when:()=>boolean) {
  let clock:number
  onMounted(()=>{
    clock=window.setInterval(()=>{
      if(document.visibilityState==='visible'&&when()) refresh()
    },3600)
  })
  onBeforeUnmount(()=>window.clearInterval(clock))
}
