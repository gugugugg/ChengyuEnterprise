<script setup lang="ts">
import { computed,ref,shallowRef,watch } from 'vue'
import { PackageSearch,Trash2 } from 'lucide-vue-next'
import { doc,post } from '@/core/rpc'
import {
  type Slot,type Item,type RequestLine,type Plan,type OrderInfo,type Tariff,
  command,marketplaces,sections,replacement,slotText,
} from '@/core/commerce'
import { type Member,type Profile,memberName,memberInfo,memberRight } from '@/core/club'
import { productDescription,productName } from '@/core/catalog'
import { useRead,useList } from '@/core/lists'
import { money,qty } from '@/core/format'
import { today,storeName,storeCurrency,shopId } from '@/core/station'
import { useAction,notify } from '@/core/notices'
import Lookup from '@/shared/Lookup.vue'
import StepQty from '@/shared/StepQty.vue'
import Modal from '@/shared/Modal.vue'

const props=defineProps<{store:string;pickup?:boolean}>()
const emit=defineEmits<{saved:[o:OrderInfo];close:[]}>()
const location=props.store||shopId.value
const filters={store_id:location}
const unit=storeCurrency(location)
const channel=ref('online')
const external=ref('')
const member=shallowRef<Member>()
const {data:person}=useRead<Profile>(()=>member.value?doc('members',member.value.id):'',filters)
const recipient=ref('')
const phone=ref('')
const address=ref('')
const postcode=ref('')
const district=ref('')
const door=ref(false)
const coupon=ref('')
const points=ref<number|string>('')
const note=ref('')
const locationCode=ref('')
const delivery=ref(props.pickup?'pickup':'delivery')
const ship=computed(()=>delivery.value==='delivery')
const service=ref('standard')
const remote=ref(false)
const minutes=ref(30)
const slot=ref('')
const items=ref<RequestLine[]>([])
const estimate=shallowRef<Plan>()
const {working,perform,reason}=useAction()
const slots=useList<Slot>('online/windows',()=>({
  ...filters,available:true,service:service.value,
}),{enabled:ship,size:80})
const cards=useList<Tariff>('online/tariffs',{...filters,state:'active'},{enabled:ship})
const booking=computed(()=>slots.items.value.find(s=>s.id===slot.value))
const services=computed(()=>{
  const display:Record<string,string>={standard:'同城标准'}
  for (const r of cards.items.value) display[r.service]=r.name
  return display
})
watch(service,()=>{slot.value=''})
watch(member,p=>{
  recipient.value=p?.name||''
  phone.value=p?.phone||''
  address.value=postcode.value=district.value=coupon.value=points.value=''
})
function useAddress(id:string) {
  const delivery=person.value?.addresses.find(x=>x.id===id)
  if (delivery) {
    recipient.value=delivery.name
    phone.value=delivery.phone
    address.value=delivery.city+' '+delivery.street
    postcode.value=delivery.postcode||''
  }
}
function add(p:Item) {
  const prior=items.value.find(r=>r.product.sku===p.sku)
  if (prior) prior.qty_milli+=1000
  else items.value.push({product:p,qty_milli:1000,storage:p.storage,substitute:'contact',notes:''})
}
function price(p:Item) {
  return money(p.price,unit,true)+' · 可用 '+qty(p.available_milli)
}
const input=computed(()=>({
  ...command(location),member_id:member.value?.id,coupon:coupon.value||undefined,points:Number(points.value),
  lines:items.value.map(r=>({
    sku:r.product.sku,qty_milli:r.qty_milli,storage:r.storage,substitute:r.substitute,notes:r.notes,
  })),
  delivery:delivery.value,
  ...(ship.value&&{
    service:service.value||undefined,remote:remote.value,delivery_day:booking.value?.day||today.value,
    slot_id:slot.value||undefined,
  }),
}))
watch(input,()=>{estimate.value=undefined;reason.value=''})
function calculate() {
  return perform(async()=>{
    const now=input.value
    const data=await post<Plan>('web-orders/estimate',now)
    if (input.value===now) estimate.value=data
  },true)
}
function save() {
  if (!estimate.value) return calculate()
  perform(async()=>{
    const shipping=ship.value?{
      address:address.value,postcode:postcode.value,district:district.value,contactless:door.value,
    }:{location_code:locationCode.value||undefined}
    const doc=await post<OrderInfo>('web-orders',{
      ...input.value,...shipping,channel:channel.value,external_id:external.value||undefined,
      pay_minutes:minutes.value,recipient:recipient.value,phone:phone.value,note:note.value,
    })
    notify('订单已受理',doc.id)
    emit('saved',doc)
  },true)
}
</script>

