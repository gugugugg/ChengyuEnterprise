<script setup lang="ts">
import { computed,ref } from 'vue'
import { useRead } from '@/core/lists'
import { doc } from '@/core/rpc'
import { paymentAction,type PaymentRecord,operations,deviceStates } from '@/core/equipment'
import { currency,today } from '@/core/station'
import { storeQuery } from '@/core/catalog'
import { amountStep,fromMinor,money,stamp,toMinor } from '@/core/format'
import { payments } from '@/core/labels'
import { notify,useAction } from '@/core/notices'
import StateTag from '@/shared/StateTag.vue'
import DocRef from '@/shared/DocRef.vue'
import AsyncState from '@/shared/AsyncState.vue'
import Modal from '@/shared/Modal.vue'
import Ask from '@/shared/Ask.vue'

const props=defineProps<{id:string}>()
const emit=defineEmits<{changed:[];close:[];open:[id:string]}>()
const {data:record,error,loading,refresh}=useRead<PaymentRecord>(()=>doc('devices/payments',props.id),storeQuery)
const available=computed(()=>{
  const row=record.value
  if(!row||row.action!=='pay'||row.local_state!=='approved') return 0
  return row.amount+row.changes.reduce((s,p)=>s+(p.local_state==='approved'?p.amount:0),0)
})
const amount=ref('')
const returning=ref(false)
const cancelling=ref(false)
const {working,reason,perform}=useAction()
async function action(type:'check'|'retry'|'refund'|'cancel') {
  const next=await paymentAction(props.id,type,type==='refund'?toMinor(amount.value,currency.value):undefined)
  notify('终端已返回','流水号 '+next.id)
  returning.value=false
  refresh()
  emit('changed')
}
function refund() {
  amount.value=fromMinor(available.value,currency.value)
  returning.value=true
}
</script>

<template>
  <Modal title="终端流水" :subtitle="id" size="lg" @close="emit('close')">
    <AsyncState :error="error" :loading="loading&&!record" @retry="refresh">
      <div class="stack-wide" v-if="record">
        <div class="row-between wrap">
          <div class="row-tight">
            <h2>{{ payments[record.method] }} · {{ operations[record.action] }}</h2>
            <StateTag :value="record.local_state" :terms="deviceStates"/>
          </div>
          <strong class="price-big">{{ money(record.amount,currency,true) }}</strong>
        </div>
        <dl class="detail-grid three">
          <div><dt>授权号</dt><dd><DocRef v-if="record.authorisation" :code="record.authorisation"/><span v-else>—</span></dd></div>
          <div><dt>关联小票</dt><dd>{{ record.order_id||'—' }}</dd></div>
          <div><dt>操作员</dt><dd>{{ record.operator }}</dd></div>
          <div><dt>发起时间</dt><dd>{{ stamp(record.request_time) }}</dd></div>
          <div><dt>回执时间</dt><dd>{{ stamp(record.finish_time) }}</dd></div>
          <div v-if="record.original_id"><dt>原支付</dt><dd><DocRef :code="record.original_id" link @open="emit('open',record.original_id!)"/></dd></div>
          <div v-else><dt>渠道可退</dt><dd>{{ money(available,currency,true) }}</dd></div>
        </dl>
        <div class="stack-tight">
          <h3>渠道处理</h3>
          <div class="grid-wrap line"><table class="grid-table">
            <thead><tr><th>时间</th><th>授权号</th><th class="num">金额</th><th>结果</th><th>结算批次</th></tr></thead>
            <tbody><tr v-for="g in record.gateway" :key="g.id">
              <td>{{ stamp(g.at_time) }}</td><td class="mono">{{ g.reference }}</td><td class="num">{{ money(g.amount,currency) }}</td>
              <td><StateTag :value="g.result" :terms="deviceStates"/></td><td>{{ g.batch||'—' }}</td>
            </tr></tbody>
          </table></div>
        </div>
        <div v-if="record.changes.length" class="stack-tight">
          <h3>退回记录</h3>
          <div v-for="r in record.changes" :key="r.id" class="row-between wrap">
            <DocRef link :code="r.id" @open="emit('open',r.id)"/><span>{{ operations[r.action] }}</span>
            <span>{{ stamp(r.request_time) }}</span><strong>{{ money(r.amount,currency,true) }}</strong><StateTag :value="r.local_state" :terms="deviceStates"/>
          </div>
        </div>
      </div>
    </AsyncState>
    <template #actions>
      <button class="btn" @click="emit('close')">关闭</button>
      <template v-if="record">
        <button v-if="record.local_state==='waiting'" class="btn-primary" @click="perform(()=>action('check'))" :disabled="working">取回回执</button>
        <button v-if="record.local_state==='declined'" class="btn-primary" @click="perform(()=>action('retry'))" :disabled="working">重新发起</button>
        <button v-if="available>0&&record.request_time.slice(0,10)===today&&!record.changes.length" class="btn" @click="cancelling=true">当日撤销</button>
        <button v-if="available>0" class="btn-primary" @click="refund">原路退款</button>
      </template>
    </template>
    <Ask v-if="cancelling" title="撤销终端收款" :subtitle="id" submit="确认撤销" danger :operation="()=>action('cancel')" @close="cancelling=false">
      <p>本次撤销金额 {{ money(available,currency,true) }}，销售退货需在原小票单独办理。</p>
    </Ask>
    <Modal v-if="returning" title="原路退款" :subtitle="id" submit="确认退款" :pending="working" :error="reason" size="sm"
      @submit="perform(()=>action('refund'),true)" @close="returning=false">
      <div class="stack">
        <label class="field">退款金额（{{ currency }}）<input type="number" v-model="amount" :max="fromMinor(available,currency)"
          :min="amountStep(currency)" :step="amountStep(currency)" required autofocus></label>
        <p class="subtle">仅退回支付渠道，销售退货需在原小票单独办理。</p>
      </div>
    </Modal>
  </Modal>
</template>
