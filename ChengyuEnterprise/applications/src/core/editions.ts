import type { Glossary } from './labels'
import type { Sheet } from './register'

export const stages:Glossary={
  active:['领用中','green'],retired:['停用',''],waiting:['待收件','orange'],
  collecting:['收卷中','blue'],collected:['待装订','purple'],installed:['已装订','green'],
  declined:['已退件','red'],accepted:['已签收','teal'],withdrawn:['已撤回',''],
  sent:['已寄件','blue'],ready:['已备妥','blue'],delivered:['已送达','teal'],
}
export const desks:Record<string,string>={
  front:'前台',club:'顾客中心',service:'总台',office:'营业处',purchase:'采购部',
}
export function deskTitle(code:string) {
  return desks[code]?desks[code]+' · '+code:code
}
export interface Desk {
  desk:string
  family:string
  title:string
  state:string
  activated:string
  last_release:number
  last_packet?:string
  installed?:string
  operator:string
}
export interface Signed {
  id:string
  pack:string
  decision:string
  records:number
  tokens:number
  signed_by:string
  signed_at:string
  dispatched_at?:string
  comment?:string
}
export interface DeskStatus extends Desk {
  stock:{editions:number;objects:number;earliest?:string;latest?:string}
  tokens:number
  receipts:Signed[]
  central?:{
    confirmed_no:number
    last_packet?:string
    last_ack?:string
    updates:{kind:string;entries:number;objects:number;first_no:number;last_no:number}[]
    pending:Sheet[]
  }
}
export interface Packet {
  id:string
  desk:string
  family:string
  kind:string
  title:string
  created_at:string
  low_mark:number
  high_mark:number
  parts:number
  entries:number
  tokens:number
  state:string
  registered:string
  installed?:string
  receipt?:string
  ack_at?:string
  operator:string
  note?:string
}
export interface Dispatch {
  id:string
  desk:string
  family:string
  kind:string
  created_at:string
  sender:string
  title:string
  low_mark:number
  high_mark:number
  part_size:number
  entries:number
  state:string
  delivered?:string
  accepted?:string
  operator?:string
  receipt_no?:string
  note?:string
}
export interface Cover extends Packet {
  delivery:{part:number;arrived:string;n:number;aliases:number}[]
  remaining:number
  arrived:number
  filed:number
  returns:Signed[]
}
export interface Check {
  records:number
  tokens:number
  missing:number
  omitted:number
  received_rows:number
  received_tokens:number
  remaining_parts:number
  row_gap:number
  code_gap:number
}
export interface Card {
  object_id:number
  local_no:string
  revision:number
  release_no:number
  pack:string
  starts:string
  body:Sheet
}
export interface Leaf extends Card {
  part:number
  line_no:number
  aliases:Sheet[]
}
export interface Local extends Card {
  desk:string
  family:string
  section:string
  name:string
  state:string
}
export interface SearchResult extends Local {
  channel:string
  printed:string
  factor:number
  origin:string
  assignment:number
}
export interface Printed {
  assignment:number
  object_id:number
  channel:string
  token:string
  printed:string
  factor:number
  starts:string
  ends?:string
  origin:string
  pack:string
}
export interface Copies {
  object_id:number
  editions:Local[]
  aliases:Printed[]
}
