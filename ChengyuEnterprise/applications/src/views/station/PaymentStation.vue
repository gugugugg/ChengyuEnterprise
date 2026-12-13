<script setup lang="ts">
import { computed, ref } from 'vue'
import { CreditCard,RefreshCw,Send } from 'lucide-vue-next'
import { deviceStates,operations,type Device,type Payment,type Gateway } from '@/core/equipment'
import { useList,useRead } from '@/core/lists'
import { doc,post } from '@/core/rpc'
import { storeQuery,storeForm } from '@/core/catalog'
import { payments } from '@/core/labels'
import { currency,today } from '@/core/station'
import { money,stamp } from '@/core/format'
import { notify,useAction } from '@/core/notices'
import Modal from '@/shared/Modal.vue'
import RecordSet from '@/shared/RecordSet.vue'
import StateTag from '@/shared/StateTag.vue'
import AsyncState from '@/shared/AsyncState.vue'
import DocRef from '@/shared/DocRef.vue'
import Collect from './Collect.vue'
import PaymentRecord from './PaymentRecord.vue'

interface Totals {
  payment_count:number
  payment_amount:number
  reverse_count:number
  reverse_amount:number
  net:number
}
interface Reconciliation {
  register:Totals
  acquirer:Totals
  gap:number
  unconfirmed:Gateway[]
  unlinked:Payment[]
}
interface Summary extends Totals {
  id:string
  method:string
  business_date:string
  issued:string
  commission:number
  rows:Gateway[]
}
const props=defineProps<{unit:Device}>()
const emit=defineEmits<{changed:[]}>()
const methods=computed(()=>props.unit.profile.methods as string[])
const tab=ref('requests')
const date=ref(today.value)
const method=ref('')
const state=ref('')
const order=ref('')
const channel=ref(methods.value[0]||'card')
const day=ref(today.value)
const settlement=ref(false)
const fee=ref(0.6)
const batch=ref('')
const chosen=ref('')
const collecting=ref(false)
const requests=useList<Payment>('devices/payments',()=>({
  ...storeQuery(),method:method.value,date:date.value,local_state:state.value,order_id:order.value.trim(),
}),{enabled:()=>tab.value==='requests'})
const control=useRead<Reconciliation>('devices/terminal/control',()=>({
  ...storeQuery(),method:channel.value,date:day.value,
}),()=>tab.value==='control'&&!!day.value)
const paired=computed(()=>control.data.value?[
  ['门店终端',control.data.value.register] as const,['收单渠道',control.data.value.acquirer] as const,
]:[])
const base='devices/terminal/batches'
const batches=useList<Summary>(base,storeQuery,{enabled:()=>tab.value==='batches'})
const {data:details,loading,error,refresh}=useRead<Summary>(()=>doc(base,batch.value),storeQuery,()=>!!batch.value)
const {working,perform,reason}=useAction()
function sync() {
  emit('changed')
  if(tab.value==='requests') requests.refresh()
  if(tab.value==='control') control.refresh()
  if(tab.value==='batches') batches.refresh()
}
function received(row:Payment) {
  if(method.value&&method.value!==row.method) method.value=''
  state.value=''
  order.value=''
  date.value=today.value
  sync()
}
function net(b:Summary) {
  return b.payment_amount-b.reverse_amount-b.commission
}
function settle() {
  perform(async()=>{
    const r=await post<{id:string;received:number}>('devices/terminal/settle',{
      ...storeForm(),date:day.value,method:channel.value,commission_bp:Math.round(fee.value*100),
    })
    settlement.value=false
    notify('批结算已完成','实收 '+money(r.received,currency.value,true))
    tab.value='batches'
    batch.value=r.id
    emit('changed')
  },true)
}
function forward() {
  perform(async()=>{
    const result=await post<{id:string}>(doc(base,batch.value,'forward'),storeForm())
    notify('已提交渠道对账',result.id)
    batch.value=''
    sync()
  })
}
</script>

