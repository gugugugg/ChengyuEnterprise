<script setup lang="ts">
import { ref } from 'vue'
import { useRead,useList } from '@/core/lists'
import { copyOperation,messageTypes,exchangeStates,type Message,type MessageDetail } from '@/core/exchange'
import { numeric,stamp } from '@/core/format'
import { storeQuery } from '@/core/catalog'
import { doc } from '@/core/rpc'
import { notify } from '@/core/notices'
import DocRef from '@/shared/DocRef.vue'
import SearchInput from '@/shared/SearchInput.vue'
import AsyncState from '@/shared/AsyncState.vue'
import RecordSet from '@/shared/RecordSet.vue'
import Modal from '@/shared/Modal.vue'
import Ask from '@/shared/Ask.vue'
import StateTag from '@/shared/StateTag.vue'

interface ExchangeRun {
  id:string
  direction:string
  status:string
  started_at:string
  finished_at:string
  selected:number
  applied:number
  failed:number
  bytes_sent:number
  operator:string
  details:{id:string;ack?:string;seq?:number;sku?:string;action?:string;price?:string}[]
}
interface Receipt {
  delivery:string
  kind:string
  ref:string
  queue_id:string
  occurred:string
  arrived:string
  revision:number
}
const emit=defineEmits<{changed:[]}>()
const mode=ref('queue')
const state=ref('')
const kind=ref('')
const source=ref('')
const id=ref('')
const batch=ref('')
const resending=ref(false)
const queue=useList<Message>('sync/events',()=>({...storeQuery(),status:state.value,kind:kind.value}),{enabled:()=>mode.value==='queue'})
const log=useList<Receipt>('sync/journal',()=>({...storeQuery(),kind:kind.value,ref:source.value.trim()}),{enabled:()=>mode.value==='log'})
const runs=useList<ExchangeRun>('sync/runs',storeQuery,{enabled:()=>mode.value==='runs'})
const {data:item,loading,error,refresh}=useRead<MessageDetail>(()=>doc('sync/events',id.value),storeQuery,()=>!!id.value)
const run=useRead<ExchangeRun>(()=>doc('sync/runs',batch.value),storeQuery,()=>!!batch.value)
async function resend() {
  const next=await copyOperation<MessageDetail>(doc('events',id.value,'resend'))
  item.value=next
  notify('单据已重送',next.ref)
  queue.refresh()
  log.refresh()
  emit('changed')
}
</script>

