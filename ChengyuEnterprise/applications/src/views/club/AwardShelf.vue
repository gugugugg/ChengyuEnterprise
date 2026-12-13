<script setup lang="ts">
import { computed,ref,shallowRef } from 'vue'
import { Gift,Plus,Printer } from 'lucide-vue-next'
import { doc,post } from '@/core/rpc'
import { type Award,type Redemption,type Member,profile,awardDetail } from '@/core/club'
import { storeForm,storeQuery } from '@/core/catalog'
import { currency,today,shop,warehouseName,workstation } from '@/core/station'
import { money,numeric,stamp,shortDate } from '@/core/format'
import { useAction,notify } from '@/core/notices'
import { printSheets } from '@/core/paper'
import { useList } from '@/core/lists'
import RecordSet from '@/shared/RecordSet.vue'
import DocRef from '@/shared/DocRef.vue'
import StateTag from '@/shared/StateTag.vue'
import MemberLookup from '@/shared/MemberLookup.vue'
import Ask from '@/shared/Ask.vue'
import Modal from '@/shared/Modal.vue'
import AwardForm from './AwardForm.vue'

const props=defineProps<{person?:Member}>()
const emit=defineEmits<{close:[];changed:[]}>()
const customer=shallowRef(props.person)
const view=ref('shelf')
const all=ref(false)
const products=useList<Award>('awards',()=>({...storeQuery(),all:all.value||undefined}),{size:10})
const history=useList<Redemption>(()=>doc('members',customer.value?.id||'','redemptions'),storeQuery,{
  size:10,enabled:()=>!!customer.value&&view.value==='history',
})
const selected=shallowRef<Award>()
const ticket=shallowRef<Redemption>()
const action=ref('')
const count=ref(1)
const take=ref(false)
const {perform,working,reason}=useAction()
const need=computed(()=>count.value*(selected.value?.required||0))
const extra=computed(()=>count.value*(selected.value?.extra||0))
const cap=computed(()=>{
  const r=selected.value
  return r?Math.min(r.stock,r.limit_per_member||r.stock,Math.floor((customer.value?.points||0)/r.required)):0
})
const redeemable=(r:Award)=>r.stock>0&&r.enabled&&r.starts<=today.value&&r.ends>=today.value
function start(item:Award) {
  selected.value=item
  action.value='redeem'
  take.value=false
  count.value=1
  reason.value=''
}
function follow(item:Redemption,op:string) {
  action.value=op
  ticket.value=item
}
async function update(row:Redemption) {
  const labels:Record<string,string>={completed:'已领取',reserved:'已预约',cancelled:'已取消预约'}
  notify(labels[row.status],row.id)
  action.value=''
  view.value='history'
  products.refresh()
  history.refresh()
  emit('changed')
  customer.value=await profile(row.member_id)
}
function redeem() {
  perform(async()=>{
    const row=await post<Redemption>(doc('awards',selected.value!.id,'redeem'),{
      ...storeForm(),member_id:customer.value!.id,pieces:count.value,take_now:take.value,amount:extra.value,
    })
    await update(row)
  },true)
}
async function finish() {
  const row=ticket.value!
  await update(await post<Redemption>(doc('redemptions',row.id,action.value),{...storeForm(),amount:row.extra}))
}
function print(row:Redemption) {
  printSheets({
    title:row.status==='reserved'?'预约凭条':'积分兑礼单',compact:true,
    meta:[shop.value.name+'　'+stamp(row.created_at),'预约单号　'+row.id,customer.value!.name+'　'+row.member_id],
    columns:['礼品','份数','积分','补差款'],rows:[[row.name,row.pieces,row.points,money(row.extra,currency.value,true)]],
    after:['提货仓　'+warehouseName(row.warehouse),'经办人　'+row.operator,'客户签字'],
  })
}
</script>

