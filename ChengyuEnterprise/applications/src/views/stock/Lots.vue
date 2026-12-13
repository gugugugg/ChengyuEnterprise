<script setup lang="ts">
import { ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { Clock3, Filter, RefreshCw, ScanSearch } from 'lucide-vue-next'
import { depot, depotId, depotCurrency, today } from '@/core/station'
import { useList } from '@/core/lists'
import { useJump } from '@/core/params'
import { fromMinor, qty, shortDate, stamp } from '@/core/format'
import type { ColumnSpec } from '@/core/export'
import RecordSet from '@/shared/RecordSet.vue'
import Download from '@/shared/Download.vue'
import DocRef from '@/shared/DocRef.vue'
import StateTag from '@/shared/StateTag.vue'
import SearchInput from '@/shared/SearchInput.vue'
import { type Lot, depotQuery } from './stock'
import { type LogLine, qualityTerms, condition, remainingDays } from './quality'
import LotCard from './LotCard.vue'
import BatchTrace from './BatchTrace.vue'

const { read } = useJump()
const route = useRoute()
const selected = ref(read('id'))
const trace = ref(Boolean(read('trace')))
const log = ref(read('tab')==='conditions')
const sku = ref(read('sku'))
const batch = ref(read('batch'))
const bin = ref(read('bin'))
const receipt = ref(read('receipt'))
const supplier = ref(read('supplier'))
const advanced = ref(Boolean(sku.value||batch.value||bin.value||receipt.value||supplier.value))
const staff = ref('')
const state = ref(read('status'))
const days = ref(read('days'))
const empty = ref(false)
const base = () => ({...depotQuery(),sku:sku.value,batch:batch.value,status:state.value})
const feed = useList<Lot>('stock/lots', () => ({
  ...base(),days:days.value,empty:empty.value||undefined,
  receipt:receipt.value,supplier_id:supplier.value,bin:bin.value,
}), {enabled:()=>!log.value})
const audit = useList<LogLine>('stock/conditions', () => ({
  ...base(),operator:staff.value,
}),{enabled:log})
const columns: ColumnSpec<Lot>[] = [
  ['仓库',r=>r.warehouse_id],
  ['批次号',r=>r.id],
  ['生产批号',r=>r.batch],
  ['货号',r=>r.sku],
  ['商品',r=>r.name],
  ['货位',r=>r.bin],
  ['数量',r=>r.qty_milli/1000],
  ['单位',r=>r.unit],
  ['成本',r=>fromMinor(r.cost,depotCurrency.value)],
  ['生产日期',r=>r.made],
  ['到期日',r=>r.expires],
  ['质量状态',r=>condition(r.status)],
  ['来源',r=>r.receipt],
  ['供应商',r=>r.supplier_id],
  ['入库时间',r=>r.received_at],
]
const logColumns: ColumnSpec<LogLine>[] = [
  ['仓库',r=>r.warehouse_id],['记录号',r=>r.id],['时间',r=>r.created_at],
  ['批次',r=>r.lot_id],['批号',r=>r.batch],['货号',r=>r.sku],['商品',r=>r.name],
  ['原状态',r=>condition(r.previous)],['新状态',r=>condition(r.status)],
  ['原因',r=>r.reason],['经办',r=>r.operator],
]
const limits = [
  {name:'已过期',value:'0'},
  {name:'今天及以前',value:'1'},
  {name:'到期不超过 7 天',value:'8'},
  {name:'到期不超过 30 天',value:'31'},
  {name:'到期不超过 90 天',value:'91'},
]
function reload() {
  if (log.value) audit.refresh()
  else feed.refresh()
}
function clear() {
  state.value = staff.value = days.value = sku.value = batch.value = receipt.value = bin.value = supplier.value = ''
  empty.value = false
  feed.search.value = ''
  feed.find()
}
watch(() => route.query.id, () => {selected.value=read('id')})
</script>

<template>
  <main class="work-page">
    <header class="page-heading">
      <div><h1>批次与质检</h1><p>{{ depot.name }}　·　效期基准 {{ today }}</p></div>
      <div class="actions">
        <Download
          v-if="log" path="stock/conditions" :columns="logColumns" :query="audit.params.value"
          :file="'质检记录_'+depotId+'_'+today"
        />
        <Download
          v-else path="stock/lots" :columns="columns" :query="feed.params.value"
          :file="'批次清册_'+depotId+'_'+today"
        />
        <button class="btn-primary" @click="trace=true"><ScanSearch :size="16"/>跨仓追溯</button>
      </div>
    </header>

    <section class="surface">
      <div class="tabs">
        <button :aria-pressed="!log" @click="log=false">批次清册</button>
        <button :aria-pressed="log" @click="log=true">质检记录</button>
      </div>
      <div class="tools">
        <SearchInput v-if="!log" v-model="feed.search.value" placeholder="商品、货号、生产批号或批次号" @submit="feed.find"/>
        <input v-else v-model.trim="staff" placeholder="经办人全名" aria-label="经办人全名">
        <select v-model="state" aria-label="质量状态">
          <option value="">全部质量状态</option>
          <option v-for="([name],key) in qualityTerms" :key="key" :value="key">{{ name }}</option>
        </select>
        <template v-if="!log">
          <select v-model="days" aria-label="效期范围">
            <option value="">不限效期</option>
            <option v-for="t in limits" :key="t.value" :value="t.value">{{ t.name }}</option>
          </select>
          <label class="option"><input v-model="empty" type="checkbox">含已出清</label>
        </template>
        <button class="btn" @click="advanced=!advanced"><Filter :size="15"/>精确筛选</button>
        <button class="btn-link" @click="clear">清除</button>
        <button class="btn-icon push" aria-label="刷新" @click="reload"><RefreshCw :size="16"/></button>
      </div>
      <div class="tools details" v-if="advanced">
        <label class="field-inline">货号<input v-model.trim="sku" placeholder="完整货号"></label>
        <label class="field-inline">批号<input v-model.trim="batch" placeholder="生产批号"></label>
        <template v-if="!log">
          <label class="field-inline">货位<input v-model.trim="bin" placeholder="货位编码"></label>
          <label class="field-inline">来源<input v-model.trim="receipt" placeholder="入库单号"></label>
          <label class="field-inline">供应商<input v-model.trim="supplier" placeholder="供应商编码"></label>
        </template>
      </div>
      <RecordSet v-if="!log" :source="feed" v-slot="{items}" scroll>
        <table class="grid-table">
          <thead>
            <tr>
              <th>商品 / 货号</th><th>生产批号</th><th>货位</th><th>入库日期</th><th>到期日</th>
              <th class="num">余量</th><th>质量状态</th><th class="stick">操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="r in items" :key="r.id" class="clickable" @click="selected=r.id">
              <td><div class="main-item">{{ r.name }}</div><span class="aux">{{ r.sku }}</span></td>
              <td><DocRef :code="r.batch" label="生产批号"/></td>
              <td class="mono">{{ r.bin }}</td>
              <td class="timestamp">{{ shortDate(r.received_at) }}</td>
              <td class="timestamp">
                {{ shortDate(r.expires) }}
                <span class="expiry" v-if="remainingDays(r.expires,today)">
                  <Clock3 :size="12"/>{{ remainingDays(r.expires,today) }}
                </span>
              </td>
              <td class="num weight">{{ qty(r.qty_milli) }} <span class="subtle">{{ r.unit }}</span></td>
              <td><StateTag :value="r.status" :terms="qualityTerms"/></td>
              <td class="stick fit">
                <button class="btn-link" @click.stop="selected=r.id">{{ r.qty_milli?'查看与处理':'查看' }}</button>
              </td>
            </tr>
          </tbody>
        </table>
      </RecordSet>
      <RecordSet v-else :source="audit" v-slot="{items}" scroll label="暂无质检记录">
        <table class="grid-table">
          <thead><tr><th>时间 / 记录号</th><th>商品</th><th>批号</th><th>原状态</th><th>新状态</th><th>原因</th><th>经办</th><th>批次</th></tr></thead>
          <tbody>
            <tr v-for="r in items" :key="r.id">
              <td class="timestamp">{{ stamp(r.created_at) }}<span class="aux">{{ r.id }}</span></td>
              <td><div class="main-item">{{ r.name }}</div><span class="aux">{{ r.sku }}</span></td>
              <td class="mono">{{ r.batch }}</td>
              <td>{{ condition(r.previous) }}</td>
              <td><StateTag :value="r.status" :terms="qualityTerms"/></td>
              <td class="memo">{{ r.reason }}</td><td>{{ r.operator }}</td>
              <td><button class="btn-link" @click="selected=r.lot_id">查看</button></td>
            </tr>
          </tbody>
        </table>
      </RecordSet>
    </section>
    <LotCard v-if="selected" :key="selected" :id="selected" @close="selected=''" @changed="reload" @open="selected=$event"/>
    <BatchTrace v-if="trace" :batch="batch" :sku="sku" @close="trace=false" @changed="reload"/>
  </main>
</template>

<style scoped>
.details { padding-top: 0 }
.details input { width: 128px }
.expiry { display: flex; align-items: center; gap: 5px; font-size: 12px; color: var(--copper) }
</style>
