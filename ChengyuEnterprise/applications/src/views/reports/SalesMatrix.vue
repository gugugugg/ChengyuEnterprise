<script setup lang="ts">
import { computed,ref,watch } from 'vue'
import { Download } from 'lucide-vue-next'
import { type Query } from '@/core/rpc'
import { useRead } from '@/core/lists'
import { useRows } from '@/core/slice'
import { currency } from '@/core/station'
import { type CrossTable,type Dimensions,type Metric,rankKeys,reportNumber,reportExport,indicators } from '@/core/reports'
import { saveSheet } from '@/core/export'
import Pager from '@/shared/Pager.vue'
import AsyncState from '@/shared/AsyncState.vue'

const props=defineProps<{group:string;criteria:Query;title:string;dimensions:Dimensions}>()
defineEmits<{open:[item:{code:string;name:string}]}>()
const columns=ref('source')
const compatible=computed(()=>{
  const goods=props.dimensions.dimensions.find(d=>d.id===props.group)?.goods
  return props.dimensions.dimensions.filter(d=>!(goods&&d.id==='method'||props.group==='method'&&d.goods))
})
watch(compatible,list=>{
  if(!list.some(d=>d.id===columns.value)) columns.value='source'
})
const measure=ref<Metric>('net')
const color=ref(true)
const metrics:Metric[]=[...rankKeys,'gross','discount','tax','refund_count']
const {data,loading,error,refresh}=useRead<CrossTable>('reports/sales/matrix',()=>({
  ...props.criteria,rows:props.group,columns:columns.value,measure:measure.value,
}))
const {page,size,portion,count}=useRows(()=>data.value?.rows||[])
const rowWidth=ref(12)
const part=ref(1)
const start=computed(()=>(part.value-1)*rowWidth.value)
const visible=computed(()=>data.value?.columns.slice(start.value,start.value+rowWidth.value))
watch(data,()=>{page.value=1;part.value=1})
const ceiling=computed(()=>(data.value?.rows||[]).reduce((peak,row)=>{
  for(const value of row.values) peak=Math.max(peak,Math.abs(value||0))
  return peak
},1))
function background(n:number|null) {
  if(!color.value||!n) return
  return 'rgb('+(n>0?'7 145 133':'209 113 66')+' / '+Math.min(.24,Math.sqrt(Math.abs(n)/ceiling.value)*.26)+')'
}
const format=(v:number|null)=>reportNumber(v,measure.value,currency.value)
function download() {
  const table=data.value!
  const out=(v:number|null)=>reportExport(v,measure.value,currency.value)
  const record=table.rows.map(row=>{
    const total=row.values.reduce<number>((sum,item)=>sum+(item||0),0)
    return [row.code,row.name,...row.values.map(out),out(total)]
  })
  record.push(['','合计',...table.columns.map(c=>out(c.total)),out(table.total)])
  saveSheet('交叉分析_'+indicators[measure.value]+'_'+table.from+'_'+table.to,
    ['编码',props.title,...table.columns.map(c=>c.name),'合计'],record)
}
</script>

<template>
  <div class="tools">
    <label class="field-inline">列维度
      <select v-model="columns" aria-label="列维度"><option v-for="d in compatible" :key="d.id" :value="d.id">{{ d.name }}</option></select>
    </label>
    <label class="field-inline">汇总项
      <select v-model="measure" aria-label="汇总项"><option v-for="k in metrics" :key="k" :value="k">{{ indicators[k] }}</option></select>
    </label>
    <label class="field-inline"><input type="checkbox" v-model="color">按值着色</label>
    <span class="grow"/>
    <button class="btn" @click="download" :disabled="!count"><Download :size="16"/>导出交叉表</button>
  </div>
  <AsyncState :loading="loading" :error="error" :empty="!count" label="当前范围没有销售记录" @retry="refresh">
    <template v-if="data">
      <Pager v-if="data.columns.length>rowWidth" v-model="part" v-model:size="rowWidth" :total="data.columns.length" unit="列" :options="[6,12,24]" @update:size="part=1"/>
      <div class="grid-wrap">
        <table class="grid-table">
          <thead><tr>
            <th>{{ title }} / {{ indicators[measure] }}</th>
            <th class="num" v-for="r in visible" :key="r.code">{{ r.name }}<span class="aux" v-if="r.code!==r.name">{{ r.code }}</span></th>
            <th class="num">合计</th>
          </tr></thead>
          <tbody>
            <tr v-for="r in portion" :key="r.code">
              <td><button class="btn-link" @click="$emit('open',r)">{{ r.name }}</button><span v-if="r.code!==r.name" class="aux">{{ r.code }}</span></td>
              <td class="num" v-for="(cell,i) in r.values.slice(start,start+rowWidth)" :key="i" :style="{background:background(cell)}">{{ format(cell) }}</td>
              <td class="num weight">{{ format(r.total) }}</td>
            </tr>
            <tr class="total"><td>合计</td><td v-for="r in visible" :key="r.code" class="num">{{ format(r.total) }}</td>
              <td class="num">{{ format(data.total) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <Pager :total="count" v-model="page" v-model:size="size"/>
    </template>
  </AsyncState>
</template>

<style scoped>
.total td { background:var(--mist); font-weight:var(--strong) }
.grid-table :where(td,th):first-child { position:sticky; left:0; background:white; box-shadow:1px 0 var(--rule) }
.grid-table th:first-child { background:var(--light) }
</style>
