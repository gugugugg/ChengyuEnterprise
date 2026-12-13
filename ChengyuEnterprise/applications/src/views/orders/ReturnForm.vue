<script setup lang="ts">
import { computed,ref,shallowRef,watch } from 'vue'
import { ArrowRightLeft,Trash2 } from 'lucide-vue-next'
import { doc,post } from '@/core/rpc'
import { type Product,storeForm } from '@/core/catalog'
import {
  type Receipt,type RefundDetail,type Exchange,type ReturnTerms,type ExchangeTerms,
  type ServiceDetail,channels,
} from '@/core/trade'
import { selections,toItems } from '@/core/returns'
import { money,qty } from '@/core/format'
import { shop,shift,currency,storeName } from '@/core/station'
import { payments } from '@/core/labels'
import { notify,useAction } from '@/core/notices'
import ProductLookup from '@/shared/ProductLookup.vue'
import StepQty from '@/shared/StepQty.vue'
import Modal from '@/shared/Modal.vue'
import ReturnLines from './ReturnLines.vue'
import ShiftOpen from '../pos/ShiftOpen.vue'

const props=defineProps<{receipt:Receipt;service?:ServiceDetail}>()
const emit=defineEmits<{close:[];refund:[id:string];exchange:[id:string]}>()
const exchange=ref(props.service?.kind==='exchange')
const reason=ref(props.service?.reason||'')
const method=ref(exchange.value?'cash':'original')
const {working,reason:error,perform}=useAction()
const choices=ref(selections(props.receipt,props.service))
const lines=computed(()=>toItems(choices.value))
const outgoing=ref<{item:Product;count:number}[]>([])
const replacement=computed(()=>outgoing.value.map(r=>({sku:r.item.sku,qty_milli:r.count})))
const opening=ref(false)
const refund=shallowRef<ReturnTerms>()
const swap=shallowRef<ExchangeTerms>()
const active=computed(()=>!shift.value?'开班':!refund.value?'核算金额':exchange.value?'确认换货':'确认退款')
const targets=computed(()=>[
  ...(exchange.value?[]:['original']),
  ...channels.filter(k=>k!=='balance'||!!props.receipt.member_id),
])
const ready=computed(()=>!!lines.value.length&&(!exchange.value||replacement.value.length>0)&&reason.value.trim())
const form=computed(()=>({
  ...storeForm(),method:method.value,lines:lines.value,reason:reason.value.trim(),service_id:props.service?.id,
  replacement:exchange.value?replacement.value:undefined,
}))
const difference=computed(()=>swap.value?.difference||0)
function change(to:boolean) {
  exchange.value=to
  method.value=to?'cash':'original'
}
function add(p:Product) {
  const line=outgoing.value.find(r=>r.item.sku===p.sku)
  if (line) line.count+=1000
  else outgoing.value.push({item:p,count:1000})
}
function calc() {
  const args=form.value
  perform(async()=>{
    if (!refund.value) {
      const path=exchange.value?'exchange-quote':'refund-quote'
      const result=await post<ExchangeTerms|ReturnTerms>(doc('orders',props.receipt.id,path),args)
      if (args!==form.value) return
      if ('refund' in result) {
        swap.value=result
        refund.value=result.refund
      } else refund.value=result
      return
    }
    if (exchange.value) {
      const result=await post<Exchange>(doc('orders',props.receipt.id,'exchange'),args)
      notify('换货已完成',result.id)
      emit('exchange',result.replacement_id)
    } else if (props.service) {
      const result=await post<ServiceDetail>(doc('cases',props.service.id,'refund'),args)
      notify('售后退款已完成',result.refund_id)
      emit('refund',result.refund_id!)
    } else {
      const result=await post<RefundDetail>(doc('orders',props.receipt.id,'refund'),args)
      notify('退款已完成',result.id)
      emit('refund',result.id)
    }
  },true)
}
function submit() {
  if (!shift.value) opening.value=true
  else calc()
}
watch(form,()=>{
  refund.value=swap.value=undefined
  error.value=''
})
</script>

