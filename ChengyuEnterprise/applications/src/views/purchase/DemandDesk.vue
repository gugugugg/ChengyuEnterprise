<script setup lang="ts">
import { computed,reactive,ref,shallowRef,watch } from 'vue'
import { ClipboardPlus,SlidersHorizontal,Store } from 'lucide-vue-next'
import { post,type Query } from '@/core/rpc'
import { useRead } from '@/core/lists'
import { useJump } from '@/core/params'
import { useAction } from '@/core/notices'
import { useRows } from '@/core/slice'
import { money,qty,numeric,toMinor,amountStep,shiftDays } from '@/core/format'
import { depot,depotCurrency,operator,today } from '@/core/station'
import { depotQuery } from '../stock/stock'
import AsyncState from '@/shared/AsyncState.vue'
import Modal from '@/shared/Modal.vue'
import SearchInput from '@/shared/SearchInput.vue'
import StateTag from '@/shared/StateTag.vue'
import Pager from '@/shared/Pager.vue'
import { type Advice,type Plan,type Demand,methods,signals } from './planning'
import DemandModel from './DemandModel.vue'

const emit=defineEmits<{created:[id:string]}>()
const {read}=useJump()
const query=ref(read('q',read('sku')))
const filters=reactive({
  category:read('category'),supplier:read('supplier'),bin:read('bin'),brand:'',
  as_of:shiftDays(today.value,1),scope:'',show:'',method:'',history_days:'',review_days:'',lead_days:'',
})
const draft=reactive({...filters})
const group=ref('items')
const panel=ref('')
const q=ref(query.value)
const criteria=computed<Query>(()=>({
  ...depotQuery(),...Object.fromEntries(Object.entries(filters).filter(([,v])=>v!=='')),q:q.value||undefined,
}))
const chosen=shallowRef(new Map<string,Demand>())
const page=ref(1)
const size=ref(40)
const sort=ref('')
const selected=ref('')
const title=ref('')
const ceiling=ref('')
const {data,loading,error,refresh}=useRead<Advice>('planning/demand',()=>({
  ...criteria.value,sort:sort.value,page:page.value,limit:size.value,
}))
const {working,perform,reason}=useAction()
const totals=computed(()=>data.value?.totals)
const inScope=computed(()=>chosen.value.size||data.value?.total||0)
const byVendor=useRows(()=>(data.value?.suppliers||[]).slice().sort((a,b)=>b.value-a.value))
const {page:vendorPage,size:vendorSize,portion:vendors,count:n}=byVendor
const onPage=computed(()=>data.value?.items.every(r=>chosen.value.has(r.sku)))
const labels:Record<string,string>={category:'部门',supplier:'供应商',bin:'货位',brand:'品牌',history_days:'历史天数',review_days:'补货间隔',lead_days:'供货天数'}
const highlights=computed(()=>Object.entries(filters).filter(([k,v])=>v&&labels[k]))
function select(row:Demand) {
  const next=new Map(chosen.value)
  if(next.has(row.sku)) next.delete(row.sku)
  else next.set(row.sku,row)
  chosen.value=next
}
function selectPage() {
  const next=new Map(chosen.value)
  for(const row of data.value?.items||[]) {
    if(onPage.value) next.delete(row.sku)
    else next.set(row.sku,row)
  }
  chosen.value=next
}
watch(criteria,()=>{
  page.value=vendorPage.value=1
  chosen.value=new Map()
})
watch([size,sort],()=>page.value=1)
function edit() {
  Object.assign(draft,filters)
  panel.value='filter'
}
function useSupplier(id:string) {
  filters.supplier=id
  group.value='items'
}
function start() {
  title.value=depot.value.name+' '+filters.as_of+' 补货'
  ceiling.value=''
  reason.value=''
  panel.value='new'
}
function create() {
  perform(async()=>{
    const payload={
      ...criteria.value,name:title.value,operator:operator.value,
      skus:chosen.value.size?[...chosen.value.keys()]:undefined,
      ceiling:ceiling.value===''?null:toMinor(ceiling.value,depotCurrency.value),
    }
    const created=await post<Plan>('planning/reviews',payload)
    panel.value=''
    emit('created',created.id)
  },true)
}
</script>

