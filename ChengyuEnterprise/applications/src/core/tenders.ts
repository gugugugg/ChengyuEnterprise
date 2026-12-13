import { type Currency,fromMinor,toMinor } from './format'
import type { Charge } from './trade'

export interface Part {
  method:string
  amount:number|string
  reference:string
}

export function paymentLine(method:string,amount:number,unit:Currency):Part {
  return {method,amount:fromMinor(amount,unit),reference:''}
}

export function prepare(lines:Part[],currency:Currency,due:number) {
  const payments:Charge[]=lines.map(r=>({
    method:r.method,amount:toMinor(r.amount,currency),reference:r.reference.trim()||undefined,
  }))
  const collected=payments.reduce((a,p)=>a+p.amount,0)
  const by=(method:string)=>payments.reduce((s,p)=>p.method===method?s+p.amount:s,0)
  const payable=due-collected
  return {
    payments,collected,payable,cash:by('cash'),balance:by('balance'),
    change:Math.max(0,-payable),missing:Math.max(0,payable),
  }
}

export function fillRemaining(lines:Part[],index:number,due:number,unit:Currency) {
  const rest=lines.reduce((s,r,i)=>s+(index===i?0:toMinor(r.amount,unit)),0)
  lines[index].amount=fromMinor(Math.max(0,due-rest),unit)
}
