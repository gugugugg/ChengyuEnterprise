<script setup lang="ts">
import { ref,computed,watch } from 'vue'
import { Download } from 'lucide-vue-next'
import { type Currency,qty,money,fromMinor,shiftDays,percent,numeric,shortDate } from '@/core/format'
import { useRead } from '@/core/lists'
import { useRows,contains } from '@/core/slice'
import { useJump } from '@/core/params'
import { saveSheet } from '@/core/export'
import { depotId,today } from '@/core/station'
import { depotQuery } from '../stock/stock'
import { orderStates } from '../purchase/purchase'
import AsyncState from '@/shared/AsyncState.vue'
import Pager from '@/shared/Pager.vue'
import DateRange from '@/shared/DateRange.vue'
import SearchInput from '@/shared/SearchInput.vue'
import Modal from '@/shared/Modal.vue'
import StateTag from '@/shared/StateTag.vue'

interface Receipts {
  currency:Currency
  lines:number
  ordered_milli:number
  received_milli:number
  refused_milli:number
  returned_milli:number
  in_transit_milli:number
  requested_amount:number
  received_amount:number
  late:number
  complete_bp:number|null
  timely_bp:number|null
  delivered_bp:number|null
  average_delay:number|null
  rejection_bp:number|null
  return_bp:number|null
}
interface ByDimension extends Receipts {
  key:string
  name?:string
  documents:number
  gap_milli:number
  detail?:{
    id:string
    status:string
    sku:string
    name:string
    unit:string
    day:string
    delivered_at:string
    gap_milli:number
    qty_milli:number
    received_milli:number
    late_days:number
    timely:number
    complete:number
    returned_milli:number
  }[]
}
const {read}=useJump()
const from=ref(read('from',shiftDays(today.value,-29)))
const to=ref(read('to',today.value))
const group=ref('supplier_id')
const groups:Record<string,string>={supplier_id:'供应商',category:'商品部门',brand:'品牌',sku:'商品'}
const q=ref('')
const focus=ref('')
const dimension=ref('delivery')
const inspect=ref<ByDimension>()
const criteria=computed(()=>({
  ...depotQuery(),from:from.value,to:to.value,group:group.value,
}))
const {data,loading,error,refresh}=useRead<{rows:ByDimension[];totals:Receipts[]}>('reports/procurement',criteria,()=>Boolean(from.value&&to.value&&from.value<=to.value))
const journal=useRead<{rows:ByDimension[]}>('reports/procurement',()=>({
  ...criteria.value,detail:1,[group.value]:inspect.value?.key,currency:inspect.value?.currency,
}),()=>Boolean(inspect.value))
const rows=computed(()=>(data.value?.rows||[]).filter(r=>{
  if(!contains(q.value,r.key,r.name)) return false
  if(!focus.value) return true
  if(focus.value==='late') return r.late>0
  if(focus.value==='bads') return r.refused_milli||r.returned_milli
  return r.in_transit_milli>0
}))
const {page,size,portion,count}=useRows(rows)
const lines=computed(()=>journal.data.value?.rows.find(r=>r.key===inspect.value?.key)?.detail||[])
const {page:journalPage,size:journalSize,portion:entries,count:n}=useRows(lines)
watch(rows,()=>page.value=1)
watch(inspect,()=>journalPage.value=1)
function download() {
  saveSheet('采购履约_'+depotId.value+'_'+from.value+'_'+to.value,[
    groups[group.value],'编号','币种','订单数','行数','按期率','按期足量率','净到货率','延误行数','平均延误天数','拒收率','退供率',
    '订单金额','净入库额','订货量','净入库量','拒收量','退回量','在途量','净缺口',
  ],rows.value.map(r=>[r.name||r.key,r.key,r.currency,r.documents,r.lines,percent(r.timely_bp),percent(r.complete_bp),percent(r.delivered_bp),
    r.late,r.average_delay,percent(r.rejection_bp),percent(r.return_bp),fromMinor(r.requested_amount,r.currency),fromMinor(r.received_amount,r.currency),
    r.ordered_milli/1000,r.received_milli/1000,r.refused_milli/1000,r.returned_milli/1000,r.in_transit_milli/1000,r.gap_milli/1000]))
}
</script>

