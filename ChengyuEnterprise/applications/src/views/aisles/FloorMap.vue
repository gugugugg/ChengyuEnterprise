<script setup lang="ts">
import { computed, useId } from 'vue'
import { percent } from '@/core/format'
import { coordinates,racks,type Floor,type Route } from '@/core/aisles'

const props=defineProps<{map:Floor;selected?:string;route?:Route}>()
defineEmits<{select:[code:string]}>()
const marker='aisle'+useId()
const stations=computed(()=>racks(props.map).flatMap(r=>{
  const pt=coordinates(r.code)
  return pt?[{...r,x:pt[0],y:pt[1]}]:[]
}))
const links=computed(()=>props.map.paths.flatMap(r=>{
  const from=coordinates(r.source),to=coordinates(r.target)
  if(!from||!to)return []
  return [{...r,x1:from[0],y1:from[1],x2:to[0],y2:to[1]}]
}))
const line=computed(()=>props.route?.path.map(coordinates).filter(Boolean).join(' ')||'')
function style(code:string){
  return {
    picked:code===props.selected,
    corner:code.startsWith('P'),
    gate:code==='IN'||code==='OUT',
    stop:props.route?.stops.some(s=>s.code===code),
  }
}
</script>

<template>
  <div class="plan-wrap">
    <svg class="plan" viewBox="0 0 780 588" aria-label="卖场货位与通道">
      <defs>
        <pattern :id="marker" width="16" height="16" patternUnits="userSpaceOnUse">
          <circle cx="1" cy="1" r="0.8" fill="#cfd9dd"/>
        </pattern>
      </defs>
      <rect width="780" height="588" rx="8" :fill="'url(#'+marker+')'"/>
      <g v-for="p in links" :key="p.source+p.target">
        <line :x1="p.x1" :x2="p.x2" :y1="p.y1" :y2="p.y2" :stroke-dasharray="p.one_way?'4 4':undefined"/>
      </g>
      <polyline v-if="line" :points="line" fill="none" stroke="#d5803e" stroke-linejoin="round" stroke-width="5"/>
      <g v-for="r in stations" :key="r.code" class="rack" :class="style(r.code)"
        :transform="'translate('+r.x+','+r.y+')'" tabindex="0" role="button" :aria-pressed="r.code===selected"
        :aria-label="r.code+' '+r.name" @click="$emit('select',r.code)"
        @keydown.enter.prevent="$emit('select',r.code)" @keydown.space.prevent="$emit('select',r.code)">
        <title>{{r.area}} · {{r.location}}　{{r.facing}} / {{r.capacity}} 面</title>
        <rect class="station" x="-79" y="-34" width="158" height="68" rx="6"/>
        <text class="code" x="-65" y="-9">{{r.code}}</text>
        <text class="caption" x="-31" y="-9">{{r.name}}</text>
        <template v-if="r.capacity">
          <text x="-65" y="11">{{r.variety}} 品</text>
          <text x="65" y="11" text-anchor="end">{{r.remaining}} 空面</text>
          <rect class="track" x="-65" y="20" width="130" height="4" rx="2"/>
          <rect class="mark" x="-65" y="20" :width="130*Math.min(1,(r.used_bp||0)/10000)" height="4" rx="2"/>
        </template>
        <text v-else x="-65" y="15">顾客动线起点</text>
        <template v-if="r.code===selected||route?.stops.some(s=>s.code===r.code)">
          <circle cx="69" cy="-27" r="10" fill="#ba6029"/>
          <text x="69" y="-23" style="fill:white" text-anchor="middle">{{(route?.stops.findIndex(p=>p.code===r.code)??-1)+1||'✓'}}</text>
        </template>
      </g>
    </svg>
    <p class="subtle">从正门向上依次为 1–4 组。虚线为单向通道，橙线标出本次路线。</p>
    <div v-if="racks(map).length>stations.length" class="actions">
      <button v-for="r in racks(map).filter(s=>!coordinates(s.code))" :key="r.code" class="btn" @click="$emit('select',r.code)">
        {{r.code}} {{r.name}} · {{percent(r.used_bp)}}
      </button>
    </div>
  </div>
</template>

<style scoped>
.plan-wrap { overflow:auto }
.plan { width:100%; min-width:570px; display:block; margin:0 auto 8px; max-height:72vh }
.plan line { stroke:#b2c1c9; stroke-width:2 }
.rack { cursor:pointer; outline:none }
.rack .station { fill:white; stroke:#b9cbd2 }
.corner .station { fill:#fff5e9; stroke:#d0aa84 }
.gate .station { fill:#e8f2f4; stroke:#82a5af }
.rack.stop .station { stroke:#cd7836; stroke-width:2 }
.rack:is(:focus-visible,:hover) .station { stroke:var(--sea); stroke-width:3 }
.rack text { fill:var(--quiet); font-size:12px }
.rack .caption { fill:var(--ink); font-size:14px; font-weight:550 }
.rack .code { fill:var(--sea); font:650 16px var(--font-number) }
.rack .track { fill:#e3edef }
.rack .mark { fill:var(--sea) }
.rack.picked .station { stroke:#183847; fill:#183847 }
.rack.picked text { fill:white }
.rack.picked .mark { fill:#68d3c1 }
</style>
