<script setup lang="ts">
import { computed,ref,useId } from 'vue'
import { type Itinerary,type Waypoint } from '@/core/delivery'
import { qty,timeOf } from '@/core/format'
const props=defineProps<{data:Itinerary;stops:Waypoint[]}>()
const uid=useId()
const selected=ref(0)
const current=computed(()=>props.stops.find(r=>r.position===selected.value)||props.stops[0])
const points=computed(()=>{
  const nodes=[{position:0,east:0,north:0},...props.stops]
  const xs=nodes.map(n=>n.east)
  const ys=nodes.map(n=>n.north)
  const left=Math.min(...xs)
  const top=Math.max(...ys)
  const width=Math.max(...xs)-left
  const height=top-Math.min(...ys)
  const scale=Math.min(345/(width||1),150/(height||1))
  return nodes.map(row=>({
    key:row.position,
    x:196+(row.east-left-width/2)*scale,
    y:97+(top-height/2-row.north)*scale,
  }))
})
const trace=computed(()=>[...points.value,points.value[0]].map(p=>p.x+','+p.y).join(' '))
const known=computed(()=>points.value.some(p=>p.x!==196||p.y!==97))
</script>

<template>
  <div class="trip">
    <div class="map" v-if="known">
      <svg viewBox="0 0 392 194" role="img" aria-label="按配送站坐标绘制的线路示意">
        <defs>
          <pattern :id="uid" width="24" height="24" patternUnits="userSpaceOnUse">
            <path d="M0 24V0H24" stroke="var(--line)" stroke-width=".85" fill="none"/>
          </pattern>
        </defs>
        <rect width="392" height="194" :fill="'url(#'+uid+')'"/>
        <polyline :points="trace" fill="none" stroke="var(--sea)" stroke-width="2.3" stroke-linejoin="round"/>
        <g v-for="p in points" :key="p.key" :transform="'translate('+p.x+','+p.y+')'" @click="selected=p.key">
          <circle :r="current?.position===p.key?13:10" :fill="p.key?'var(--port)':'var(--copper-dark)'" stroke="white" stroke-width="2"/>
          <text text-anchor="middle" y="4" font-size="11" fill="#fff">{{ p.key||'站' }}</text>
        </g>
      </svg>
    </div>
    <div class="stack-tight grow">
      <div class="row-between">
        <h3>{{ data.driver_name }}　{{ data.plate }}</h3>
        <span>{{ timeOf(data.start_at) }}–{{ timeOf(data.planned_end) }}</span>
      </div>
      <dl class="detail-grid three">
        <div><dt>停靠 / 周转箱</dt><dd>{{ data.drops }} / {{ data.crates }}</dd></div>
        <div><dt>预计里程</dt><dd>{{ qty(data.planned_meters) }} km</dd></div>
        <div><dt>用时</dt><dd>{{ data.schedule_minutes }} 分</dd></div>
        <div><dt>载重</dt><dd>{{ qty(data.load_grams) }} kg</dd></div>
        <div><dt>冷藏</dt><dd>{{ qty(data.cold_grams) }} kg</dd></div>
        <div><dt>冷冻</dt><dd>{{ qty(data.frozen_grams) }} kg</dd></div>
      </dl>
      <p v-if="current&&known" class="gloss">{{ current.position }} 站　{{ timeOf(current.planned_in) }}　{{ current.address }}</p>
      <p class="warning" v-if="data.late_minutes">预计延误 {{ data.late_minutes }} 分钟</p>
    </div>
  </div>
</template>

<style scoped>
.trip { display:flex; gap:20px; align-items:center }
.map { flex:0 0 45%; background:var(--light); border:1px solid var(--line); border-radius:7px; overflow:hidden }
svg { display:block; width:100% }
g { cursor:pointer }
@media (max-width:760px) {
  .trip { display:grid }
  .map { max-width:450px; width:100%; margin:auto }
}
</style>
