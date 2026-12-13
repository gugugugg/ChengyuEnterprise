<script setup lang="ts">
import { computed,ref,watch } from 'vue'
import { ArrowDown,ArrowUp,Download,Printer,SlidersHorizontal } from 'lucide-vue-next'
import { type Query } from '@/core/rpc'
import { useRead } from '@/core/lists'
import { useRows } from '@/core/slice'
import { currency,shop } from '@/core/station'
import { saveSheet } from '@/core/export'
import { printSheets } from '@/core/paper'
import { numeric,ratio } from '@/core/format'
import { indicators,reportNumber,reportExport,type SalesReport,type SalesRow,type Metric } from '@/core/reports'
import TrendChart from '@/shared/TrendChart.vue'
import AsyncState from '@/shared/AsyncState.vue'
import Pager from '@/shared/Pager.vue'
import Modal from '@/shared/Modal.vue'

const props=defineProps<{group:string;criteria:Query;chronological:boolean}>()
defineEmits<{open:[item:SalesRow]}>()
const {data,loading,error,refresh}=useRead<SalesReport>('reports/sales',()=>({...props.criteria,group:props.group}))
const metric=ref<Metric>('net')
const focus:Metric[]=['net','sales','tickets','margin','refunds','quantity']
const columns=ref<Metric[]>(['tickets','quantity','sales','refunds','net','average','margin','margin_bp','share_bp'])
const draft=ref<Metric[]>([])
const editing=ref(false)
const order=ref('')
const desc=ref(false)
const chart=ref(true)
const rows=computed(()=>{
  const list=data.value?.rows||[]
  const key=order.value
  if(!key) return list
  const select=(r:SalesRow)=>key==='name'?r.name:r[key as Metric]??0
  return [...list].sort((a,b)=>{
    const x=select(a),y=select(b)
    return (x===y?0:x<y?-1:1)*(desc.value?-1:1)
  })
})
const {page,size,count,portion}=useRows(rows)
watch(data,()=>{page.value=1;order.value=''})
function sort(k:string) {
  desc.value=order.value===k?!desc.value:k!=='name'
  order.value=k
  page.value=1
}
function configure() {
  draft.value=columns.value.slice()
  editing.value=true
}
function save() {
  columns.value=draft.value.slice()
  editing.value=false
  order.value=''
}
const top=computed(()=>[...(data.value?.rows||[])].sort((a,b)=>(b[metric.value]||0)-(a[metric.value]||0)).slice(0,8))
const base=computed(()=>Math.max(1,...top.value.map(r=>Math.abs(r[metric.value]||0))))
const trend=computed(()=>data.value?.rows.map(r=>({label:r.name,value:r[metric.value]}))||[])
function sheet(print=false) {
  const report=data.value!
  const headings=[report.title,'编码',...columns.value.map(k=>indicators[k])]
  const body=rows.value.map(r=>[r.name,r.code,...columns.value.map(k=>reportExport(r[k],k,currency.value))])
  body.push(['合计','',...columns.value.map(k=>reportExport(report.totals[k],k,currency.value))])
  if(print) printSheets({
    title:report.title+'销售汇总',meta:[shop.value.name+'　'+report.from+' 至 '+report.to+'　'+currency.value],
    columns:headings,rows:body,
  })
  else saveSheet(shop.value.id+'_'+report.title+'销售汇总_'+report.from+'_'+report.to,headings,body)
}
</script>