<template>
  <Modal :title="exchange?'办理换货':'办理退货'" size="lg" :subtitle="receipt.id+' · '+storeName(receipt.store_id)"
    :submit="active" :disabled="!ready&&!!shift" :danger="!!refund" :pending="working" :error="error"
    @close="emit('close')" @submit="submit">
    <div class="stack-wide">
      <div class="row-between wrap">
        <div v-if="!service" class="tabs compact">
          <button type="button" :aria-pressed="!exchange" @click="change(false)">原单退货</button>
          <button type="button" :aria-pressed="exchange" @click="change(true)"><ArrowRightLeft :size="15"/>换购商品</button>
        </div>
        <p v-else>关联工单 {{ service.id }}</p>
        <p>剩余可退　<strong>{{ money(receipt.net-receipt.refunded,receipt.currency,true) }}</strong></p>
      </div>
      <p v-if="!shift" class="notch warn">{{ shop.name }} 暂无在岗班次，请先开班。</p>
      <ReturnLines v-model="choices" :unit="receipt.currency" :locked="!!service" :service="!!service"/>
      <section v-if="exchange" class="stack">
        <h3>换出商品</h3>
        <ProductLookup repeated @select="add"/>
        <div class="grid-wrap line" v-if="outgoing.length">
          <table class="grid-table">
            <thead><tr><th>品名</th><th class="num">单价</th><th>换出数量</th><th class="num">核算金额</th><th></th></tr></thead>
            <tbody><tr v-for="(r,i) in outgoing" :key="r.item.sku">
              <td>{{ r.item.name }}<span class="aux">{{ r.item.sku }} · {{ r.item.unit }}</span></td>
              <td class="num">{{ money(r.item.price,currency) }}</td>
              <td><StepQty v-model="r.count" :weighted="r.item.weighted"/></td>
              <td class="num">{{ money(swap?.replacement.lines[i]?.net,currency) }}</td>
              <td class="fit"><button type="button" class="btn-icon" @click="outgoing.splice(i,1)" aria-label="移除换出商品"><Trash2 :size="15"/></button></td>
            </tr></tbody>
          </table>
        </div>
      </section>
      <div class="form-grid">
        <label class="field"><span class="required">{{ exchange?'换货原因':'退货原因' }}</span>
          <input required v-model="reason" :readonly="!!service" list="return-reasons" placeholder="选择常用原因或输入说明">
          <datalist id="return-reasons">
            <option value="顾客选购有误"/><option value="商品质量问题"/><option value="价签有误"/><option value="收银重复入单"/>
          </datalist>
        </label>
        <label class="field">{{ exchange?'补差渠道':'退款方式' }}
          <select v-model="method" required>
            <option v-for="k in targets" :key="k" :value="k">{{ payments[k] }}</option>
          </select>
        </label>
      </div>
      <div v-if="refund" class="stack quote">
        <template v-if="swap">
          <div class="row-between"><span>退回金额</span><span>{{ money(swap.returned,currency,true) }}</span></div>
          <div class="row-between"><span>换出金额</span><span>{{ money(swap.charged,currency,true) }}</span></div>
          <div class="row-between"><strong>{{ difference>=0?'顾客补差':'应退差额' }}</strong>
            <span class="price">{{ money(Math.abs(difference),currency,true) }}</span>
          </div>
        </template>
        <template v-else>
          <div class="row-between" v-for="(p,i) in refund.payments" :key="i">
            <span>{{ payments[p.method] }}　<span class="gloss">{{ p.reference }}</span></span>
            <span>{{ money(p.amount,refund.currency,true) }}</span>
          </div>
          <div class="row-between"><strong>退款合计</strong><span class="price">{{ money(refund.amount,refund.currency,true) }}</span></div>
        </template>
        <p class="gloss" v-for="r in refund.lines" :key="r.position">{{ r.name }} × {{ qty(r.qty_milli) }}　退 {{ money(r.amount,refund.currency,true) }}</p>
      </div>
      <p v-else class="gloss">按原单实际成交金额核算。{{ exchange?'换出商品按当前门店价格和会员条件重新计价。':'原路退回将按原单的收款渠道拆分。' }}</p>
    </div>
  </Modal>
  <ShiftOpen v-if="opening" @close="opening=false" @saved="opening=false"/>
</template>

<style scoped>
.quote { padding:16px; background:var(--foam); border-radius:8px }
</style>