<template>
  <Modal title="积分礼品" :subtitle="shop.name" size="lg" @close="$emit('close')">
    <div class="stack">
      <div v-if="person" class="row-between">
        <div class="row-tight"><strong>{{ person.name }}</strong><DocRef :code="person.id" label="会员编号"/></div>
        <p>可用积分　<strong class="price">{{ numeric(customer?.points) }}</strong></p>
      </div>
      <div class="field" v-else>
        <span>兑换会员</span>
        <MemberLookup v-model="customer" @select="history.page.value=1"/>
      </div>
      <div class="row-between wrap">
        <div class="tabs compact">
          <button :aria-pressed="view==='shelf'" @click="view='shelf'"><Gift :size="15"/>礼品清单</button>
          <button :aria-pressed="view==='history'" @click="view='history'" :disabled="!customer">预约与领取</button>
        </div>
        <label v-if="view==='shelf'" class="option"><input type="checkbox" v-model="all">含往期与兑罄</label>
      </div>
      <div class="surface" v-if="view==='shelf'">
        <RecordSet :source="products" compact label="本店暂无可兑换的礼品" v-slot="{items}">
          <table class="grid-table">
            <thead><tr><th>礼品</th><th>兑换截止</th><th class="num">所需积分</th><th class="num">剩余份数</th><th>操作</th></tr></thead>
            <tbody><tr v-for="r in items" :key="r.id">
              <td><span class="weight">{{ r.name }}</span><span class="aux">{{ awardDetail(r) }}</span></td>
              <td>{{ r.ends }}<span class="aux" v-if="r.starts>today">{{ r.starts }} 开始</span></td>
              <td class="num weight">{{ numeric(r.required) }}<span class="aux" v-if="r.extra">另补 {{ money(r.extra,currency,true) }}</span></td>
              <td class="num">{{ numeric(r.stock) }}<span class="aux" v-if="r.limit_per_member">每人限 {{ r.limit_per_member }} 份</span></td>
              <td>
                <button v-if="redeemable(r)" class="btn-link" @click="start(r)" :disabled="!customer" :title="customer?'兑换':'请先选会员'">兑换</button>
                <span class="gloss" v-else>{{ r.stock?'未开放':'已兑罄' }}</span>
              </td>
            </tr></tbody>
          </table>
        </RecordSet>
      </div>
      <div v-else-if="customer" class="surface">
        <RecordSet :source="history" compact label="该会员还没有兑换记录" v-slot="{items}">
          <table class="grid-table">
            <thead><tr><th>预约单</th><th>礼品</th><th class="num">积分</th><th>状态</th><th>操作</th></tr></thead>
            <tbody><tr v-for="r in items" :key="r.id">
              <td><DocRef :code="r.id"/><span class="aux">{{ stamp(r.created_at) }}</span></td>
              <td>{{ r.name }} × {{ r.pieces }}<span class="aux">{{ warehouseName(r.warehouse) }}</span></td>
              <td class="num">{{ numeric(r.points) }}<span v-if="r.extra" class="aux">补差 {{ money(r.extra,currency,true) }}</span></td>
              <td><StateTag :value="r.status"/><span class="aux" v-if="r.completed">{{ shortDate(r.completed) }}</span></td>
              <td><div class="row-buttons">
                <template v-if="r.status==='reserved'">
                  <button class="btn-link" @click="follow(r,'take')">领取</button>
                  <button class="btn-link danger" @click="follow(r,'cancel')">取消预约</button>
                </template>
                <button class="btn-icon" v-if="r.status!=='cancelled'" aria-label="打印凭条" @click="print(r)"><Printer :size="16"/></button>
              </div></td>
            </tr></tbody>
          </table>
        </RecordSet>
      </div>
      <p v-else class="gloss">请先选择一位会员。</p>
    </div>
    <template #actions>
      <button class="btn" @click="$emit('close')">关闭</button>
      <button v-if="workstation.role==='hq'" class="btn-primary" @click="action='create'"><Plus :size="16"/>上架礼品</button>
    </template>
  </Modal>
  <AwardForm v-if="action==='create'" @close="action=''" @saved="action='';view='shelf';products.refresh()"/>
  <Modal v-if="action==='redeem'&&selected" title="积分兑换" :subtitle="customer!.name+' · '+customer!.id"
    :submit="take?'确认领取':'确认预约'" :disabled="!count||!cap" :error="reason" :pending="working" @submit="redeem" @close="action=''">
    <div class="stack-wide">
      <div><h3>{{ selected.name }}</h3><p class="gloss">{{ awardDetail(selected) }} · 每份 {{ numeric(selected.required) }} 积分</p></div>
      <label class="field">兑换份数<input v-model.number="count" type="number" :max="cap" min="1" required autofocus>
        <span class="gloss">可用 {{ numeric(customer?.points) }} 积分，最多兑换 {{ cap }} 份。</span>
      </label>
      <div class="row-wide">
        <label class="option"><input type="radio" v-model="take" :value="false">预约留货</label>
        <label class="option"><input type="radio" v-model="take" :value="true">当场领取</label>
      </div>
      <dl class="detail-grid">
        <div><dt>扣减积分</dt><dd>{{ numeric(need) }}</dd></div>
        <div><dt>{{ take?'现在补差':'领取时补差' }}</dt><dd>{{ money(extra,currency,true) }}</dd></div>
      </dl>
      <label v-if="take&&extra" class="option"><input type="checkbox" required>已收齐补差款</label>
    </div>
  </Modal>
  <Ask v-if="(action==='take'||action==='cancel')&&ticket" :title="action==='take'?'领取礼品':'取消预约'" :subtitle="ticket.id"
    :submit="action==='take'?'确认领取':'确认取消'" :danger="action==='cancel'" :operation="finish" @close="action=''">
    <p>{{ customer?.name }} · {{ ticket.name }} × {{ ticket.pieces }}</p>
    <p v-if="action==='cancel'">将释放预留库存并返还 {{ numeric(ticket.points) }} 积分。</p>
    <label v-else-if="ticket.extra" class="option"><input type="checkbox" required>已收齐补差款 {{ money(ticket.extra,currency,true) }}</label>
    <p v-else>确认后从 {{ warehouseName(ticket.warehouse) }} 出库。</p>
  </Ask>
</template>