<template>
  <div class="tools">
    <DateRange v-model:from="from" v-model:to="to" presets/>
    <select aria-label="履约分组" v-model="group">
      <option v-for="(v,k) in groups" :key="k" :value="k">{{ v }}</option>
    </select>
    <span class="subtle">以约定交期为准，取消单除外</span>
    <span class="grow"/>
    <button class="btn" :disabled="!count" @click="download"><Download :size="16"/>导出履约表</button>
  </div>
  <AsyncState :error="error" :loading="loading" :empty="!data?.rows.length" label="期间内暂无应交付的采购订单" @retry="refresh">
    <dl class="ribbon" v-for="t in data?.totals" :key="t.currency">
      <div><dt>订货金额 · {{ t.currency }}</dt><dd>{{ money(t.requested_amount,t.currency) }}</dd></div>
      <div><dt>净入库额</dt><dd>{{ money(t.received_amount,t.currency) }}</dd></div>
      <div><dt>按期足量率</dt><dd>{{ percent(t.complete_bp) }}</dd></div>
      <div><dt>净到货率</dt><dd>{{ percent(t.delivered_bp) }}</dd></div>
      <div><dt>延误明细行</dt><dd>{{ numeric(t.late) }}</dd></div>
    </dl>
    <div class="tools">
      <div class="segments">
        <button :aria-pressed="dimension==='delivery'" @click="dimension='delivery'">履约表现</button>
        <button :aria-pressed="dimension==='quantity'" @click="dimension='quantity'">订货与到货</button>
      </div>
      <SearchInput v-model="q" :placeholder="'查找'+groups[group]"/>
      <select v-model="focus" aria-label="交付情况">
        <option value="">全部记录</option><option value="late">有延误</option><option value="bads">拒收或退供</option><option value="pending">尚在途</option>
      </select>
    </div>
    <div class="grid-wrap">
      <table class="grid-table">
        <thead><tr>
          <th>{{ groups[group] }}</th><th class="num">单数</th><th class="num">行数</th><th class="num">净入库额</th>
          <template v-if="dimension==='delivery'">
            <th class="num">按期率</th><th class="num">按期足量</th><th class="num">净到货率</th><th class="num">延误行数</th>
            <th class="num">平均延误天</th><th class="num">拒收率</th><th class="num">退供率</th>
          </template>
          <template v-else>
            <th class="num">订货量</th><th class="num">净入库</th><th class="num">拒收量</th><th class="num">退供量</th>
            <th class="num">在途量</th><th class="num">净缺口</th>
          </template>
        </tr></thead>
        <tbody><tr v-for="r in portion" :key="r.key+r.currency">
          <td><button class="btn-link" @click="inspect=r">{{ r.name||r.key }}</button><span v-if="r.name" class="aux mono">{{ r.key }}</span></td>
          <td class="num">{{ numeric(r.documents) }}</td><td class="num">{{ numeric(r.lines) }}</td>
          <td class="num weight">{{ money(r.received_amount,r.currency) }}<span class="aux">{{ r.currency }}</span></td>
          <template v-if="dimension==='delivery'">
            <td class="num">{{ percent(r.timely_bp) }}</td><td class="num">{{ percent(r.complete_bp) }}</td><td class="num">{{ percent(r.delivered_bp) }}</td>
            <td class="num" :class="{warning:r.late}">{{ numeric(r.late) }}</td><td class="num">{{ numeric(r.average_delay) }}</td>
            <td class="num">{{ percent(r.rejection_bp) }}</td><td class="num">{{ percent(r.return_bp) }}</td>
          </template>
          <template v-else>
            <td class="num">{{ qty(r.ordered_milli) }}</td><td class="num">{{ qty(r.received_milli) }}</td>
            <td class="num">{{ qty(r.refused_milli) }}</td><td class="num">{{ qty(r.returned_milli) }}</td>
            <td class="num">{{ qty(r.in_transit_milli) }}</td><td class="num">{{ qty(r.gap_milli) }}</td>
          </template>
        </tr></tbody>
      </table>
    </div>
    <Pager v-model="page" v-model:size="size" :total="count"/>
  </AsyncState>
  <Modal v-if="inspect" :title="(inspect.name||inspect.key)+' · 交付明细'" :subtitle="from+' 至 '+to+'　'+inspect.currency" size="xl" @close="inspect=undefined">
    <AsyncState :error="journal.error.value" :loading="journal.loading.value" :empty="!n" @retry="journal.refresh">
      <div class="grid-wrap line"><table class="grid-table">
        <thead><tr><th>采购单</th><th>商品</th><th>约定交期</th><th>实际交付</th><th class="num">订货</th><th class="num">净入库</th><th class="num">缺口</th><th>履约</th></tr></thead>
        <tbody><tr v-for="(r,i) in entries" :key="i">
          <td><RouterLink class="btn-link mono" :to="{path:'/hq/sourcing',query:{id:r.id}}">{{ r.id }}</RouterLink><div><StateTag :value="r.status" :terms="orderStates"/></div></td>
          <td>{{ r.name }}<span class="aux mono">{{ r.sku }}</span></td><td>{{ r.day }}</td><td>{{ shortDate(r.delivered_at) }}</td>
          <td class="num">{{ qty(r.qty_milli) }} {{ r.unit }}</td><td class="num">{{ qty(r.received_milli) }}</td><td class="num">{{ qty(r.gap_milli) }}</td>
          <td><span v-if="r.late_days" class="warning">延误 {{ r.late_days }} 天</span><span v-else-if="r.complete" class="success">按期足量</span>
            <span v-else>{{ r.timely?'按期未足量':'待交付' }}</span></td>
        </tr></tbody>
      </table></div>
      <Pager v-model="journalPage" v-model:size="journalSize" :total="n"/>
    </AsyncState>
  </Modal>
</template>
