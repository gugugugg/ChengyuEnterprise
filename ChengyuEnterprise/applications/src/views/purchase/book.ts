import { computed, reactive, toValue, watch, type MaybeRefOrGetter } from 'vue'
import { get, doc } from '@/core/rpc'
import { money } from '@/core/format'
import type { Vendor } from './purchase'

type AccountRow = {supplier_id:string}
export function useVendors<T extends AccountRow>(rows:MaybeRefOrGetter<T[]>) {
  const contacts = reactive(new Map<string,Vendor>())
  const selected = computed(()=>Array.from(new Set(toValue(rows).map(r=>r.supplier_id))))
  const unavailable = reactive(new Set<string>())
  async function load(id:string) {
    if (contacts.has(id)) return
    try {
      const record = await get<Vendor>(doc('suppliers',id))
      contacts.set(id,record)
      unavailable.delete(id)
    } catch {
      unavailable.add(id)
    }
  }
  watch(selected,ids=>{
    for (const id of ids) load(id)
  },{immediate:true})
  function value(row:T,total:number) {
    const vendor=contacts.get(row.supplier_id)
    if (!vendor) return unavailable.has(row.supplier_id) ? '币种未取得' : '—'
    return money(total,vendor.currency)+' '+vendor.currency
  }
  function name(row:T) {
    return contacts.get(row.supplier_id)?.name || row.supplier_id
  }
  return {contacts,value,name}
}