<template>
  <div class="tools">
    <SearchInput v-model="query" placeholder="货号、条码或品名" @submit="q=query.trim()" @clear="q=''"/>
    <select v-model="filters.show" aria-label="建议范围">
      <option value="">需要补货或逾期</option><option value="all">全部经营商品</option>
    </select>
    <button class="btn" @click="edit"><SlidersHorizontal :size="16"/>测算条件</button>
    <button class="btn" @click="q===query.trim()?refresh():q=query.trim()">查询</button>
    <span class="grow"/>
    <button class="btn-primary" :disabled="!inScope||loading" @click="start">
      <ClipboardPlus :size="16"/>发起审议<span v-if="chosen.size"> · {{ numeric(chosen.size) }}</span>
    </button>
  </div>
  <div class="scope-note row-tight wrap">
    <span>基准日 {{ filters.as_of }}</span><span>·</span>
    <span>{{ methods[filters.method]||'按供货策略测算' }}</span>
    <span v-if="filters.scope">· 仅低于补货点</span>
    <button v-for="([k,v]) in highlights" class="tag teal" :key="k" @click="filters[k as keyof typeof filters]=''">{{ labels[k] }} {{ v }} ×</button>
    <button class="btn-link push" v-if="chosen.size" @click="chosen=new Map()">清除选择</button>
  </div>
  <AsyncState :error="error" :loading="loading" @retry="refresh">
    <template v-if="totals&&data">
      <dl class="ribbon">
        <div><dt>参与测算</dt><dd>{{ numeric(totals.requested) }}</dd></div>
        <div><dt>建议补货品项</dt><dd>{{ numeric(totals.positive) }}</dd></div>
        <div><dt>交期内紧缺</dt><dd class="warning">{{ numeric(totals.urgent) }}</dd></div>
        <div><dt>供应商</dt><dd>{{ numeric(n) }}</dd></div>
        <div><dt>预计金额</dt><dd>{{ money(totals.value,depotCurrency) }}</dd></div>
      </dl>
      <div class="none" v-if="!data.total">
        <strong>{{ totals.requested?'尚无需要补货的商品':'未找到符合条件的在售商品' }}</strong>
        <button class="btn-link" v-if="filters.show!=='all'&&totals.requested" @click="filters.show='all'">查看全部经营商品</button>
        <button v-else class="btn-link" @click="edit">调整测算条件</button>
      </div>
      <template v-else>
        <div class="tools">
          <div class="segments">
            <button :aria-pressed="group==='items'" @click="group='items'">商品需求</button>
            <button :aria-pressed="group==='vendor'" @click="group='vendor'"><Store :size="15"/>按供应商</button>
          </div>
          <span class="grow"/>
          <select v-if="group==='items'" v-model="sort" aria-label="需求排序">
            <option value="">优先看紧缺</option><option value="cost">建议金额从高到低</option><option value="sku">货号升序</option>
          </select>
        </div>
        <template v-if="group==='items'">
          <div class="grid-wrap"><table class="grid-table">
            <thead><tr>
              <th class="fit"><input type="checkbox" aria-label="选择本页" :checked="onPage" @change="selectPage"></th>
              <th>商品</th><th>供应商</th><th class="num">可用</th><th class="num">待到货</th><th class="num">可销天数</th>
              <th class="num">目标量</th><th class="num">建议补货</th><th class="num">预计金额</th><th>预计到货</th><th class="stick fit"></th>
            </tr></thead>
            <tbody><tr v-for="r in data.items" :key="r.sku">
              <td><input type="checkbox" :aria-label="'选择'+r.sku" :checked="chosen.has(r.sku)" @change="select(r)"></td>
              <td><div class="main-item">{{ r.name }}</div><div class="row-tight"><span class="aux mono">{{ r.sku }}</span>
                <StateTag v-for="flag in r.markers" :key="flag" :value="flag" :terms="signals"/></div></td>
              <td>{{ r.supplier_name }}<span class="aux">{{ r.supplier }}</span></td>
              <td class="num">{{ qty(r.available_milli) }}</td><td class="num">{{ qty(r.on_order_milli) }}</td>
              <td class="num" :class="{warning:r.markers.includes('urgent')}">{{ numeric(r.due_days) }}</td>
              <td class="num">{{ qty(r.need_milli) }}</td><td class="num weight">{{ qty(r.advice_milli) }} {{ r.unit }}</td>
              <td class="num">{{ money(r.amount,depotCurrency) }}</td><td class="timestamp">{{ r.delivery }}</td>
              <td class="stick fit"><button class="btn-link" @click="selected=r.sku">测算明细</button></td>
            </tr></tbody>
          </table></div>
          <Pager v-model="page" v-model:size="size" :total="data.total"/>
        </template>
        <template v-else>
          <div class="grid-wrap"><table class="grid-table">
            <thead><tr><th>供应商</th><th class="num">品项</th><th class="num">订货数量</th><th class="num">订货金额</th>
              <th class="num">起订额</th><th class="num">差额</th><th>运费条件</th><th class="stick fit"></th></tr></thead>
            <tbody><tr v-for="r in vendors" :key="r.id">
              <td><div class="main-item">{{ r.name }}</div><span class="aux">{{ r.id }}</span></td>
              <td class="num">{{ numeric(r.items) }}</td><td class="num">{{ qty(r.qty_milli) }}</td>
              <td class="num weight">{{ money(r.value,depotCurrency) }}</td><td class="num">{{ money(r.minimum,depotCurrency) }}</td>
              <td class="num" :class="{warning:r.remaining}">{{ money(r.remaining,depotCurrency) }}</td>
              <td>{{ r.exempt?'可免运费':'未达免运费' }}</td>
              <td class="stick fit"><button class="btn-link" @click="useSupplier(r.id)">查看商品</button></td>
            </tr></tbody>
          </table></div>
          <Pager v-model="vendorPage" v-model:size="vendorSize" :total="n"/>
        </template>
      </template>
    </template>
  </AsyncState>
  <DemandModel v-if="selected" :sku="selected" :criteria="criteria" @close="selected=''" @method="value=>{filters.method=value;selected=''}"/>
  <Modal v-if="panel==='filter'" title="测算条件" :subtitle="depot.name" submit="重新测算" @close="panel=''" @submit="Object.assign(filters,draft);q=query.trim();panel=''">
    <div class="form-grid">
      <label class="field">测算基准日<input v-model="draft.as_of" type="date" required></label>
      <label class="field">商品范围<select aria-label="商品范围" v-model="draft.scope">
        <option value="">全部在售</option><option value="short">低于补货点</option></select></label>
      <label class="field">商品部门<input v-model.trim="draft.category" placeholder="完整名称"></label>
      <label class="field">品牌<input v-model.trim="draft.brand" placeholder="完整名称"></label>
      <label class="field">供应商编码<input v-model.trim="draft.supplier" placeholder="全部"></label>
      <label class="field">货位<input v-model.trim="draft.bin" placeholder="全部"></label>
      <label class="field">测算方法<select v-model="draft.method" aria-label="测算方法">
        <option value="">按供货策略</option><option v-for="(v,k) in methods" :key="k" :value="k">{{ v }}</option>
      </select></label>
      <label class="field">历史天数<input v-model="draft.history_days" type="number" min="1" placeholder="按供货策略"></label>
      <label class="field">供货天数<input v-model="draft.lead_days" type="number" min="0" placeholder="按供货策略"></label>
      <label class="field">补货间隔天数<input v-model="draft.review_days" type="number" min="1" placeholder="按供货策略"></label>
    </div>
  </Modal>
  <Modal v-if="panel==='new'" title="发起补货审议" :subtitle="depot.name+' · '+filters.as_of" submit="生成计划" size="sm" :pending="working" :error="reason" @submit="create" @close="panel=''">
    <div class="stack">
      <p>{{ chosen.size?'已选商品':'本次查询的全部商品' }} {{ numeric(inScope) }} 项。无建议量的商品可在计划内手工改量。</p>
      <label class="field">计划名称<input autofocus v-model.trim="title" required></label>
      <label class="field">采购额度 · {{ depotCurrency }}<input v-model="ceiling" type="number" :step="amountStep(depotCurrency)" min="0" placeholder="不设额度"></label>
    </div>
  </Modal>
</template>

<style scoped>
.none { display:grid; justify-items:center; gap:14px; padding:54px 14px }
</style>