<template>
  <Modal size="xl" title="代客下单" :subtitle="storeName(location)+' · '+unit" :pending="working" :error="reason"
    :disabled="!items.length||estimate?.available===false" :submit="estimate?'提交并预留库存':'核价与查库存'" @submit="save" @close="$emit('close')">
    <div class="order-layout">
      <section class="stack">
        <div class="row-between">
          <h3 class="row-tight"><PackageSearch :size="17"/>选购商品</h3>
          <span class="gloss">{{ items.length }} 种</span>
        </div>
        <Lookup path="online/items" :filters placeholder="搜索货号、品名或扫描条码" :name="productName"
          :detail="productDescription" :right="price" autofocus reset-on-select @select="add"/>
        <div v-if="!items.length" class="empty-state">
          <p>请添加商品</p><span class="gloss">同一货号再次扫描会累加数量</span>
        </div>
        <div v-for="(r,i) in items" :key="r.product.sku" class="chosen stack-tight">
          <div class="row-between">
            <div><strong>{{ r.product.name }}</strong><span class="aux">{{ productDescription(r.product) }}</span></div>
            <button type="button" class="btn-icon" :aria-label="'移除'+r.product.name" @click="items.splice(i,1)"><Trash2 :size="16"/></button>
          </div>
          <div class="row-between wrap">
            <span>{{ money(r.product.price,unit,true) }} / {{ r.product.unit }}</span>
            <StepQty v-model="r.qty_milli" :weighted="r.product.weighted" :label="r.product.name+'数量'"/>
            <template v-if="estimate">
              <span v-if="estimate.lines[i].available_milli<r.qty_milli" class="warning">库存不足</span>
              <strong>{{ money(estimate.lines[i].net,unit) }}</strong>
            </template>
            <span class="gloss" v-else>可用 {{ qty(r.product.available_milli) }}</span>
          </div>
          <div class="extras">
            <select v-model="r.storage" :aria-label="r.product.name+'温区'">
              <option v-for="(label,key) in sections" :key :value="key">{{ label }}</option>
            </select>
            <select v-model="r.substitute" :aria-label="r.product.name+'缺货处理'">
              <option v-for="(label,key) in replacement" :key :value="key">{{ label }}</option>
            </select>
            <input v-model.trim="r.notes" placeholder="拣货要求">
          </div>
        </div>
        <div v-if="estimate" class="notch stack-tight">
          <div class="row-between"><span>商品原价</span><span>{{ money(estimate.gross,unit) }}</span></div>
          <div v-for="offer in estimate.offers" :key="offer.id" class="row-between">
            <span>{{ offer.name }}</span><span>−{{ money(offer.amount,unit) }}</span>
          </div>
          <div class="row-between"><span>优惠合计</span><span>{{ money(estimate.discount,unit) }}</span></div>
          <div class="row-between"><span>预计重量</span><span>{{ qty(estimate.weight_grams) }} kg</span></div>
          <div class="row-between" v-if="ship">
            <span>运费 <small>{{ estimate.tariff?.parts.map(p=>p.title).join('、') }}</small></span>
            <span>{{ money(estimate.shipping,unit) }}</span>
          </div>
          <div class="row-between"><strong>应收合计</strong><strong class="price-big">{{ money(estimate.net,unit,true) }}</strong></div>
        </div>
      </section>
      <section class="stack">
        <div class="form-grid">
          <label class="field">订单来源
            <select v-model="channel"><option v-for="(name,key) in marketplaces" :key :value="key">{{ name }}</option></select>
          </label>
          <label class="field">外部单号<input v-model.trim="external"></label>
        </div>
        <Lookup path="members" :filters="{...filters,status:'active'}" :name="memberName" :detail="memberInfo" :right="memberRight"
          v-model="member" placeholder="会员姓名、编号、卡号或手机号"/>
        <div class="form-grid" v-if="member">
          <label class="field">抵扣积分<input type="number" min="0" step="1" v-model="points" :max="member.points" :placeholder="'可用 '+member.points"></label>
          <label class="field">优惠券号<input v-model.trim="coupon"></label>
        </div>
        <div class="tabs compact">
          <button type="button" :aria-pressed="!ship" @click="delivery='pickup'">到店自提</button>
          <button type="button" :aria-pressed="ship" @click="delivery='delivery'">送货上门</button>
        </div>
        <select v-if="ship&&person?.addresses.length" aria-label="会员收货地址" @change="useAddress(($event.target as HTMLSelectElement).value)">
          <option value="">选择会员地址</option>
          <option v-for="a in person.addresses" :key="a.id" :value="a.id">{{ a.name }} · {{ a.city }} {{ a.street }}</option>
        </select>
        <div class="form-grid">
          <label class="field">{{ ship?'收货人':'提货人' }}<input v-model.trim="recipient" required></label>
          <label class="field">联系电话<input v-model.trim="phone" type="tel" required></label>
          <template v-if="ship">
            <label class="field span-all">详细地址<input v-model.trim="address" required></label>
            <label class="field">配送区<input v-model.trim="district"></label>
            <label class="field">邮政编码<input v-model.trim="postcode"></label>
            <label class="field">配送服务
              <select v-model="service">
                <option value="">免运费</option>
                <option v-for="(name,key) in services" :key :value="key">{{ name }}</option>
              </select>
            </label>
            <label class="field">预约时段
              <select v-model="slot">
                <option value="">尽快配送</option>
                <option v-for="s in slots.items.value" :key="s.id" :value="s.id">{{ slotText(s) }}</option>
              </select>
            </label>
            <label class="row-tight"><input type="checkbox" v-model="remote">偏远地区</label>
            <label class="row-tight"><input type="checkbox" v-model="door">无接触投递</label>
          </template>
          <label v-else class="field span-all">自提点<input v-model.trim="locationCode" placeholder="一楼服务台"></label>
          <label class="field span-all">付款时限（分钟）<input type="number" min="1" step="1" v-model="minutes" required></label>
          <label class="field span-all">订单备注<textarea rows="2" v-model.trim="note"/></label>
        </div>
      </section>
    </div>
    <template #leading>
      <button type="button" class="btn-link" :disabled="!items.length||working" @click="calculate">仅查价</button>
    </template>
  </Modal>
</template>

<style scoped>
.order-layout { display:grid; grid-template-columns:minmax(0,1.18fr) minmax(0,1fr); gap:24px; align-items:start }
.order-layout>section,.extras>* { min-width:0 }
.order-layout>section+section { border-left:1px solid var(--line); padding-left:22px }
.notch.stack-tight { align-items:stretch }
.chosen { border-bottom:1px solid var(--line); padding-bottom:14px }
.extras { display:grid; grid-template-columns:94px 120px minmax(0,1fr); gap:7px }
.extras>* { font-size:12px }
@media(max-width:850px) {
  .order-layout { grid-template-columns:minmax(0,1fr) }
  .order-layout>section+section { padding:20px 0 0; border-left:none; border-top:1px solid var(--line) }
}
@media(max-width:520px) {
  .extras { grid-template-columns:1fr 1fr }
  .extras input { grid-column:1/-1 }
}
</style>
