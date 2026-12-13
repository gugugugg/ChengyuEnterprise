<script setup lang="ts">
import { computed,ref,watch } from 'vue'
import { Download } from 'lucide-vue-next'
import { type Query } from '@/core/rpc'
import { useRead } from '@/core/lists'
import { useRows } from '@/core/slice'
import { saveSheet } from '@/core/export'
import { currency } from '@/core/station'
import { money,percent,numeric } from '@/core/format'
import { reportNumber,reportExport,rankKeys,indicators,type Metric } from '@/core/reports'
import Pager from '@/shared/Pager.vue'
import AsyncState from '@/shared/AsyncState.vue'

interface Contribution {
  total:number
  rows:{
    rank:number
    code:string
    name:string
    net:number
    value:number
    running:number
    share_bp:number|null
    cumulative_bp:number|null
    class:string
    tied:boolean
  }[]
  levels:{name:string;size:number;net:number}[]
}
const props=defineProps<{group:string;title:string;criteria:Query}>()
defineEmits<{open:[item:{code:string;name:string}]}>()
const metric=ref<Metric>('net')
const order=ref('desc')
const level=ref('')
const top=ref(0)
const a=ref(70)
const b=ref(90)
const {data,loading,error,refresh}=useRead<Contribution>('reports/sales/ranking',()=>({
  ...props.criteria,group:props.group,metric:metric.value,order:order.value,top:top.value,
  a_bp:Math.round(a.value*100),b_bp:Math.round(b.value*100),
}),()=>a.value>=0&&a.value<=b.value&&b.value<=100)
const rows=computed(()=>(data.value?.rows||[]).filter(r=>!level.value||r.class===level.value))
const {count,portion,page,size}=useRows(rows)
watch(data,()=>{level.value=''})
watch(rows,()=>{page.value=1})
const show=(n:number)=>reportNumber(n,metric.value,currency.value)
function download() {
  const out=(n:number)=>reportExport(n,metric.value,currency.value)
  saveSheet('贡献排名_'+props.title+'_'+props.criteria.from,[
    '排名','等级',props.title,'编码',indicators[metric.value],'贡献占比','累计','累计占比','净销售额（'+currency.value+'）',
  ],rows.value.map(r=>[
    r.rank,r.class,r.name,r.code,out(r.value),percent(r.share_bp),out(r.running),percent(r.cumulative_bp),reportExport(r.net,'net',currency.value),
  ]))
}
</script>

<template>
  <div class="tools">
    <select v-model="metric" aria-label="排名指标">
      <option v-for="k in rankKeys" :key="k" :value="k">{{ indicators[k] }}</option>
    </select>
    <select v-model="order" aria-label="排名顺序"><option value="desc">由高到低</option><option value="asc">由低到高</option></select>
    <select v-model.number="top" aria-label="名次范围">
      <option :value="0">全部名次</option><option v-for="n in [10,20,50,100]" :key="n" :value="n">前 {{ n }} 项</option>
    </select>
    <label class="field-inline">A 类至 <input type="number" v-model.number="a" :max="b" min="0" step="1"> %</label>
    <label class="field-inline">B 类至 <input type="number" v-model.number="b" :min="a" max="100" step="1"> %</label>
    <span class="grow"/><button class="btn" @click="download" :disabled="!count"><Download :size="16"/>导出排名</button>
  </div>
  <AsyncState :loading="loading" :error="error" :empty="!count" :label="!data?'请调整 A、B 类累计占比':'当前范围没有销售记录'" @retry="refresh">
    <template v-if="data">
      <div class="tools">
        <div class="segments">
          <button :aria-pressed="level===''" @click="level=''">全部</button>
          <button v-for="r in data.levels" :key="r.name" :aria-pressed="level===r.name" @click="level=r.name">{{ r.name }} 类 {{ numeric(r.size) }}</button>
        </div>
        <span class="subtle">参与排名 {{ numeric(data.total) }} 项</span>
      </div>
      <div class="grid-wrap">
        <table class="grid-table">
          <thead><tr><th>排名</th><th>等级</th><th>{{ title }}</th><th class="num">{{ indicators[metric] }}</th><th class="num">贡献占比</th><th class="num">累计</th><th class="num">累计占比</th><th class="num">净销售额</th></tr></thead>
          <tbody><tr v-for="r in portion" :key="r.code">
            <td>{{ r.rank }} <small class="subtle" v-if="r.tied">并列</small></td>
            <td><span class="tag" :class="r.class==='A'?'green':r.class==='B'?'blue':''">{{ r.class }}</span></td>
            <td><button class="btn-link" @click="$emit('open',r)">{{ r.name }}</button><span v-if="r.name!==r.code" class="aux">{{ r.code }}</span></td>
            <td class="num weight">{{ show(r.value) }}</td><td class="num">{{ percent(r.share_bp) }}</td>
            <td class="num">{{ show(r.running) }}</td><td class="num">{{ percent(r.cumulative_bp) }}</td><td class="num">{{ money(r.net,currency) }}</td>
          </tr></tbody>
        </table>
      </div>
      <Pager :total="count" v-model="page" v-model:size="size"/>
    </template>
  </AsyncState>
</template>

<style scoped>
input[type=number] { width:67px }
</style>
