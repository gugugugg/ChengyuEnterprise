<script setup lang="ts">
import { computed,ref } from 'vue'
import { CheckCheck,History,Printer,RefreshCw } from 'lucide-vue-next'
import { useList,useRead } from '@/core/lists'
import { doc,post } from '@/core/rpc'
import { useJump } from '@/core/params'
import { type Closing,type ClosingDetail,type ControlSheet,periods,closingStates } from '@/core/finance'
import { payments } from '@/core/labels'
import { money,numeric,stamp } from '@/core/format'
import { printSheets } from '@/core/paper'
import { storeForm,storeQuery } from '@/core/catalog'
import { currency,shop,storeName,today,shift } from '@/core/station'
import { notify } from '@/core/notices'
import Ask from '@/shared/Ask.vue'
import DocRef from '@/shared/DocRef.vue'
import Modal from '@/shared/Modal.vue'
import AsyncState from '@/shared/AsyncState.vue'
import StateTag from '@/shared/StateTag.vue'
import RecordSet from '@/shared/RecordSet.vue'
import TrialGrid from './TrialGrid.vue'

const {read,consume}=useJump()
const date=ref(read('date',today.value))
const period=ref(read('period','day'))
const tab=ref('channels')
const selected=ref(read('id'))
const action=ref('')
const label=computed(()=>periods[period.value])
const month=ref(date.value.slice(0,7))
const point=computed(()=>period.value==='day'?date.value:month.value+'-01')
const {data:r,error,loading,refresh}=useRead<ControlSheet>('finance/preview',()=>({
  ...storeQuery(),period:period.value,date:point.value,
}),()=>point.value.length===10)
const state=ref('')
const feed=useList<Closing>('finance/closings',()=>({...storeQuery(),period:period.value,status:state.value}),{size:10})
const {data:bill,error:detailError,loading:reading,refresh:reload}=useRead<ClosingDetail>(
  ()=>doc('finance/closings',selected.value),storeQuery,()=>!!selected.value)
const table=ref<InstanceType<typeof TrialGrid>>()
const samePeriod=computed(()=>{
  const since=shift.value?.opened_at.slice(0,10)
  return r.value&&since&&since>=r.value.start_date&&since<=r.value.end_date
})
function renew() {
  refresh()
  feed.refresh()
}
function close() {
  selected.value=''
  consume('id')
}
async function lock() {
  const result=await post<ClosingDetail>('finance/close',{...storeForm(),period:period.value,date:point.value})
  notify(label.value+'完成',result.id)
  selected.value=result.id
  renew()
}
async function reopen(reason:string) {
  bill.value=await post<ClosingDetail>(doc('finance/closings',selected.value,'reopen'),{...storeForm(),reason})
  notify('账期已重新开放',bill.value.date)
  renew()
}
function print(r:ClosingDetail) {
  const format=(n:number)=>money(n,r.currency)
  printSheets({
    title:periods[r.period]+'凭单',meta:[
      storeName(r.store_id)+'　'+r.date+'　'+r.id+'　'+r.currency,
      '销售额 '+format(r.sales)+'　退款 '+format(r.refunds)+'　净销售额 '+format(r.net)+'　含税 '+format(r.tax),
    ],
    columns:['科目','期初余额','本期借方','本期贷方','期末余额'],
    rows:r.lines.map(l=>[l.account+' '+l.title,format(l.open_amount),format(l.debit),format(l.credit),format(l.balance)]),
    after:['余额正数为借方，负数为贷方。','经办人　'+r.operator+'　'+stamp(r.created_at)+'　　复核人'],
  })
}
</script>

