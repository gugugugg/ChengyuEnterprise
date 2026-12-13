<script setup lang="ts">
import { computed,ref,shallowRef,watch } from 'vue'
import { Ticket,UserRoundPlus } from 'lucide-vue-next'
import { type Basket } from './basket'
import { type Member,type Coupon } from '@/core/club'
import { storeQuery } from '@/core/catalog'
import { currency,today } from '@/core/station'
import { numeric,money } from '@/core/format'
import { useRead } from '@/core/lists'
import { useAction } from '@/core/notices'
import { doc,post } from '@/core/rpc'
import { type Quote } from '@/core/trade'
import AsyncState from '@/shared/AsyncState.vue'
import Modal from '@/shared/Modal.vue'
import CustomerDesk from './CustomerDesk.vue'

const props=defineProps<{basket:Basket}>()
const emit=defineEmits<{close:[]}>()
const {member,coupon,points,payload,updateCustomer,customer}=props.basket
const code=ref(coupon.value)
const redeem=ref(points.value)
const selecting=ref(!member.value)
const preview=shallowRef<Quote>()
const {working,reason,perform}=useAction()
const {data,loading,error,refresh}=useRead<Coupon[]>(()=>member.value?doc('members',member.value.id,'coupons'):'',storeQuery)
const choices=computed(()=>(data.value||[]).filter(c=>c.status==='issued'&&c.expires>=today.value&&c.starts<=today.value))
watch([code,redeem],()=>{
  preview.value=undefined
  reason.value=''
})
function choose(user:Member) {
  customer(user)
  selecting.value=false
}
function apply() {
  if(preview.value) {
    coupon.value=code.value
    points.value=Number(redeem.value)||0
    return emit('close')
  }
  perform(async()=>{
    preview.value=await post<Quote>('quote',{...payload.value,coupon:code.value||undefined,points:Number(redeem.value)||0})
  },true)
}
function reset() {
  coupon.value=''
  points.value=0
  emit('close')
}
</script>

<template>
  <CustomerDesk v-if="selecting" @choose="choose" @close="emit('close')" @changed="updateCustomer"/>
  <Modal v-else-if="member" title="券与积分" :subtitle="member.name+'　·　'+member.tier+'　·　'+member.phone"
    :pending="working" :error="reason" :submit="preview?'应用到本单':'核算优惠'" @close="emit('close')" @submit="apply">
    <div class="stack">
      <fieldset class="stack" :disabled="working">
        <div class="row-between">
          <strong class="row-tight"><Ticket :size="18"/>选择优惠券</strong>
          <span class="subtle">最多使用 1 张</span>
        </div>
        <input v-model.trim="code" aria-label="券码" placeholder="扫描或输入券码">
        <AsyncState :loading="loading" :error="error" @retry="refresh" inline>
          <p class="gloss" v-if="!choices.length">当前会籍没有有效期内的券。</p>
          <div v-else class="coupons">
            <button type="button" v-for="r in choices" :key="r.code" :aria-pressed="code===r.code" @click="code=code===r.code?'':r.code">
              <strong>{{ money(r.amount,currency,true) }}</strong>
              <span class="grow"><b>{{ r.name }}</b><small>{{ r.code }} · 至 {{ r.expires }}</small></span>
              <span>{{ r.threshold?'满 '+money(r.threshold,currency):'无门槛' }}<small>{{ r.sku||r.category }}</small></span>
            </button>
          </div>
        </AsyncState>
        <div class="row-between"><strong>使用积分</strong><span>可用 {{ numeric(member.points) }} 分</span></div>
        <div class="unit-input">
          <input type="number" v-model.number="redeem" min="0" :max="member.points" step="1" aria-label="申请抵扣积分">
          <button type="button" class="btn-link" @click="redeem=member.points">全部可用</button>
        </div>
      </fieldset>
      <div v-if="preview" class="result">
        <div class="row-between" v-for="r in preview.offers" :key="r.id"><span>{{ r.name }}</span><span>{{ money(r.amount,currency) }}</span></div>
        <div class="row-between"><span>实际抵扣 {{ preview.points_used }} 积分</span><span>应收　<strong class="price">{{ money(preview.net,currency,true) }}</strong></span></div>
      </div>
    </div>
    <template #leading><button type="button" class="btn-link" @click="reset" :disabled="working">本单不用券和积分</button></template>
  </Modal>
</template>

<style scoped>
.coupons { display:grid; gap:8px; max-height:260px; overflow-y:auto }
.coupons button { display:flex; align-items:center; gap:14px; padding:13px; border:1px solid var(--line); text-align:left }
.coupons button[aria-pressed=true] { border-color:var(--sea); background:var(--mist) }
.coupons strong { color:var(--copper); font:600 23px var(--font-number) }
.coupons small { display:block; margin-top:4px; color:var(--quiet) }
.result { display:grid; gap:7px; padding:14px; background:var(--mist); border-radius:var(--small) }
.result .row-between:last-child { border-top:1px solid #cfdfdc; padding-top:10px }
.unit-input button { margin-right:12px; white-space:nowrap }
</style>
