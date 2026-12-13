<script setup lang="ts">
import { computed,ref,shallowRef } from 'vue'
import { TicketPlus } from 'lucide-vue-next'
import { useRead } from '@/core/lists'
import { money,stamp } from '@/core/format'
import { doc,post } from '@/core/rpc'
import { useAction,notify } from '@/core/notices'
import { today,workstation,currency,storeName } from '@/core/station'
import { storeForm,storeQuery } from '@/core/catalog'
import { type Coupon,type Member,type Profile } from '@/core/club'
import Ask from '@/shared/Ask.vue'
import Modal from '@/shared/Modal.vue'
import Lookup from '@/shared/Lookup.vue'
import MemberLookup from '@/shared/MemberLookup.vue'
import AsyncState from '@/shared/AsyncState.vue'
import StateTag from '@/shared/StateTag.vue'
import DocRef from '@/shared/DocRef.vue'

interface Activity extends Pick<Coupon,'amount'|'threshold'|'name'|'starts'> {
  id:string
  ends:string
  status:string
  tier?:string
}
const props=defineProps<{person:Profile}>()
const emit=defineEmits<{changed:[]}>()
const {data,loading,error,refresh}=useRead<Coupon[]>(doc('members',props.person.id,'coupons'),storeQuery)
const {perform,working,reason}=useAction()
const filter=ref(false)
const shown=computed(()=>(data.value||[]).filter(c=>!filter.value||c.status==='issued'))
const choice=shallowRef<Coupon>()
const action=ref('')
const recipient=shallowRef<Member>()
const campaign=shallowRef<Activity>()
const scheduled=ref(false)
function open(next:string,entry?:Coupon) {
  choice.value=entry
  campaign.value=recipient.value=undefined
  reason.value=''
  action.value=next
}
function rate(r:Activity|Coupon) {
  const threshold=r.threshold?'满 '+money(r.threshold,currency.value)+' ':''
  return threshold+'减 '+money(r.amount,currency.value)
}
function describe(r:Activity) {
  return r.id+' · 至 '+r.ends+(r.tier?' · '+r.tier:'')
}
function complete(text:string,code:string) {
  notify(text,code)
  action.value=''
  emit('changed')
  refresh()
}
async function cancel() {
  const code=choice.value!.code
  await post(doc('coupons',code,'cancel'),storeForm())
  complete('优惠券已撤回',code)
}
function submit() {
  perform(async()=>{
    if (action.value==='give') {
      const coupon=await post<Coupon>(doc('coupons',choice.value!.code,'give'),{...storeForm(),target_id:recipient.value!.id})
      complete('已转赠给 '+recipient.value!.name,coupon.code)
    } else {
      const coupon=await post<Coupon>(doc('promotions',campaign.value!.id,'issue'),{...storeForm(),member_id:props.person.id})
      complete('已发券',coupon.code)
    }
  },true)
}
</script>

<template>
  <section class="stack">
    <div class="row-between">
      <label class="option"><input type="checkbox" v-model="filter">仅未使用</label>
      <button v-if="person.status==='active'" class="btn btn-small" @click="open('issue')"><TicketPlus :size="16"/>发放优惠券</button>
    </div>
    <AsyncState :loading="loading" :error="error" @retry="refresh" :empty="!shown.length" label="暂无优惠券">
      <article class="coupon" v-for="r in shown" :key="r.code" :class="{active:r.status==='issued'}">
        <div class="counter">
          <span class="price">{{ money(r.amount,currency,true) }}</span>
          <small>{{ r.threshold?'满 '+money(r.threshold,currency)+' 可用':'无金额门槛' }}</small>
        </div>
        <div class="stack-tight grow">
          <div class="row-between wrap">
            <div class="row-tight"><h3>{{ r.name }}</h3><StateTag :value="r.status==='issued'&&r.starts>today?'scheduled':r.status"/></div>
            <DocRef :code="r.code" label="券号"/>
          </div>
          <p>{{ r.starts }} 至 {{ r.expires }}　{{ r.category||r.sku||'' }}</p>
          <div class="row-between wrap">
            <span class="gloss">{{ storeName(r.store_id) }} · {{ stamp(r.issued_at) }} 发放</span>
            <div v-if="r.status==='issued'&&person.status==='active'" class="row-buttons">
              <button class="btn-link" @click="open('give',r)">转赠</button>
              <button v-if="workstation.role==='hq'" class="btn-link danger" @click="open('cancel',r)">撤回</button>
            </div>
            <span class="gloss" v-if="r.used_at">{{ stamp(r.used_at) }} 核销</span>
          </div>
        </div>
      </article>
    </AsyncState>
    <Modal v-if="action==='give'||action==='issue'" :title="action==='give'?'优惠券转赠':'发放优惠券'"
      :submit="action==='give'?'确认转赠':'确认发放'" :subtitle="person.name+' · '+person.id"
      :pending="working" :error="reason" :disabled="action==='give'?(!recipient||recipient.id===person.id):!campaign"
      @submit="submit" @close="action=''">
      <div class="stack">
        <template v-if="action==='give'">
          <p>{{ choice?.name }} · {{ choice?.code }}</p>
          <div class="field"><span class="required">接收会员</span><MemberLookup v-model="recipient" autofocus/></div>
          <p class="gloss">仅支持允许转赠的活动。转赠后券号和到期日保持不变。</p>
        </template>
        <template v-else>
          <label class="option"><input type="checkbox" v-model="scheduled" @change="campaign=undefined">预发即将开始的券</label>
          <div class="field">
            <span class="required">活动</span>
            <Lookup v-model="campaign" path="promotions" :filters="{...storeQuery(),kind:'coupon',status:scheduled?'scheduled':'active'}"
              placeholder="活动名称或编号" :name="(r:Activity)=>r.name" :detail="describe" :right="rate"/>
          </div>
          <p v-if="campaign">{{ rate(campaign) }}　{{ campaign.starts }} 至 {{ campaign.ends }}</p>
          <p class="gloss">按活动领券上限发放，优惠券将进入本会员的卡包。</p>
        </template>
      </div>
    </Modal>
    <Ask v-if="action==='cancel'" title="撤回优惠券" :subtitle="choice?.code" submit="撤回" danger :operation="cancel" @close="action=''">
      <p>撤回后，{{ person.name }} 将无法使用「{{ choice?.name }}」。</p>
    </Ask>
  </section>
</template>

<style scoped>
.coupon { display:flex; align-items:stretch; border:1px solid var(--line); border-radius:10px; overflow:hidden }
.counter {
  min-width:135px;
  background:var(--light);
  border-right:1px dashed var(--field);
  padding:15px;
  display:grid;
  align-content:center;
  justify-items:center;
  gap:5px;
}
.active .counter { color:var(--port); background:var(--foam) }
.coupon .grow { padding:15px }
@media(max-width:570px){
  .coupon { flex-direction:column }
  .counter { border-width:0 0 1px; grid-auto-flow:column; align-items:center; justify-content:start }
}
</style>
