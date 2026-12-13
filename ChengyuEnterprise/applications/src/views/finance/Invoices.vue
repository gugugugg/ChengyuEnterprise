<script setup lang="ts">
import { computed,ref } from 'vue'
import { Plus,TableProperties } from 'lucide-vue-next'
import { useList,useRead } from '@/core/lists'
import { currency,shop,today } from '@/core/station'
import { storeQuery } from '@/core/catalog'
import { useJump } from '@/core/params'
import { money,numeric,percent,stamp } from '@/core/format'
import { type Invoice,type InvoiceSummary,invoiceColumns,invoiceKinds,invoiceStates } from '@/core/invoices'
import SearchInput from '@/shared/SearchInput.vue'
import DateRange from '@/shared/DateRange.vue'
import Modal from '@/shared/Modal.vue'
import AsyncState from '@/shared/AsyncState.vue'
import Download from '@/shared/Download.vue'
import StateTag from '@/shared/StateTag.vue'
import RecordSet from '@/shared/RecordSet.vue'
import DocRef from '@/shared/DocRef.vue'
import InvoicePanel from './InvoicePanel.vue'
import InvoiceForm from './InvoiceForm.vue'

const {read,consume}=useJump()
const order=ref(read('ticket'))
const selected=ref(read('id'))
const start=ref(today.value.slice(0,7)+'-01')
const end=ref(today.value)
const action=ref(read('new')?'create':'')
const state=ref('')
const kind=ref('')
const feed=useList<Invoice>('finance/invoices',()=>({
  ...storeQuery(),ticket_id:order.value,kind:kind.value,status:state.value,
}))
const {data:r,loading,error,refresh}=useRead<InvoiceSummary>('finance/invoice-summary',()=>({
  ...storeQuery(),from:start.value,to:end.value,
}),()=>action.value==='summary')
const tags=computed(()=>!!(feed.search.value||order.value||state.value||kind.value))
function reset() {
  order.value=state.value=kind.value=feed.search.value=''
  feed.find()
  consume('ticket','new')
}
function closeForm() {
  action.value=''
  if (read('new')) consume('new')
}
function view(id:string) {
  selected.value=id
  closeForm()
  feed.refresh()
}
</script>

<template>
  <main class="work-page">
    <header class="page-heading">
      <div><h1>销售发票</h1><p>{{ shop.name }}　·　{{ currency }}</p></div>
      <div class="actions">
        <Download path="finance/invoices" :columns="invoiceColumns" :query="feed.params.value" :file="'发票登记_'+today"/>
        <button class="btn" @click="action='summary'"><TableProperties :size="16"/>税率汇总</button>
        <button class="btn-primary" @click="action='create'"><Plus :size="16"/>小票开票</button>
      </div>
    </header>
    <section class="surface">
      <div class="tools">
        <SearchInput v-model="feed.search.value" placeholder="发票编号、抬头或税号" @submit="feed.find"/>
        <input v-model.trim="order" placeholder="关联小票号">
        <select v-model="kind" aria-label="发票种类">
          <option value="">全部票种</option><option v-for="(v,k) in invoiceKinds" :key="k" :value="k">{{ v }}</option>
        </select>
        <select v-model="state" aria-label="发票状态">
          <option value="">全部状态</option><option v-for="([v],k) in invoiceStates" :key="k" :value="k">{{ v }}</option>
        </select>
        <button v-if="tags" class="btn-link" @click="reset">清除</button>
      </div>
      <RecordSet :source="feed" scroll label="没有符合条件的发票" hint="可合并同一币种的多张小票" v-slot="{items}">
        <table class="grid-table">
          <thead><tr>
            <th>发票号 / 时间</th><th>抬头 / 税号</th><th>票种</th>
            <th class="num">不含税</th><th class="num">税额</th><th class="num">价税合计</th><th>状态</th><th class="stick">操作</th>
          </tr></thead>
          <tbody><tr v-for="item in items" :key="item.id" class="clickable" @click="selected=item.id">
            <td><DocRef :code="item.id"/><span class="aux">{{ stamp(item.issued_at) }}</span></td>
            <td><div class="main-item">{{ item.title }}</div><span class="aux">{{ item.tax_no }}</span></td>
            <td>{{ invoiceKinds[item.kind] }}</td><td class="num">{{ money(item.amount,item.currency) }}</td>
            <td class="num">{{ money(item.tax,item.currency) }}</td>
            <td class="num weight" :class="{negative:item.total<0}">{{ money(item.total,item.currency,true) }}</td>
            <td><StateTag :terms="invoiceStates" :value="item.status"/></td>
            <td class="stick fit"><button class="btn-link">查看</button></td>
          </tr></tbody>
        </table>
      </RecordSet>
    </section>
    <InvoiceForm v-if="action==='create'" :ticket="order" @close="closeForm" @saved="view"/>
    <InvoicePanel v-if="selected" :id="selected" :key="selected" @close="selected='';consume('id')" @open="view" @changed="feed.refresh"/>
    <Modal v-if="action==='summary'" title="税率汇总" :subtitle="shop.name+' · '+currency" size="lg" @close="action=''">
      <div class="stack">
        <DateRange v-model:from="start" v-model:to="end" presets/>
        <AsyncState :error="error" :loading="loading" :empty="!r?.rows.length" @retry="refresh">
          <div class="grid-wrap line" v-if="r">
            <table class="grid-table">
              <thead><tr><th>票种</th><th>税率</th><th class="num">票数</th><th class="num">不含税</th><th class="num">税额</th><th class="num">合计</th></tr></thead>
              <tbody><tr v-for="(item,i) in r.rows" :key="i">
                <td>{{ invoiceKinds[item.kind] }}</td><td>{{ percent(item.tax_bp) }}</td><td class="num">{{ numeric(item.documents) }}</td>
                <td class="num">{{ money(item.ex_tax,currency) }}</td><td class="num">{{ money(item.tax,currency) }}</td><td class="num">{{ money(item.total,currency) }}</td>
              </tr></tbody>
              <tfoot><tr>
                <td colspan="3">本期合计</td><td class="num">{{ money(r.totals.ex_tax,currency) }}</td>
                <td class="num">{{ money(r.totals.tax,currency) }}</td><td class="num">{{ money(r.totals.total,currency) }}</td>
              </tr></tfoot>
            </table>
          </div>
          <p class="gloss">按开票日期统计，剔除作废票。同一张发票存在多种税率时，各档分别计数。</p>
        </AsyncState>
      </div>
    </Modal>
  </main>
</template>
