<script setup lang="ts">
import { computed,ref,watch } from 'vue'
import { useRead } from '@/core/lists'
import { reportNumber } from '@/core/reports'
import { numeric,money } from '@/core/format'
import AsyncState from '@/shared/AsyncState.vue'

interface Cell {
  tickets:number
  sales:number
  members:number
  average:number|null
}
interface Reading {
  columns:string[]
  rows:{name:string;slots:Cell[]}[]
  totals:Cell[]
}
const props=defineProps<{from:string;to:string;region?:string;branch?:string}>()
const interval=ref(60)
const key=ref<keyof Cell>('tickets')
const labels:Record<keyof Cell,string>={tickets:'交易笔数',sales:'收款额',members:'会员交易',average:'客单价'}
const {data,error,loading,refresh}=useRead<Reading>('reports/network/timeslot',()=>({
  from:props.from,to:props.to,region:props.region,branches:props.branch,interval:interval.value,
}))
const cells=computed(()=>data.value?.rows.flatMap((row,i)=>row.slots.map((r,j)=>({
  r,i,j,time:row.name+' '+data.value!.columns[j],value:r[key.value]||0,
})))||[])
const peak=computed(()=>cells.value.reduce((top,item)=>item.value>top.value?item:top,cells.value[0]))
const cursor=ref(-1)
watch([data,key],()=>{cursor.value=-1})
const selected=computed(()=>cells.value[cursor.value]||peak.value)
const palette=['#f0f4f5','#d9efeb','#bbe4d9','#8bd3c3','#5bbba9','#2f9f91','#117b78','#0f5660']
function color(value:number|null) {
  if(!value||value<0) return palette[0]
  return palette[Math.ceil(value/peak.value.value*(palette.length-1))]
}
function choose(i:number,j:number) {
  cursor.value=i*data.value!.columns.length+j
}
</script>

<template>
  <section class="surface hours">
    <div class="row-between wrap">
      <h2>营业时段</h2>
      <div class="row-tight">
        <select class="small" v-model="key" aria-label="热力指标"><option v-for="(name,k) in labels" :key="k" :value="k">{{ name }}</option></select>
        <select class="small" aria-label="热力时段" v-model.number="interval">
          <option :value="30">30 分钟</option><option :value="60">1 小时</option><option :value="120">2 小时</option>
        </select>
      </div>
    </div>
    <AsyncState :error="error" :loading="loading" @retry="refresh">
      <div v-if="data" class="heat-scroll">
        <div class="heat" :style="{'--n':data.columns.length,'min-width':(data.columns.length*15+38)+'px'}" @mouseleave="cursor=-1">
          <span/>
          <span v-for="(label,j) in data.columns" :key="label">{{ (j*interval)%120===0?label.slice(0,2):'' }}</span>
          <template v-for="(r,i) in data.rows" :key="r.name">
            <span class="day">{{ r.name }}</span>
            <button v-for="(c,j) in r.slots" :key="j" class="cell"
              :aria-label="r.name+data.columns[j]+' '+labels[key]+' '+reportNumber(c[key],key)"
              :style="{background:color(c[key])}" :tabindex="j===0?0:-1"
              :class="{peak:selected?.i===i&&selected?.j===j&&!!selected.value}"
              @focus="choose(i,j)" @pointerenter="choose(i,j)" @click="choose(i,j)"
              @keydown.left.prevent="choose(i,Math.max(0,(selected?.j||0)-1))"
              @keydown.right.prevent="choose(i,Math.min(data.columns.length-1,(selected?.j||0)+1))"/>
          </template>
        </div>
      </div>
      <div class="reading row-between wrap" v-if="selected">
        <span v-if="peak.value"><strong>{{ cursor<0?'峰值 ':'' }}{{ selected.time }}</strong>　{{ numeric(selected.r.tickets) }} 笔　{{ money(selected.r.sales,'CNY',true) }}
          <span v-if="key==='members'">　会员 {{ numeric(selected.r.members) }} 笔</span>
          <span v-if="key==='average'">　客单 {{ money(selected.r.average,'CNY',true) }}</span>
        </span>
        <span v-else>暂无成交</span>
        <span class="key">低 <i v-for="tone in palette" :key="tone" :style="{background:tone}"/> 高</span>
      </div>
      <p class="caption">按门店当地时间与逐日汇率汇总，收款额含后续退回款项。</p>
    </AsyncState>
  </section>
</template>

<style scoped>
.hours { padding:18px var(--space) }
.hours h2 { white-space:nowrap }
select.small { min-height:31px; font-size:13px; padding-block:4px; width:auto }
.heat-scroll { overflow:auto; margin:14px -4px 0; padding:4px }
.heat { display:grid; grid-template-columns:35px repeat(var(--n),1fr); gap:4px; align-items:center; text-align:center }
.heat span,.reading,.caption { color:var(--quiet); font-size:12px }
.heat .day { text-align:left }
.cell { height:17px; border-radius:3px; width:100% }
.peak { outline:1px solid var(--port); outline-offset:1px }
.reading { margin-top:15px; font-size:13px }
.key { display:flex; align-items:center; gap:2px; font-size:12px }
.key i { width:13px; height:8px; border-radius:1px }
.key i:first-child { margin-left:4px }
.key i:last-child { margin-right:4px }
.caption { margin-top:8px }
</style>