<template>
  <main class="work-page">
    <header class="page-heading">
      <div><h1>日结与月结</h1><p>{{ shop.name }}　·　{{ currency }}</p></div>
      <div class="actions">
        <div class="segments">
          <button v-for="(v,k) in periods" :key="k" :aria-pressed="period===k" @click="period=k">{{ v }}</button>
        </div>
        <input v-if="period==='day'" type="date" v-model="date" aria-label="营业日" :max="today">
        <input v-else type="month" v-model="month" aria-label="会计月" :max="today.slice(0,7)">
        <button class="btn-icon" @click="renew" aria-label="刷新"><RefreshCw :size="16"/></button>
        <button class="btn-primary" v-if="r?.previous" @click="selected=r.previous.id">查看结账单</button>
        <button v-else class="btn-primary" :disabled="!r||loading" @click="action='close'"><CheckCheck :size="16"/>办理{{ label }}</button>
      </div>
    </header>
    <section class="surface">
      <AsyncState :loading="loading" :error="error" @retry="refresh" :empty="!r" label="请选择会计期间">
        <template v-if="r">
          <div class="tools">
            <h2>{{ r.date }}</h2>
            <StateTag :value="r.status" :terms="closingStates"/>
            <span v-if="samePeriod" class="warning">班次 {{ shift?.id }} 尚未交班</span>
            <RouterLink v-if="samePeriod" class="btn-link" to="/hq/shifts">办理交班</RouterLink>
            <span class="grow"/>
            <span :class="r.balance.balanced?'tag green':'tag red'">{{ r.balance.balanced?'借贷平衡':'借贷不平' }}</span>
            <span :class="r.difference?'tag orange':'tag green'">{{ r.difference?'渠道差异 '+money(r.difference,currency):'渠道已核平' }}</span>
          </div>
          <dl class="ribbon">
            <div><dt>净销售额</dt><dd>{{ money(r.net,currency,true) }}</dd></div>
            <div><dt>销售额 · {{ numeric(r.tickets) }} 笔</dt><dd>{{ money(r.sales,currency) }}</dd></div>
            <div><dt>退款额 · {{ numeric(r.refund_count) }} 笔</dt><dd>{{ money(r.refunds,currency) }}</dd></div>
            <div><dt>销项税额</dt><dd>{{ money(r.tax,currency) }}</dd></div>
            <div><dt>销售成本</dt><dd>{{ money(r.cost,currency) }}</dd></div>
            <div><dt>毛利</dt><dd>{{ money(r.margin,currency) }}</dd></div>
          </dl>
          <div class="tabs">
            <button :aria-pressed="tab==='channels'" @click="tab='channels'">渠道核对</button>
            <button :aria-pressed="tab==='trial'" @click="tab='trial'">试算平衡</button>
          </div>
          <div class="body" v-if="tab==='trial'">
            <TrialGrid :lines="r.balance.lines" :unit="currency" ref="table"/>
            <button class="btn-link" v-if="r.balance.lines.length" @click="table?.exportTable('试算平衡_'+r.date,[shop.name,currency])">导出试算表</button>
          </div>
          <div v-else-if="r.payments.length" class="grid-wrap">
            <table class="grid-table">
              <thead><tr><th>收款渠道</th><th class="num">收款笔数</th><th class="num">销售收款</th><th class="num">退款</th><th class="num">净收</th></tr></thead>
              <tbody><tr v-for="item in r.payments" :key="item.method">
                <td>{{ payments[item.method] }}</td><td class="num">{{ numeric(item.tickets) }}</td>
                <td class="num">{{ money(item.sales,currency) }}</td><td class="num">{{ money(item.refunds,currency) }}</td>
                <td class="num weight">{{ money(item.net,currency) }}</td>
              </tr></tbody>
              <tfoot><tr>
                <td colspan="2">渠道合计</td>
                <td class="num">{{ money(r.payments.reduce((n,i)=>n+i.sales,0),currency) }}</td>
                <td class="num">{{ money(r.payments.reduce((n,i)=>n+i.refunds,0),currency) }}</td>
                <td class="num">{{ money(r.net-r.difference,currency) }}</td>
              </tr></tfoot>
            </table>
          </div>
          <p v-else class="body gloss">本期没有收退款记录。</p>
        </template>
      </AsyncState>
    </section>
    <section class="surface">
      <div class="tools">
        <h3 class="row-tight"><History :size="17"/>{{ label }}记录</h3>
        <span class="grow"/>
        <select v-model="state" aria-label="筛选账期">
          <option value="">全部状态</option><option value="closed">已结账</option><option value="reopened">已重开</option>
        </select>
      </div>
      <RecordSet :source="feed" label="尚无结账记录" v-slot="{items}">
        <table class="grid-table">
          <thead><tr><th>结账编号</th><th>期间</th><th>经办人</th><th class="num">净销售额</th><th class="num">税额</th><th>状态</th><th>操作</th></tr></thead>
          <tbody><tr v-for="entry in items" :key="entry.id" class="clickable" @click="selected=entry.id">
            <td><DocRef :code="entry.id"/><span class="aux">{{ stamp(entry.created_at) }}</span></td>
            <td>{{ entry.date }}</td><td>{{ entry.operator }}</td>
            <td class="num weight">{{ money(entry.net,entry.currency) }}</td><td class="num">{{ money(entry.tax,entry.currency) }}</td>
            <td><StateTag :value="entry.status" :terms="closingStates"/></td><td><button class="btn-link">查看</button></td>
          </tr></tbody>
        </table>
      </RecordSet>
    </section>
    <Modal v-if="selected" title="结账单" :subtitle="selected" drawer size="lg" @close="close">
      <AsyncState :loading="reading" :error="detailError" @retry="reload">
        <div class="stack-wide" v-if="bill">
          <div class="row-between"><h2>{{ bill.date }}　{{ periods[bill.period] }}</h2><StateTag :terms="closingStates" :value="bill.status"/></div>
          <dl class="detail-grid three">
            <div><dt>结账门店</dt><dd>{{ storeName(bill.store_id) }}</dd></div>
            <div><dt>结账时间</dt><dd>{{ stamp(bill.created_at) }}</dd></div>
            <div><dt>操作人</dt><dd>{{ bill.operator }}</dd></div>
            <div><dt>销售额</dt><dd>{{ money(bill.sales,bill.currency,true) }}</dd></div>
            <div><dt>退款额</dt><dd>{{ money(bill.refunds,bill.currency,true) }}</dd></div>
            <div><dt>净销售额</dt><dd>{{ money(bill.net,bill.currency,true) }}</dd></div>
          </dl>
          <p v-if="bill.reopen_reason" class="notch warn">{{ stamp(bill.reopened_at) }} 重开　{{ bill.reopen_reason }}</p>
          <h3>结账时科目余额</h3>
          <TrialGrid :lines="bill.lines" :unit="bill.currency"/>
        </div>
      </AsyncState>
      <template #actions>
        <button v-if="bill?.status==='closed'" class="btn-link danger" @click="action='reopen'">重开账期</button>
        <span class="grow"/>
        <button class="btn" @click="close">关闭</button>
        <button class="btn-primary" v-if="bill" @click="print(bill)"><Printer :size="16"/>打印结账单</button>
      </template>
    </Modal>
    <Ask v-if="action==='close'&&r" :title="label+'确认'" :subtitle="shop.name+' · '+r.date" :submit="'确认'+label" :operation="lock" @close="action=''">
      <p>本期净销售额 {{ money(r.net,currency,true) }}，{{ r.tickets }} 笔销售、{{ r.refund_count }} 笔退款。</p>
      <p class="gloss">结账将保存本期科目余额和收支汇总，关闭该期间的记账。</p>
    </Ask>
    <Ask v-if="action==='reopen'" title="重开账期" :subtitle="selected" memo="重开原因" danger submit="重开账期" :operation="reopen" @close="action=''">
      <p>保留原结账单并重新开放该账期。</p>
    </Ask>
  </main>
</template>

<style scoped>
.body { padding:var(--space); display:grid; gap:12px }
.body button { justify-self:end }
</style>
