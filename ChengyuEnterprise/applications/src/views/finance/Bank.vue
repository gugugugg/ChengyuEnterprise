<script setup lang="ts">
import { computed,ref } from 'vue'
import { Download,FileInput,RefreshCw } from 'lucide-vue-next'
import { useJump } from '@/core/params'
import { useList,useRead } from '@/core/lists'
import { useRows } from '@/core/slice'
import { type Channel,type Statement,bankChannels,statementStates,exportChannel } from '@/core/bank'
import { storeQuery } from '@/core/catalog'
import { currency,shop,today } from '@/core/station'
import { stamp,money,numeric } from '@/core/format'
import DocRef from '@/shared/DocRef.vue'
import Modal from '@/shared/Modal.vue'
import AsyncState from '@/shared/AsyncState.vue'
import DateRange from '@/shared/DateRange.vue'
import Pager from '@/shared/Pager.vue'
import StateTag from '@/shared/StateTag.vue'
import RecordSet from '@/shared/RecordSet.vue'
import BankForm from './BankForm.vue'
import BankPanel from './BankPanel.vue'

const {read,consume}=useJump()
const selected=ref(read('id'))
const method=ref(read('method','card'))
const start=ref(today.value)
const end=ref(today.value)
const action=ref('')
const batch=ref('')
const state=ref('')
const {data:r,error,loading,refresh}=useRead<Channel>('finance/channel',()=>({
  ...storeQuery(),from:start.value,to:end.value,method:method.value,
}))
const feed=useList<Statement>('finance/statements',()=>({
  ...storeQuery(),method:method.value,status:state.value,batch:batch.value,
}))
const rows=computed(()=>r.value?[...r.value.payments,...r.value.refunds].sort((a,b)=>b.created_at.localeCompare(a.created_at)):[])
const {page,size,count,portion}=useRows(rows,15)
function reload() {
  refresh()
  feed.refresh()
}
function saved(key:string) {
  action.value=state.value=batch.value=''
  selected.value=key
  feed.refresh()
}
</script>

<template>
  <main class="work-page">
    <header class="page-heading">
      <div><h1>渠道对账</h1><p>{{ shop.name }}　·　{{ currency }}</p></div>
      <div class="actions">
        <button class="btn" @click="reload"><RefreshCw :size="16"/>更新</button>
        <button class="btn-primary" @click="action='create'"><FileInput :size="16"/>装入渠道回单</button>
      </div>
    </header>
    <section class="surface">
      <div class="tabs">
        <button v-for="(v,k) in bankChannels" :key="k" :aria-pressed="method===k" @click="method=k;batch=''">{{ v }}</button>
      </div>
      <div class="tools">
        <DateRange v-model:from="start" v-model:to="end" presets/>
        <button class="btn-link push" :disabled="!count" @click="action='check'">查看门店流水</button>
      </div>
      <AsyncState inline :loading="loading" :error="error" @retry="refresh">
        <dl class="ribbon" v-if="r">
          <div><dt>门店净收 · {{ bankChannels[method] }}</dt><dd>{{ money(r.net,currency,true) }}</dd></div>
          <div><dt>收款金额</dt><dd>{{ money(r.payments.reduce((s,p)=>s+p.amount,0),currency) }}</dd></div>
          <div><dt>退款金额</dt><dd>{{ money(r.refunds.reduce((s,p)=>s+p.amount,0),currency) }}</dd></div>
          <div><dt>收款笔数</dt><dd>{{ numeric(r.payments.length) }}</dd></div>
          <div><dt>退款笔数</dt><dd>{{ numeric(r.refunds.length) }}</dd></div>
        </dl>
      </AsyncState>
    </section>
    <section class="surface">
      <div class="tools">
        <h3>{{ bankChannels[method] }}对账批次</h3>
        <span class="grow"/>
        <input v-model.trim="batch" placeholder="完整批次号">
        <select v-model="state" aria-label="对账状态"><option value="">全部状态</option>
          <option v-for="([v],k) in statementStates" :key="k" :value="k">{{ v }}</option>
        </select>
      </div>
      <RecordSet :source="feed" label="暂无符合条件的对账批次" v-slot="{items}" scroll>
        <table class="grid-table">
          <thead><tr><th>对账编号</th><th>批次</th><th>核算期间</th><th>来源</th><th>经办人</th><th>状态</th><th class="stick">操作</th></tr></thead>
          <tbody><tr v-for="item in items" :key="item.id" class="clickable" @click="selected=item.id">
            <td><DocRef :code="item.id"/><span class="aux">{{ stamp(item.created_at) }}</span></td>
            <td class="weight">{{ item.batch }}</td>
            <td>{{ item.start_date }}<span class="aux">至 {{ item.end_date }}</span></td>
            <td>{{ item.source }}</td><td>{{ item.operator }}</td>
            <td><StateTag :terms="statementStates" :value="item.status"/></td>
            <td class="stick fit"><button class="btn-link">{{ ['loaded','review'].includes(item.status)?'对账':'详情' }}</button></td>
          </tr></tbody>
        </table>
      </RecordSet>
    </section>
    <BankForm v-if="action==='create'" :method="method" :start="start" :end="end" @close="action=''" @saved="saved"/>
    <BankPanel v-if="selected" :id="selected" @close="selected='';consume('id')" @changed="feed.refresh"/>
    <Modal v-if="action==='check'&&r" title="门店流水" :subtitle="bankChannels[method]+' · '+start+' 至 '+end" size="lg" @close="action=''">
      <div class="grid-wrap line">
        <table class="grid-table">
          <thead><tr><th>时间</th><th>类型</th><th>小票 / 退款单</th><th>渠道流水号</th><th class="num">金额</th></tr></thead>
          <tbody><tr v-for="(e,i) in portion" :key="i">
            <td class="timestamp">{{ stamp(e.created_at) }}</td><td>{{ e.refund_id?'退款':'收款' }}</td>
            <td>
              <RouterLink :to="{path:'/hq/orders',query:{id:e.order_id}}" class="btn-link mono">{{ e.order_id }}</RouterLink>
              <span class="aux">{{ e.refund_id }}</span>
            </td>
            <td>{{ e.reference||'—' }}</td><td class="num" :class="{negative:e.refund_id}">{{ money(e.refund_id?-e.amount:e.amount,currency) }}</td>
          </tr></tbody>
        </table>
      </div>
      <Pager v-model="page" v-model:size="size" :total="count" compact/>
      <template #actions>
        <button class="btn-primary" @click="exportChannel(r)"><Download :size="16"/>导出流水</button>
      </template>
    </Modal>
  </main>
</template>