<template>
  <AsyncState :loading="loading" :error="error" :empty="!data?.rows.length" label="当前范围没有销售记录" @retry="refresh">
    <template v-if="data">
      <div class="tools">
        <div class="segments">
          <button v-for="k in focus" :key="k" :aria-pressed="metric===k" @click="metric=k;chart=true">{{ indicators[k] }}</button>
        </div>
        <span class="grow"/>
        <button class="btn-link" @click="chart=!chart">{{ chart?'收起图表':'展开图表' }}</button>
        <button class="btn" @click="configure"><SlidersHorizontal :size="15"/>列设置</button>
        <button class="btn" @click="sheet()"><Download :size="15"/>导出</button>
        <button class="btn" @click="sheet(true)"><Printer :size="15"/>打印</button>
      </div>
      <div class="visual" v-if="chart">
        <div class="row-between wrap">
          <div class="row-tight">
            <span class="subtle">{{ indicators[metric] }}</span>
            <strong class="price-big">{{ reportNumber(data.totals[metric],metric,currency,true) }}</strong>
          </div>
          <span class="subtle">{{ numeric(data.size) }} 个分组{{ !chronological&&data.size>8?'　·　图表展示前 8 项':'' }}</span>
        </div>
        <TrendChart v-if="chronological" :series="trend" :metric="metric" :label="indicators[metric]" :unit="currency" :height="206"/>
        <div v-else class="bars">
          <button v-for="r in top" :key="r.code" @click="$emit('open',r)">
            <span :title="r.name">{{ r.name }}</span>
            <i><em :class="{loss:(r[metric]||0)<0}" :style="{width:ratio(Math.abs(r[metric]||0),base)+'%'}"/></i>
            <b>{{ reportNumber(r[metric],metric,currency) }}</b>
          </button>
        </div>
      </div>
      <div class="grid-wrap">
        <table class="grid-table">
          <thead><tr>
            <th><button class="row-tight" @click="sort('name')">{{ data.title }}<component v-if="order==='name'" :is="desc?ArrowDown:ArrowUp" :size="13"/></button></th>
            <th v-for="k in columns" :key="k" class="num">
              <button @click="sort(k)">{{ indicators[k] }} <component v-if="order===k" :is="desc?ArrowDown:ArrowUp" :size="12"/></button>
            </th>
          </tr></thead>
          <tbody>
            <tr class="totals">
              <td>合计</td><td class="num" v-for="k in columns" :key="k">{{ reportNumber(data.totals[k],k,currency) }}</td>
            </tr>
            <tr v-for="r in portion" :key="r.code">
              <td><button class="btn-link" @click="$emit('open',r)">{{ r.name }}</button><span class="aux" v-if="r.code!==r.name">{{ r.code }}</span></td>
              <td class="num" v-for="k in columns" :key="k" :class="{weight:k===metric,warning:(r[k]||0)<0}">{{ reportNumber(r[k],k,currency) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <Pager :total="count" v-model="page" v-model:size="size"/>
      <p class="scope-note">客单价取销售收款额除以交易笔数。毛利按含税净销售额减成本计算。</p>
    </template>
  </AsyncState>
  <Modal v-if="editing" title="销售汇总列" submit="应用" :disabled="!draft.length" @close="editing=false" @submit="save">
    <div class="form-grid three">
      <label v-for="(label,k) in indicators" :key="k" class="field-inline"><input type="checkbox" v-model="draft" :value="k">{{ label }}</label>
    </div>
  </Modal>
</template>

<style scoped>
.visual { padding:0 var(--space) var(--space) }
.bars { display:grid; grid-template-columns:1fr 1fr; gap:11px 5%; margin-top:15px }
.bars button { display:grid; align-items:center; gap:12px; grid-template-columns:minmax(68px,1fr) 1.4fr 97px; text-align:left; font-size:13px }
.bars button:hover { color:var(--sea) }
.bars span { white-space:nowrap; text-overflow:ellipsis; overflow:hidden }
.bars i { background:var(--light); height:9px; border-radius:3px }
.bars em { display:block; height:100%; border-radius:3px; background:var(--sea) }
.bars em.loss { background:var(--copper) }
.bars b { text-align:right; font:550 14px var(--font-number) }
.totals { background:var(--mist); font-weight:var(--strong) }
@media(max-width:850px){.bars {grid-template-columns:1fr}}
@media(max-width:460px){.bars button {gap:6px; grid-template-columns:1fr 1fr 76px}.segments {overflow-x:auto;max-width:100%}}
</style>
