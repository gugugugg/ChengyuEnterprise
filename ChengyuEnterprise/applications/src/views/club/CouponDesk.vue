<script setup lang="ts">
import { ref,shallowRef } from 'vue'
import { Printer,Search } from 'lucide-vue-next'
import { type Campaign,activityName,brief,face } from '@/core/marketing'
import { type Coupon,type Member } from '@/core/club'
import { doc,get,post } from '@/core/rpc'
import { currency,shop,storeName } from '@/core/station'
import { money,stamp } from '@/core/format'
import { storeForm,storeQuery } from '@/core/catalog'
import { printSheets } from '@/core/paper'
import { useAction,notify } from '@/core/notices'
import Modal from '@/shared/Modal.vue'
import Ask from '@/shared/Ask.vue'
import DocRef from '@/shared/DocRef.vue'
import StateTag from '@/shared/StateTag.vue'
import Lookup from '@/shared/Lookup.vue'
import MemberLookup from '@/shared/MemberLookup.vue'

const props=defineProps<{campaign?:Campaign}>()
defineEmits<{close:[]}>()
const current=shallowRef(props.campaign)
const member=shallowRef<Member>()
const id=ref('')
const scheduled=ref(false)
const mode=ref(props.campaign?'issue':'read')
const coupon=shallowRef<Coupon>()
const {perform,reason,working}=useAction()
const recall=ref(false)
function change(key:string) {
  mode.value=key
  reason.value=''
  coupon.value=undefined
}
function read() {
  perform(async()=>coupon.value=await get<Coupon>(doc('coupons',id.value.trim()),storeQuery()),true)
}
function issue() {
  perform(async()=>{
    coupon.value=await post<Coupon>(doc('promotions',current.value!.id,'issue'),{
      ...storeForm(),member_id:member.value!.id,
    })
    id.value=coupon.value.code
    mode.value='read'
    notify('已向 '+member.value!.name+' 发放优惠券',id.value)
    member.value=undefined
  },true)
}
async function cancel() {
  coupon.value=await post<Coupon>(doc('coupons',coupon.value!.code,'cancel'),storeForm())
  notify('已撤回优惠券')
}
function print() {
  const r=coupon.value!
  printSheets({
    title:r.name,compact:true,meta:[shop.value.name,'持券会员　'+r.member_id,'券号　'+r.code],
    columns:['面额','使用门槛','限定商品'],
    rows:[[money(r.amount,currency.value,true),money(r.threshold,currency.value,true),r.sku||r.category||'按活动限制']],
    after:['有效期　'+r.starts+' 至 '+r.expires,'发券时间　'+stamp(r.issued_at)],
  })
}
</script>

<template>
  <Modal title="券务台" :subtitle="shop.name" :pending="working" :error="reason" @close="$emit('close')">
    <div class="stack-wide">
      <nav class="tabs compact">
        <button :aria-pressed="mode==='read'" @click="change('read')">查券</button>
        <button :aria-pressed="mode==='issue'" @click="change('issue')">单人发券</button>
      </nav>
      <template v-if="mode==='issue'">
        <div v-if="!campaign" class="stack-tight">
          <label class="option"><input type="checkbox" v-model="scheduled" @change="current=undefined">预发待开始的活动</label>
          <Lookup path="promotions" v-model="current" :filters="{...storeQuery(),kind:'coupon',status:scheduled?'scheduled':'active'}"
            :name="activityName" :detail="face" :right="brief" placeholder="活动名称或编号"/>
        </div>
        <div v-if="current" class="notch">
          <div class="row-between"><strong>{{ current.name }}</strong>{{ brief(current) }}</div>
          <p class="gloss">{{ current.starts }} 至 {{ current.ends }}　{{ current.tier||'不限等级' }}</p>
        </div>
        <div class="field"><span class="required">领取会员</span><MemberLookup v-model="member" :autofocus="!!campaign"/></div>
        <p class="gloss">该会员可在收银时使用本人券包内的优惠券。</p>
      </template>
      <template v-else>
        <form class="row-tight" @submit.prevent="read">
          <input v-model="id" @input="coupon=undefined" class="grow" placeholder="输入或扫描券号" required autofocus>
          <button type="submit" class="btn-primary" :disabled="working"><Search :size="16"/>查券</button>
        </form>
        <template v-if="coupon">
          <div class="row-between">
            <div class="row-tight"><h2>{{ coupon.name }}</h2><StateTag :value="coupon.status"/></div>
            <DocRef :code="coupon.code" label="券号"/>
          </div>
          <dl class="detail-grid">
            <div><dt>券面额</dt><dd>{{ money(coupon.amount,currency,true) }}</dd></div>
            <div><dt>消费门槛</dt><dd>{{ money(coupon.threshold,currency,true) }}</dd></div>
            <div><dt>持券人</dt><dd>{{ coupon.member_id }}</dd></div>
            <div><dt>发放门店</dt><dd>{{ storeName(coupon.store_id) }}</dd></div>
            <div><dt>开始日期</dt><dd>{{ coupon.starts }}</dd></div>
            <div><dt>到期日期</dt><dd>{{ coupon.expires }}</dd></div>
            <div><dt>发放时间</dt><dd>{{ stamp(coupon.issued_at) }}</dd></div>
            <div><dt>活动编号</dt><dd>{{ coupon.promotion_id }}</dd></div>
            <div v-if="coupon.order_id"><dt>核销小票</dt><dd>
              <RouterLink class="btn-link" :to="{path:'/hq/orders',query:{id:coupon.order_id}}">{{ coupon.order_id }}</RouterLink>
            </dd></div>
          </dl>
        </template>
      </template>
    </div>
    <template #actions>
      <button v-if="coupon?.status==='issued'" class="btn-link danger" @click="recall=true">撤回优惠券</button>
      <span class="grow"/>
      <button class="btn" @click="$emit('close')">关闭</button>
      <button v-if="coupon?.status==='issued'" class="btn" @click="print"><Printer :size="16"/>打印</button>
      <button v-if="mode==='issue'" class="btn-primary" :disabled="!member||!current||working" @click="issue">发放一张</button>
      <button v-else-if="coupon" class="btn-primary" @click="change('issue')">继续发券</button>
    </template>
  </Modal>
  <Ask v-if="recall" title="撤回优惠券" submit="撤回" danger :subtitle="coupon?.code" :operation="cancel" @close="recall=false">
    <p>撤回后持券人将无法再使用该张优惠券。</p>
  </Ask>
</template>
