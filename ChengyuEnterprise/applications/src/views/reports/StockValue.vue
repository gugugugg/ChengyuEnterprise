<script setup lang="ts">
import { computed,ref,watch } from 'vue'
import { Download,ArrowUpDown } from 'lucide-vue-next'
import { numeric,money,percent,qty } from '@/core/format'
import { useRead } from '@/core/lists'
import { useJump } from '@/core/params'
import { useRows } from '@/core/slice'
import { depotCurrency,depotId } from '@/core/station'
import { depotQuery } from '../stock/stock'
import { criteria,exportBalances,type PositionTable,type PositionRow } from './balance'
import AsyncState from '@/shared/AsyncState.vue'
import Pager from '@/shared/Pager.vue'
import SearchInput from '@/shared/SearchInput.vue'
import Modal from '@/shared/Modal.vue'

const {read,move}=useJump()
const group=ref(read('group','category'))
const balance=ref(read('balance'))
const active=ref('')
const keyword=ref(read('q'))
const q=ref(keyword.value)
const measures:Record<string,string>={
  value:'库存成本',retail:'零售总额',available_milli:'可用数量',low_stock:'低库存品项',shortage_milli:'补货缺口',
  products:'品项数',margin_bp:'预计毛利率',availability_bp:'可用率',
}
const sort=ref('value')
const desc=ref(true)
const pageType=ref('cost')
const detail=ref<PositionRow>()
const parent=ref<{group:string;code:string;name:string}>()
const {data,loading,error,refresh}=useRead<PositionTable>('reports/inventory',()=>({
  ...depotQuery(),group:group.value,sort:sort.value,order:desc.value?'desc':'asc',
  balance:balance.value,active:active.value,q:q.value,
  ...(parent.value&&{[parent.value.group]:parent.value.code}),
}))
const totals=computed(()=>data.value?.totals)
const {page,size,count,portion}=useRows(()=>data.value?.rows||[])
watch(data,()=>page.value=1)
const cost=(value:number)=>money(value,depotCurrency.value)
function download() {
  if(data.value) exportBalances(
    '库存结构_'+depotId.value+'_'+data.value.date,criteria[group.value],
    data.value.rows.map(r=>({...r,currency:depotCurrency.value})),
  )
}
function open(row:PositionRow) {
  if(group.value==='sku') return move('/hq/inventory',{detail:row.code})
  parent.value={group:group.value,code:row.code,name:row.name}
  group.value='sku'
}
function back() {
  if(parent.value) group.value=parent.value.group
  parent.value=undefined
}
</script>

