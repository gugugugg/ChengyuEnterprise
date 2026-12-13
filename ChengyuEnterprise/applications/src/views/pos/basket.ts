import { computed,ref,shallowRef,watch } from 'vue'
import { post } from '@/core/rpc'
import { profile,type Member } from '@/core/club'
import { type Product,storeForm } from '@/core/catalog'
import { shopId } from '@/core/station'
import { type Quote,type SaleItem } from '@/core/trade'
import { errorMessage,showError } from '@/core/notices'

export type Source='touch'|'item'|'pack'|'scale'|'manual'|'take'
export interface Goods extends SaleItem {
  key:number
  product:Product
  discount_bp:number
  memo:string
  source:Source
  pack:number
  label?:string
}
export interface Customer {
  id:string
  name:string
  phone:string
  balance:number
  points:number
  currency:Member['currency']
  tier:string
}
export interface SaleInput {
  lines:SaleItem[]
  store_id:string
  member_id?:string
  coupon?:string
  points:number
  operator:string
}
export interface Readout {
  product:Product
  quantity:number
  source:Source
  count?:number
  label?:string
}
export interface Pending {
  member?:Customer
  items:Goods[]
  coupon:string
  points:number
}
type Restore = {
  title:string
  selected:number
}&({items:Goods[]}|{increment:number;key:number})
export function baseAmount(line:Goods) {
  return Math.round(line.product.price*line.qty_milli/1000)
}
export function asCustomer(r:Member):Customer {
  return {
    id:r.id,name:r.name,phone:r.phone,tier:r.tier,balance:r.balance,currency:r.currency,points:r.points,
  }
}
export function orderLines(lines:Goods[]):SaleItem[] {
  return lines.map(r=>({sku:r.sku,qty_milli:r.qty_milli,discount_bp:r.discount_bp}))
}

export function useBasket() {
  const storage='cy.sale.'+shopId.value
  const saved=sessionStorage.getItem(storage)
  const initial:Pending=saved?JSON.parse(saved):{items:[],points:0,coupon:''}
  const items=ref<Goods[]>(initial.items)
  const member=shallowRef<Customer|undefined>(initial.member)
  const coupon=ref(initial.coupon)
  const points=ref(initial.points)
  const selected=ref(initial.items.at(-1)?.key||0)
  let serial=Math.max(0,...items.value.map(i=>i.key))
  const history=shallowRef<Restore>()
  const current=computed(()=>items.value.find(i=>i.key===selected.value))
  const empty=computed(()=>!items.value.length)
  const count=computed(()=>items.value.reduce((n,r)=>r.product.weighted?n+1:n+r.qty_milli/1000,0))
  const gross=computed(()=>items.value.reduce((n,r)=>n+baseAmount(r),0))
  const warnings=computed(()=>{
    const order=new Map<string,{item:Product;quantity:number}>()
    for(const r of items.value) {
      const state=order.get(r.sku)||{item:r.product,quantity:0}
      state.quantity+=r.qty_milli
      order.set(r.sku,state)
    }
    return Array.from(order.values()).filter(r=>r.quantity>r.item.stock_milli)
  })
  const payload=computed<SaleInput>(()=>({
    ...storeForm(),member_id:member.value?.id,coupon:coupon.value||undefined,
    points:points.value,lines:orderLines(items.value),
  }))
  const quote=shallowRef<Quote>()
  const problem=ref('')
  const computing=ref(false)
  let ticket=0

  async function calculate() {
    const n=++ticket
    quote.value=undefined
    problem.value=''
    computing.value=!empty.value
    if(empty.value) return
    try {
      const result=await post<Quote>('quote',payload.value)
      if(n===ticket) quote.value=result
    } catch(e) {
      if(n===ticket) problem.value=errorMessage(e)
    } finally {
      if(n===ticket) computing.value=false
    }
  }
  watch(payload,calculate,{immediate:true})
  watch([items,member,coupon,points],()=>{
    if(!items.value.length&&!member.value) sessionStorage.removeItem(storage)
    else sessionStorage.setItem(storage,JSON.stringify({
      items:items.value,member:member.value,coupon:coupon.value,points:points.value,
    }))
  },{deep:true})

  function remember(title:string) {
    history.value={title,selected:selected.value,items:items.value.map(r=>({...r}))}
  }
  function undo() {
    const before=history.value
    if(!before) return
    if('increment' in before) {
      const row=items.value.find(r=>r.key===before.key)
      if(row) row.qty_milli-=before.increment
    } else items.value=before.items
    selected.value=before.selected
    history.value=undefined
  }
  function append(scan:Readout) {
    const {product,quantity,source,label}=scan
    items.value.push({
      key:++serial,sku:product.sku,product,source,qty_milli:quantity,discount_bp:0,
      pack:source==='pack'?quantity/(scan.count||1):1000,label,memo:'',
    })
    selected.value=serial
  }
  function add(scan:Readout) {
    const prior=items.value.find(r=>r.sku===scan.product.sku&&!r.discount_bp&&!r.memo&&!r.label)
    if(prior&&!scan.product.weighted&&!scan.label) {
      history.value={title:'合并数量',selected:selected.value,key:prior.key,
        increment:scan.count?scan.count*1000:scan.quantity}
      prior.qty_milli+=scan.quantity
      selected.value=prior.key
      return
    }
    remember('添加商品')
    append(scan)
  }
  function change(row:Goods,next:number) {
    if(next===row.qty_milli) return
    if(next<=0) return remove(row)
    remember('调整数量')
    row.qty_milli=next
    row.label=undefined
    selected.value=row.key
  }
  function remove(row:Goods) {
    const index=items.value.findIndex(r=>r.key===row.key)
    remember('删除商品')
    items.value.splice(index,1)
    selected.value=(items.value[index]||items.value.at(-1))?.key||0
  }
  function update(next:Goods,partial:number) {
    const index=items.value.findIndex(r=>r.key===next.key)
    const prev=items.value[index]
    remember(partial?'拆行':'改量或折让')
    if(prev.qty_milli!==next.qty_milli) next.label=undefined
    if(partial) {
      prev.qty_milli=partial
      prev.label=undefined
      next.key=++serial
      items.value.splice(index+1,0,next)
    } else items.value[index]=next
    selected.value=next.key
  }
  function amend(keys:number[],bp:number,memo:string) {
    remember('批量折让')
    for(const row of items.value) if(keys.includes(row.key)) {
      row.discount_bp=bp
      row.memo=memo
    }
  }
  function customer(person?:Member) {
    if(member.value?.id!==person?.id) {
      coupon.value=''
      points.value=0
    }
    member.value=person?asCustomer(person):undefined
  }
  function reset() {
    items.value=[]
    customer()
    points.value=0
    coupon.value=''
    selected.value=0
    history.value=undefined
  }
  function load(lines:Readout[],user?:Member,code?:string) {
    reset()
    customer(user)
    coupon.value=code||''
    for(const row of lines) append(row)
  }
  async function updateCustomer() {
    const id=member.value?.id
    if(!id) return
    try {
      const latest=await profile(id)
      if(member.value?.id===id) customer(latest)
    } catch(e) {
      showError(e)
    }
  }
  if(initial.member) updateCustomer()
  return {
    items,count,empty,gross,member,coupon,points,selected,current,quote,history,warnings,
    calculating:computing,problem,payload,add,change,remove,undo,reset,load,calculate,update,amend,customer,updateCustomer,
  }
}
export type Basket=ReturnType<typeof useBasket>
