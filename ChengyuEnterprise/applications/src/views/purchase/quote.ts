import { computed, onBeforeUnmount, ref, shallowRef, watch, type Ref } from 'vue'
import { post } from '@/core/rpc'
import { errorMessage } from '@/core/notices'
import { depotCurrency } from '@/core/station'
import { toMinor } from '@/core/format'
import { depotForm, type Stock } from '../stock/stock'
import type { Quote, Vendor } from './purchase'

export interface CartLine {
  key: number
  item: Stock
  count: number
  custom: boolean
  price: string
  expected: string
}

export interface Cart {
  vendor?:Vendor
  expected:string
  notes:string
  reference:string
  freight:string
  discount:string
  lines:CartLine[]
}

export function usePricing(cart: Ref<Cart>) {
  const currency = computed(() => cart.value.vendor?.currency || depotCurrency.value)
  const quote = shallowRef<Quote>()
  const busy = ref(false)
  const warning = ref('')
  const request = computed(() => {
    const source = cart.value
    const unit = currency.value
    return {
      ...depotForm(),
      supplier_id:source.vendor?.id,
      ref:source.reference,
      expected:source.expected||undefined,
      notes:source.notes,
      freight:toMinor(source.freight,unit),
      discount:toMinor(source.discount,unit),
      lines:source.lines.map(row=>({
        sku:row.item.sku,
        qty_milli:row.count,
        ...(row.custom && {cost:toMinor(row.price,unit)}),
        ...(row.expected && {expected:row.expected}),
      })),
    }
  })
  let timer:number
  watch(request, body => {
    window.clearTimeout(timer)
    warning.value = ''
    if (!body.supplier_id || !body.lines.length) {
      busy.value = false
      quote.value = undefined
      return
    }
    busy.value = true
    timer = window.setTimeout(async () => {
      try {
        quote.value = await post<Quote>('sourcing/quote',body)
      } catch (e) {
        quote.value = undefined
        warning.value = errorMessage(e)
      } finally {
        busy.value = false
      }
    },185)
  },{immediate:true})
  onBeforeUnmount(()=>window.clearTimeout(timer))
  return {currency,quote,busy,warning,request}
}