<template>
  <div class="tools">
    <SearchInput v-model="keyword" placeholder="货号、条码或品名" @submit="q=keyword.trim()" @clear="q=''"/>
    <select v-if="!parent" v-model="group" aria-label="库存分组">
      <option v-for="(name,k) in criteria" :key="k" :value="k">{{ name }}</option>
    </select>
    <button v-else class="tag teal" @click="back">{{ criteria[parent.group] }} · {{ parent.name }} ×</button>
    <select v-model="balance" aria-label="余额条件">
      <option value="">全部余额</option><option value="empty">零库存</option><option value="positive">有库存</option>
      <option value="low">低库存</option><option value="blocked">有冻结</option>
    </select>
    <select v-model="active" aria-label="销售状态"><option value="">全部商品</option><option value="1">在售</option><option value="0">停售</option></select>
    <button class="btn-primary" @click="q=keyword.trim()">查询</button>
    <span class="grow"/><button class="btn" :disabled="!count" @click="download"><Download :size="16"/>导出库存</button>
  </div>
  <AsyncState :loading="loading" :error="error" :empty="!count" label="当前范围没有存货记录" @retry="refresh">
    <template v-if="totals">
      <dl class="ribbon">
        <div><dt>库存成本</dt><dd>{{ cost(totals.value) }}</dd></div>
        <div><dt>零售总额</dt><dd>{{ cost(totals.retail) }}</dd></div>
        <div><dt>预计毛利率</dt><dd>{{ percent(totals.margin_bp) }}</dd></div>
        <div><dt>商品数</dt><dd>{{ numeric(totals.products) }}</dd></div>
        <div><dt>低库存品项</dt><dd class="warning">{{ numeric(totals.low_stock) }}</dd></div>
        <div><dt>可用率</dt><dd>{{ percent(totals.availability_bp) }}</dd></div>
      </dl>
      <div class="tools">
        <div class="segments">
          <button :aria-pressed="pageType==='cost'" @click="pageType='cost'">价值构成</button>
          <button :aria-pressed="pageType==='quantity'" @click="pageType='quantity'">数量占用</button>
        </div>
        <span class="grow"/>
        <label class="field-inline">排序<select v-model="sort" aria-label="排序指标">
          <option v-for="(v,k) in measures" :key="k" :value="k">{{ v }}</option>
        </select></label>
        <button class="btn" @click="desc=!desc"><ArrowUpDown :size="15"/>{{ desc?'降序':'升序' }}</button>
      </div>
      <div class="grid-wrap">
        <table class="grid-table">
          <thead><tr>
            <th>{{ criteria[group] }}</th><th class="num">品项</th>
            <template v-if="pageType==='cost'">
              <th class="num">库存成本</th><th>成本占比</th><th class="num">零售总额</th>
              <th class="num">预计毛利</th><th class="num">毛利率</th><th class="num">冻结占款</th>
            </template>
            <template v-else>
              <th class="num">账面</th><th class="num">冻结</th><th class="num">预留</th><th class="num">可用</th>
              <th class="num">可用率</th><th class="num">零库存</th><th class="num">补货缺口</th>
            </template>
            <th class="num">低库存</th><th class="stick fit"></th>
          </tr></thead>
          <tbody><tr v-for="r in portion" :key="r.code">
            <td><button class="btn-link" @click="open(r)">{{ r.name }}</button><span v-if="r.code!==r.name" class="aux mono">{{ r.code }}</span></td>
            <td class="num">{{ numeric(r.products) }}</td>
            <template v-if="pageType==='cost'">
              <td class="num weight">{{ cost(r.value) }}</td>
              <td><div class="share"><span><i :style="{width:percent(r.share_bp)}"/></span>{{ percent(r.share_bp) }}</div></td>
              <td class="num">{{ cost(r.retail) }}</td><td class="num">{{ cost(r.realizable) }}</td>
              <td class="num">{{ percent(r.margin_bp) }}</td><td class="num">{{ cost(r.blocked_value) }}</td>
            </template>
            <template v-else>
              <td class="num">{{ qty(r.qty_milli) }}</td><td class="num">{{ qty(r.blocked_milli) }}</td>
              <td class="num">{{ qty(r.reserved_milli) }}</td><td class="num weight">{{ qty(r.available_milli) }}</td>
              <td class="num">{{ percent(r.availability_bp) }}</td><td class="num">{{ numeric(r.empty) }}</td>
              <td class="num">{{ qty(r.shortage_milli) }}</td>
            </template>
            <td class="num" :class="{warning:r.low_stock>0}">{{ numeric(r.low_stock) }}</td>
            <td class="stick fit"><button class="btn-link" @click="detail=r">明细</button></td>
          </tr></tbody>
        </table>
      </div>
      <Pager v-model="page" v-model:size="size" :total="count"/>
    </template>
  </AsyncState>
  <Modal v-if="detail" :title="detail.name" :subtitle="criteria[group]+' · '+detail.code+' · '+depotCurrency" @close="detail=undefined">
    <div class="stack-wide">
      <div class="grid-wrap line">
        <table class="grid-table">
          <thead><tr><th>库存组成</th><th class="num">数量</th><th class="num">成本</th></tr></thead>
          <tbody>
            <tr><td>可用</td><td class="num">{{ qty(detail.available_milli) }}</td><td class="num">{{ cost(detail.available_value) }}</td></tr>
            <tr><td>预留</td><td class="num">{{ qty(detail.reserved_milli) }}</td><td class="num">{{ cost(detail.reserved_value) }}</td></tr>
            <tr><td>冻结</td><td class="num">{{ qty(detail.blocked_milli) }}</td><td class="num">{{ cost(detail.blocked_value) }}</td></tr>
            <tr class="weight"><td>账面总计</td><td class="num">{{ qty(detail.qty_milli) }}</td><td class="num">{{ cost(detail.value) }}</td></tr>
          </tbody>
        </table>
      </div>
      <dl class="detail-grid three">
        <div><dt>低库存</dt><dd>{{ numeric(detail.low_stock) }}</dd></div>
        <div><dt>库存为零</dt><dd>{{ numeric(detail.empty) }}</dd></div>
        <div><dt>负库存</dt><dd>{{ numeric(detail.negative) }}</dd></div>
        <div><dt>已停售</dt><dd>{{ numeric(detail.inactive) }}</dd></div>
        <div><dt>补货缺口</dt><dd>{{ qty(detail.shortage_milli) }}</dd></div>
        <div><dt>成本占比</dt><dd>{{ percent(detail.share_bp) }}</dd></div>
      </dl>
    </div>
    <template #actions><button class="btn-primary" @click="open(detail);detail=undefined">查看商品</button></template>
  </Modal>
</template>

<style scoped>
.share { display:flex; align-items:center; gap:10px; font:14px var(--font-number) }
.share span { background:var(--light); overflow:hidden; height:7px; width:84px; border-radius:4px }
.share i { background:var(--sea); height:100%; display:block; border-radius:4px }
</style>
