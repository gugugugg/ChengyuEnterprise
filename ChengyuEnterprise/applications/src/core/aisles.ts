import type { Product } from './catalog'
import type { Glossary } from './labels'

export const frequencies={
  previous:'相邻上期',week:'前一周',month:'上月',year:'上年同期',weekday:'上年同星期',
}
export const proposals:Glossary={
  draft:['拟定中',''], submitted:['待签发','orange'], confirmed:['已签发','teal'], completed:['已复盘','blue'],
}
export const checks:Glossary={
  open:['待处理','orange'],clear:['相符','teal'],done:['已签回','blue'],
}
export interface Stocking {
  variety:number
  facing:number
  units:number
}
export interface Fixture extends Stocking {
  code:string
  name:string
  floor:string
  area:string
  family:string|null
  location:string
  width:number
  tiers:number
  capacity:number
  active:number
  lead:string
  remaining:number
  saturated:boolean
  used_bp:number|null
}
export interface Path {
  source:string
  target:string
  steps:number
  one_way:number
}
export interface Floor {
  date:string
  aisles:Record<string,Fixture[]>
  summary:Stocking
  paths:Path[]
}
export interface Item {
  id:string
  sku:string
  fixture:string
  face:number
  depth:number
  units:number
  sequence:number
  pinned:number
  since:string
  through:string|null
  origin:string
  editor:string
  created:string
  batch:string|null
}
export interface Display extends Item {
  name:string
  category:string
  unit:string
  barcode:string
  brand:string
  sale_pack:number
  available_milli:number
  available_faces:number
}
export interface Position extends Stocking {
  product:Product
  items:(Item&{area:string;description:string;address:string;floor:string})[]
}
export interface Rack extends Fixture {
  date:string
  items:Display[]
}
export interface Route {
  path:string[]
  steps:number
  stops:{code:string;pick:string[];from_last:number;sum:number;location:string;title:string}[]
  missing:string[]
  arrived:boolean|null
}
export interface Visit {
  batch:string
  issues:number
  gap:number
}
export interface Inspection {
  id:string
  batch:string
  fixture:string
  recorded:string
  sku:string
  name:string
  unit:string
  expected:number
  gap:number
  units:number
  tag:number|null
  clerk:string
  issue:string|null
  state:string
  completion:string|null
  response:string|null
}
export interface Refill {
  units:number
  delivery:number
  cases:number
  short:number
}
export interface Restock {
  warehouse:string
  totals:Refill
  items:(Refill&{
    sku:string;name:string;pack:number;unit:string;available:number;pieces:number
    destinations:{fixture:string;units:number;check:string}[]
  })[]
  route:Route
}
export interface Move {
  sku:string
  name:string
  original:string
  destination:string
  face:number
  depth:number
  pair?:string|null
  pair_name?:string|null
  reason:string
  expected:number
  priority:number
}
export interface Advice extends Move {
  purchases:number
  distance:number
  proposed_steps:number
}
export interface Suggestion {
  items:Advice[]
  candidates:number
  deferred:Record<string,number>
  missing:{base:string;related:string;reason:string}[]
}
export interface Change extends Move {
  position:number
  category:string
  proposed_name:string
  active:number
  notes:string|null
  result:string|null
}
export interface Adjustment {
  id:string
  title:string
  stage:string
  effective:string
  sample_start:string
  sample_end:string
  author:string
  created:string
  signer:string|null
  decided:string|null
  comments:string|null
}
export interface Proposal extends Adjustment {
  conditions:{extra?:boolean;through?:string;release?:boolean}
  items:Change[]
  issues?:{position:number;sku:string;message:string}[]
  accepted?:number
  free?:Record<string,number>
}
interface Study {
  visits:number
  profit:number
  sales:number
  pairs:number
  exposure:number|null
  conversion:number|null
  pair_amount:number
  paired_margin:number
}
interface Observation {
  interval:{from:string;to:string}
}
export interface Impact {
  before:Observation
  after:Observation
  items:{
    sku:string;name:string;source:string;destination:string
    before:Study;after:Study;difference:Study
    change_bp:number|null;revenue_per_face:number|null
  }[]
  improved:number
  margin_difference:number
  summary?:string
  supervisor?:string
  at?:string
}
export function racks(floor?:Floor){
  return Object.values(floor?.aisles||{}).flat()
}
export function coordinates(code:string):[number,number]|undefined{
  const ends:Record<string,[number,number]>={P2:[190,50],P3:[590,50],IN:[90,538],P1:[390,538],OUT:[690,538]}
  if(code in ends)return ends[code]
  if(/^[A-D][1-4]$/.test(code))return [90+200*'ABCD'.indexOf(code[0]),438-(Number(code[1])-1)*96]
}
