<script setup lang="ts">
import { computed,onMounted,onBeforeUnmount,ref,useId,watch } from 'vue'
import { briefNumber,reportNumber,type TrendValue } from '@/core/reports'
import type { Currency } from '@/core/format'

const props=withDefaults(defineProps<{
  series:TrendValue[]
  previous?:TrendValue[]
  comparison?:string
  metric:string
  label:string
  unit?:Currency
  height?:number
}>(),{height:252,unit:'CNY',comparison:'上期'})
const box=ref<HTMLElement>()
const width=ref(780)
const current=ref(-1)
const gradient='surface-'+useId()
const left=computed(()=>width.value<430?48:64)
const top=18
const bottom=computed(()=>props.height-32)
const right=computed(()=>width.value-19)
const cursor=computed(()=>props.series[current.value])
const prior=computed(()=>props.previous?.[current.value])
const valueLabel=(n:number|null)=>reportNumber(n,props.metric,props.unit,true)
const domain=computed(()=>{
  const values=[...props.series,...(props.previous||[])].map(r=>r.value??0)
  const lo=Math.min(0,...values),hi=Math.max(0,...values)
  const span=Math.max(hi-lo,4)
  const power=10**Math.floor(Math.log10(span/4))
  const step=([1,2,2.5,4,5,10].find(x=>x*power>=span/4)||10)*power
  const min=Math.floor(lo/step)*step
  const max=lo===hi?4:Math.ceil(hi/step)*step
  return {min,max,grid:Array.from({length:Math.round((max-min)/step)+1},(_,i)=>min+i*step)}
})
function x(i:number,length=props.series.length) {
  return left.value+(right.value-left.value)*(length===1?.5:i/(length-1))
}
function y(n:number) {
  const {min,max}=domain.value
  return bottom.value-(bottom.value-top)*(n-min)/(max-min)
}
function curve(values:TrendValue[]) {
  return values.map((r,i)=>(i?'L':'M')+x(i,values.length).toFixed(2)+' '+y(r.value||0).toFixed(2)).join(' ')
}
const trail=computed(()=>curve(props.series))
const reference=computed(()=>(props.previous?curve(props.previous):''))
const area=computed(()=>trail.value+' L'+right.value+' '+y(0)+' L'+left.value+' '+y(0)+' Z')
const labels=computed(()=>{
  const possible=Math.max(2,Math.floor((right.value-left.value)/90))
  const size=Math.min(props.series.length,possible)
  return Array.from({length:size},(_,n)=>{
    const index=size===1?0:Math.round((props.series.length-1)*n/(size-1))
    const {label}=props.series[index]
    return {index,label:/^\d{4}-\d\d-\d\d$/.test(label)?label.slice(5).replace('-','/'):label}
  })
})
function move(event:PointerEvent) {
  const bounds=box.value!.getBoundingClientRect()
  const t=(event.clientX-bounds.left-left.value)/(right.value-left.value)
  current.value=Math.max(0,Math.min(props.series.length-1,Math.round(t*(props.series.length-1))))
}
function key(e:KeyboardEvent) {
  if(e.key==='ArrowLeft') current.value=Math.max(0,current.value-1)
  else if(e.key==='ArrowRight') current.value=Math.min(props.series.length-1,current.value+1)
  else if(e.key==='Home') current.value=0
  else if(e.key==='End') current.value=props.series.length-1
  else if(e.key==='Escape') current.value=-1
  else return
  e.preventDefault()
}
let watcher:ResizeObserver
onMounted(()=>{
  width.value=box.value!.clientWidth
  watcher=new ResizeObserver(([entry])=>{width.value=entry.contentRect.width})
  watcher.observe(box.value!)
})
onBeforeUnmount(()=>watcher.disconnect())
watch(()=>props.series,()=>{current.value=-1})
</script>

<template>
  <div class="trend" ref="box" :style="{height:height+'px'}">
    <div class="none" v-if="!series.length">该时段暂无记录</div>
    <svg v-else :viewBox="'0 0 '+width+' '+height" :aria-label="label+'趋势'" tabindex="0" role="slider"
      aria-valuemin="1" :aria-valuemax="series.length" :aria-valuenow="Math.max(current+1,1)"
      :aria-valuetext="cursor?cursor.label+' '+valueLabel(cursor.value):undefined"
      @pointermove="move" @pointerdown="move" @pointerleave="current=-1" @blur="current=-1"
      @focus="current=current===-1?0:current" @keydown="key">
      <defs>
        <linearGradient :id="gradient" x2="0" y2="1">
          <stop offset="0%" stop-color="#129f95" stop-opacity=".21"/>
          <stop offset="100%" stop-color="#129f95" stop-opacity=".012"/>
        </linearGradient>
      </defs>
      <g v-for="tick in domain.grid" :key="tick">
        <text :x="left-10" :y="y(tick)+4" text-anchor="end">{{ briefNumber(tick,metric,unit) }}</text>
        <line :x1="left" :x2="right" :y1="y(tick)" :y2="y(tick)" stroke="#e1e9eb" :stroke-dasharray="tick?'3 3':''"/>
      </g>
      <path v-if="series.length>1" :d="area" :fill="'url(#'+gradient+')'"/>
      <path v-if="reference" :d="reference" stroke="#9babba" stroke-width="1.8" fill="none" stroke-dasharray="5 5"/>
      <path :d="trail" stroke="#0b837c" stroke-width="2.6" stroke-linejoin="round" stroke-linecap="round" fill="none"/>
      <circle v-if="series.length===1" :cx="x(0)" :cy="y(series[0].value||0)" r="4.2" fill="#0b837c"/>
      <text v-for="(t,i) in labels" :key="t.index" :x="x(t.index)" :y="height-6" :text-anchor="i===labels.length-1&&i>0?'end':'middle'">{{ t.label }}</text>
      <g v-if="cursor">
        <line :x1="x(current)" :x2="x(current)" :y1="top" :y2="bottom" stroke="#6b96a0" stroke-dasharray="3 3"/>
        <circle :cx="x(current)" :cy="y(cursor.value||0)" r="5" fill="#078079" stroke="white" stroke-width="2"/>
      </g>
    </svg>
    <div v-if="cursor" class="chart-tip" :style="{left:Math.max(4,Math.min(width-193,x(current)+(x(current)<width*.62?14:-201)))+'px'}">
      <b>{{ cursor.label }}</b>
      <div>{{ label }}<strong>{{ valueLabel(cursor.value) }}</strong></div>
      <div v-if="prior">{{ comparison }}<strong>{{ valueLabel(prior.value) }}</strong></div>
    </div>
  </div>
</template>

<style scoped>
.trend { position:relative; width:100%; min-width:0 }
.trend svg { width:100%; height:100%; display:block; touch-action:pan-y; overflow:visible }
.trend text { fill:var(--quiet); font-family:var(--font-number); font-size:12px }
.none { color:var(--hint); display:grid; place-items:center; height:100% }
.chart-tip { position:absolute; top:20px; min-width:182px; background:var(--dock); color:#d1e5e9; border-radius:8px; padding:11px 13px; box-shadow:0 6px 14px #193d4d32; pointer-events:none; font-size:12px }
.chart-tip b { color:var(--glass); font-weight:var(--medium) }
.chart-tip div { display:flex; gap:14px; margin-top:5px; justify-content:space-between }
.chart-tip strong { color:white }
</style>