<template>
  <div class="tools">
    <div class="segments">
      <button :aria-pressed="tab==='requests'" @click="tab='requests'">终端流水</button>
      <button :aria-pressed="tab==='control'" @click="tab='control'">日间核对</button>
      <button :aria-pressed="tab==='batches'" @click="tab='batches'">批结算</button>
    </div>
    <template v-if="tab==='requests'">
      <input type="date" v-model="date" aria-label="收款日期">
      <select v-model="method" aria-label="渠道"><option value="">全部渠道</option>
        <option v-for="m in ['card','wallet']" :key="m" :value="m">{{ payments[m] }}</option>
      </select>
      <select v-model="state" aria-label="状态"><option value="">全部状态</option>
        <option v-for="s in ['waiting','approved','declined','voided']" :key="s" :value="s">{{ deviceStates[s][0] }}</option>
      </select>
      <input type="search" v-model="order" placeholder="关联小票号">
      <span class="grow"/>
      <button class="btn-primary" @click="collecting=true" :disabled="!methods.length"><CreditCard :size="16"/>终端收款</button>
    </template>
    <template v-else-if="tab==='control'">
      <input type="date" v-model="day" aria-label="核对日期">
      <select v-model="channel" aria-label="收款渠道">
        <option v-for="m in ['card','wallet']" :key="m" :value="m">{{ payments[m] }}</option>
      </select>
      <button class="btn" @click="control.refresh()"><RefreshCw :size="16"/>刷新</button>
      <span class="grow"/>
      <button class="btn-primary" @click="reason='';settlement=true" :disabled="!control.data.value">发起批结算</button>
    </template>
    <template v-else>
      <span class="grow"/>
      <RouterLink class="btn" to="/hq/bank">渠道对账</RouterLink>
    </template>
  </div>
  <RecordSet v-if="tab==='requests'" :source="requests" v-slot="{items}" label="所选日期暂无收单记录">
    <table class="grid-table">
      <thead><tr><th>流水号 / 请求时间</th><th>渠道</th><th>操作</th><th>授权号</th><th>小票号</th><th class="num">金额</th><th>结果</th><th></th></tr></thead>
      <tbody><tr v-for="r in items" :key="r.id">
        <td><DocRef :code="r.id" link @open="chosen=r.id"/><span class="aux">{{ stamp(r.request_time) }}</span></td>
        <td>{{ payments[r.method] }}</td><td>{{ operations[r.action] }}</td>
        <td class="mono">{{ r.authorisation||'—' }}</td><td class="mono">{{ r.order_id||'—' }}</td>
        <td class="num weight">{{ money(r.amount,currency) }}</td><td><StateTag :value="r.local_state" :terms="deviceStates"/></td>
        <td><button class="btn-link" @click="chosen=r.id">处理</button></td>
      </tr></tbody>
    </table>
  </RecordSet>
  <AsyncState v-else-if="tab==='control'" :loading="control.loading.value" :error="control.error.value" @retry="control.refresh()">
    <div class="stack-wide pad" v-if="control.data.value">
      <div class="row-between">
        <h2>渠道与门店净额差</h2><strong class="price-big" :class="{warning:control.data.value.gap}">{{ money(control.data.value.gap,currency,true) }}</strong>
      </div>
      <div class="grid-wrap line">
        <table class="grid-table">
          <thead><tr><th>来源</th><th class="num">收款笔数</th><th class="num">收款额</th><th class="num">撤退笔数</th><th class="num">撤退额</th><th class="num">净额</th></tr></thead>
          <tbody><tr v-for="[title,r] in paired" :key="title">
            <td>{{ title }}</td><td class="num">{{ r.payment_count }}</td><td class="num">{{ money(r.payment_amount,currency) }}</td>
            <td class="num">{{ r.reverse_count }}</td><td class="num">{{ money(r.reverse_amount,currency) }}</td>
            <td class="num weight">{{ money(r.net,currency) }}</td>
          </tr></tbody>
        </table>
      </div>
      <div class="stack-tight" v-if="control.data.value.unconfirmed.length">
        <h3>渠道已收，门店待确认</h3>
        <div class="row-between wrap" v-for="g in control.data.value.unconfirmed" :key="g.id">
          <DocRef :code="g.transaction_id" link @open="chosen=g.transaction_id"/><span>{{ stamp(g.at_time) }}</span>
          <span class="mono">{{ g.reference }}</span><strong>{{ money(g.amount,currency,true) }}</strong>
        </div>
      </div>
      <div class="stack-tight" v-if="control.data.value.unlinked.length">
        <h3>未关联小票</h3>
        <div class="row-between wrap" v-for="r in control.data.value.unlinked" :key="r.id">
          <DocRef :code="r.id" link @open="chosen=r.id"/><span>{{ stamp(r.request_time) }}</span>
          <span>{{ operations[r.action] }}</span><strong>{{ money(r.amount,currency,true) }}</strong>
        </div>
      </div>
    </div>
  </AsyncState>
  <RecordSet v-else :source="batches" v-slot="{items}" label="暂无结算批次" hint="请从日间核对发起批结算">
    <table class="grid-table">
      <thead><tr><th>批号 / 生成时间</th><th>营业日</th><th>渠道</th><th class="num">收款</th><th class="num">退款与撤销</th><th class="num">手续费</th><th class="num">实收</th><th></th></tr></thead>
      <tbody><tr v-for="r in items" :key="r.id">
        <td><DocRef :code="r.id" link @open="batch=r.id"/><span class="aux">{{ stamp(r.issued) }}</span></td>
        <td>{{ r.business_date }}</td><td>{{ payments[r.method] }}</td>
        <td class="num">{{ money(r.payment_amount,currency) }}</td><td class="num">{{ money(r.reverse_amount,currency) }}</td>
        <td class="num">{{ money(r.commission,currency) }}</td><td class="num weight">{{ money(net(r),currency) }}</td>
        <td><button class="btn-link" @click="batch=r.id">明细</button></td>
      </tr></tbody>
    </table>
  </RecordSet>
  <Collect v-if="collecting" :methods="methods" @changed="received" @close="collecting=false"/>
  <Modal v-if="settlement" title="渠道批结算" :subtitle="day+'　·　'+payments[channel]" size="sm" submit="确认结算"
    :error="reason" :pending="working" @submit="settle" @close="settlement=false">
    <div class="stack">
      <p>将本日该渠道下尚未结算的交易汇入同一批次。手续费按每笔正向收款计算。</p>
      <label class="field">手续费率（%）<input type="number" min="0" step="0.01" v-model.number="fee" required></label>
    </div>
  </Modal>
  <Modal v-if="batch" title="结算批次" :subtitle="batch" size="lg" @close="batch=''">
    <AsyncState :loading="loading" :error="error" @retry="refresh">
      <div class="stack" v-if="details">
        <div class="row-between wrap">
          <strong>{{ details.business_date }}　·　{{ payments[details.method] }}</strong>
          <span>手续费 {{ money(details.commission,currency) }}</span><strong>实收 {{ money(net(details),currency,true) }}</strong>
        </div>
        <div class="grid-wrap line">
          <table class="grid-table">
            <thead><tr><th>时间</th><th>流水号</th><th>授权号</th><th>小票</th><th class="num">金额</th></tr></thead>
            <tbody><tr v-for="r in details.rows" :key="r.id">
              <td>{{ stamp(r.at_time) }}</td><td><DocRef :code="r.transaction_id" link @open="chosen=r.transaction_id"/></td>
              <td class="mono">{{ r.reference }}</td><td>{{ r.order_id||'—' }}</td><td class="num">{{ money(r.amount,currency) }}</td>
            </tr></tbody>
          </table>
        </div>
      </div>
    </AsyncState>
    <template #actions>
      <button class="btn" @click="batch=''">关闭</button>
      <button class="btn-primary" :disabled="!details||working" @click="forward"><Send :size="16"/>提交渠道对账</button>
    </template>
  </Modal>
  <PaymentRecord v-if="chosen" :id="chosen" @changed="sync" @open="chosen=$event" @close="chosen=''"/>
</template>