<template>
  <div class="tools">
    <div class="segments">
      <button :aria-pressed="mode==='queue'" @click="mode='queue'">门店发送</button>
      <button :aria-pressed="mode==='log'" @click="mode='log'">总部回执</button>
      <button :aria-pressed="mode==='runs'" @click="mode='runs'">交换批次</button>
    </div>
    <template v-if="mode==='queue'">
      <SearchInput v-model="queue.search.value" placeholder="单据号或发送编号" @submit="queue.find"/>
      <select v-model="state" aria-label="发送状态">
        <option value="">全部状态</option><option v-for="s in ['queued','pending','sent','failed']" :key="s" :value="s">{{ exchangeStates[s][0] }}</option>
      </select>
    </template>
    <input v-if="mode==='log'" v-model="source" placeholder="单据号" type="search">
    <select v-if="mode!=='runs'" v-model="kind" aria-label="发送内容">
      <option value="">全部内容</option><option v-for="(name,k) in messageTypes" :key="k" :value="k">{{ name }}</option>
    </select>
  </div>
  <RecordSet v-if="mode==='queue'" :source="queue" v-slot="{items}" label="暂无待查询的发送记录">
    <table class="grid-table">
      <thead><tr><th>序号</th><th>原始单据</th><th>发送编号</th><th>生成时间</th><th>状态</th><th class="num">尝试次数</th><th>送达时间</th><th></th></tr></thead>
      <tbody><tr v-for="r in items" :key="r.id">
        <td>{{ numeric(r.seq) }}</td><td>{{ messageTypes[r.kind]||r.kind }}<span class="aux mono">{{ r.ref }}</span></td>
        <td><DocRef :code="r.id" link @open="id=r.id"/></td><td class="timestamp">{{ stamp(r.created_at) }}</td>
        <td><StateTag :value="r.status" :terms="exchangeStates"/></td><td class="num">{{ r.attempts }}</td>
        <td class="timestamp">{{ stamp(r.delivered_at) }}</td><td><button class="btn-link" @click="id=r.id">跟踪</button></td>
      </tr></tbody>
    </table>
  </RecordSet>
  <RecordSet v-else-if="mode==='log'" :source="log" v-slot="{items}" label="暂无回执">
    <table class="grid-table">
      <thead><tr><th>回执号</th><th>门店发送编号</th><th>原单</th><th>版本</th><th>发生时间</th><th>总部收取</th></tr></thead>
      <tbody><tr v-for="r in items" :key="r.delivery">
        <td class="mono">{{ r.delivery }}</td><td><DocRef :code="r.queue_id" link @open="id=r.queue_id"/></td>
        <td>{{ messageTypes[r.kind]||r.kind }}<span class="aux mono">{{ r.ref }}</span></td><td>{{ r.revision }}</td>
        <td>{{ stamp(r.occurred) }}</td><td>{{ stamp(r.arrived) }}</td>
      </tr></tbody>
    </table>
  </RecordSet>
  <RecordSet v-else :source="runs" v-slot="{items}" label="尚未进行批次交换">
    <table class="grid-table">
      <thead><tr><th>批号 / 发起时间</th><th>方向</th><th>操作人</th><th class="num">本批</th><th class="num">完成</th><th class="num">未完成</th><th class="num">传输字节</th><th>结果</th></tr></thead>
      <tbody><tr v-for="r in items" :key="r.id">
        <td><DocRef :code="r.id" link @open="batch=r.id"/><span class="aux">{{ stamp(r.started_at) }}</span></td>
        <td>{{ r.direction==='up'?'回传':'接收' }}</td><td>{{ r.operator }}</td><td class="num">{{ numeric(r.selected) }}</td>
        <td class="num">{{ numeric(r.applied) }}</td><td class="num">{{ numeric(r.failed) }}</td><td class="num">{{ numeric(r.bytes_sent) }}</td>
        <td><StateTag :value="r.status" :terms="exchangeStates"/></td>
      </tr></tbody>
    </table>
  </RecordSet>
  <Modal v-if="batch" title="交换批次" :subtitle="batch" @close="batch=''">
    <AsyncState :loading="run.loading.value" :error="run.error.value" :empty="!run.data.value?.details.length" label="本批没有待交换内容" @retry="run.refresh()">
      <div class="stack-tight">
        <div class="row-between wrap" v-for="(r,i) in run.data.value?.details" :key="i">
          <template v-if="r.id"><DocRef :code="r.id" link @open="id=r.id"/><span>{{ r.ack||'待取回执' }}</span></template>
          <template v-else><span># {{ r.seq }}　{{ r.sku }}</span><span>{{ r.price||'待裁决' }}</span><StateTag :value="r.action" :terms="exchangeStates"/></template>
        </div>
      </div>
    </AsyncState>
  </Modal>
  <Modal v-if="id" title="门店发送跟踪" :subtitle="id" @close="id=''">
    <AsyncState :loading="loading" :error="error" @retry="refresh">
      <div class="stack" v-if="item">
        <div class="row-between">
          <strong>{{ messageTypes[item.kind]||item.kind }}　{{ item.ref }}</strong>
          <StateTag :value="item.status" :terms="exchangeStates"/>
        </div>
        <dl class="detail-grid">
          <div><dt>门店登记</dt><dd>{{ stamp(item.created_at) }}</dd></div>
          <div><dt>发送次数</dt><dd>{{ item.attempts }}</dd></div>
        </dl>
        <p v-if="item.error" class="warning">{{ item.error }}</p>
        <h3>收件凭据</h3>
        <p v-for="r in item.acks" :key="r.delivery" class="row-between">
          <DocRef :code="r.delivery"/><span>{{ stamp(r.arrived) }}</span>
        </p>
        <p v-if="!item.acks.length" class="subtle">总部尚未签收</p>
        <details>
          <summary>原始单据内容</summary>
          <pre>{{ JSON.stringify(item.payload,null,2) }}</pre>
        </details>
      </div>
    </AsyncState>
    <template #actions>
      <button class="btn" @click="id=''">关闭</button>
      <button class="btn-primary" :disabled="!item" @click="resending=true">重新发送</button>
    </template>
    <Ask v-if="resending" title="重新发送单据" :subtitle="id" submit="确认重送" :operation="resend" @close="resending=false">
      <p>总部已有 {{ item?.acks.length }} 份回执，将再次提交本条完整内容。</p>
    </Ask>
  </Modal>
</template>

<style scoped>
pre { font:12px/1.55 var(--font-ref); white-space:pre-wrap; overflow-wrap:anywhere; background:var(--light); padding:14px; margin-top:8px }
</style>
