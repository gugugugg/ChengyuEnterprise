<script setup lang="ts">
import { computed,ref,watch } from 'vue'
import { Download } from 'lucide-vue-next'
import { useRead } from '@/core/lists'
import { useRows } from '@/core/slice'
import { type Query } from '@/core/rpc'
import { currency } from '@/core/station'
import { saveSheet } from '@/core/export'
import { percent } from '@/core/format'
import {
  comparisons,compareKeys,indicators,reportNumber,reportExport,changeText,type Comparison,type Metric,
} from '@/core/reports'
import AsyncState from '@/shared/AsyncState.vue'
import Pager from '@/shared/Pager.vue'

const props=defineProps<{group:string;criteria:Query;title:string}>()
defineEmits<{open:[item:{code:string;name:string}]}>()
const compare=ref('previous')
const from=ref('')
const to=ref('')
const metric=ref<Metric>('net')
const order=ref('current')
const ready=computed(()=>compare.value!=='custom'||!!(from.value&&to.value&&from.value<=to.value))
const {data,error,loading,refresh}=useRead<Comparison>('reports/sales/comparison',()=>({
  ...props.criteria,group:props.group,comparison:compare.value,
  prior_from:compare.value==='custom'?from.value:undefined,prior_to:compare.value==='custom'?to.value:undefined,
}),ready)
const totals=computed(()=>data.value?.totals[metric.value])
const rows=computed(()=>{
  const values=(data.value?.rows||[]).map(r=>({...r,...r.measures[metric.value]}))
  if(order.value==='variance') return values.sort((a,b)=>b.variance-a.variance)
  if(order.value==='loss') return values.sort((a,b)=>a.variance-b.variance)
  if(order.value==='current') return values.sort((a,b)=>b.current-a.current)
  return values.sort((a,b)=>a.code.localeCompare(b.code))
})
const {count,portion,page,size}=useRows(rows)
watch(rows,()=>{page.value=1})
const show=(v:number)=>reportNumber(v,metric.value,currency.value)
function download() {
  const report=data.value!
  const out=(v:number)=>reportExport(v,metric.value,currency.value)
  saveSheet('销售比较_'+report.current.from+'_'+report.current.to,[
    props.title,'编码','比较期编码','指标','本期','比较期','变动','增幅',
  ],rows.value.map(r=>[r.name,r.code,r.previous_code,indicators[metric.value],out(r.current),out(r.previous),out(r.variance),percent(r.growth_bp)]))
}
</script>

<template>
  <div class="tools">
    <select v-model="metric" aria-label="比较指标">
      <option v-for="k in compareKeys" :key="k" :value="k">{{ indicators[k] }}</option>
    </select>
    <select v-model="compare" aria-label="比较周期">
      <option v-for="(v,k) in comparisons" :key="k" :value="k">{{ v }}</option><option value="custom">指定期间</option>
    </select>
    <template v-if="compare==='custom'">
      <input type="date" v-model="from" :max="to" aria-label="比较起日"><span>至</span>
      <input type="date" v-model="to" :min="from" aria-label="比较止日">
    </template>
    <select v-model="order" aria-label="比较排序">
      <option value="current">本期从高到低</option><option value="variance">增量最大优先</option>
      <option value="loss">降幅最大优先</option><option value="code">按编码</option>
    </select>
    <span class="grow"/><button class="btn" @click="download" :disabled="!count"><Download :size="16"/>导出比较</button>
  </div>
  <AsyncState :loading="loading" :error="error" :empty="!data" label="请指定比较期" @retry="refresh">
    <template v-if="data&&totals">
      <p class="scope-note">比较期　{{ data.previous.from }} 至 {{ data.previous.to }}　·　当前指标 {{ indicators[metric] }}。</p>
      <dl class="ribbon">
        <div><dt>本期</dt><dd>{{ show(totals.current) }}</dd></div>
        <div><dt>比较期</dt><dd>{{ show(totals.previous) }}</dd></div>
        <div><dt>变动</dt><dd>{{ show(totals.variance) }}</dd></div>
        <div><dt>增幅</dt><dd>{{ changeText(totals.growth_bp) }}</dd></div>
      </dl>
      <div class="grid-wrap" v-if="count">
        <table class="grid-table">
          <thead><tr><th>{{ title }}</th><th>比较项编码</th><th class="num">本期</th><th class="num">比较期</th><th class="num">变动</th><th class="num">增幅</th></tr></thead>
          <tbody><tr v-for="r in portion" :key="r.code">
            <td><button class="btn-link" @click="$emit('open',r)">{{ r.name }}</button><span v-if="r.code!==r.name" class="aux">{{ r.code }}</span></td>
            <td>{{ r.previous_code||'—' }}</td><td class="num weight">{{ show(r.current) }}</td>
            <td class="num">{{ show(r.previous) }}</td><td class="num">{{ show(r.variance) }}</td>
            <td class="num" :class="r.variance<0?'warning':'success'">{{ changeText(r.growth_bp) }}</td>
          </tr></tbody>
        </table>
      </div>
      <Pager v-if="count" v-model="page" v-model:size="size" :total="count"/>
      <p class="scope-note">分组表列出本期出现的项目。比较期无基数时，增幅留空。</p>
    </template>
  </AsyncState>
</template>
