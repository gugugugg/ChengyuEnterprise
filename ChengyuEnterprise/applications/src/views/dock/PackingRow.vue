<script setup lang="ts">
import { computed,ref } from 'vue'
import { kilograms,cube,type Packing } from '@/core/receiving'
import { qty } from '@/core/format'

const props=withDefaults(defineProps<{row:Packing;length?:number;width?:number;edge?:number}>(),{
  length:1200,width:1000,edge:20,
})
const last=ref(true)
const top=computed(()=>last.value&&props.row.last?props.row.last:props.row.full)
const pieces=computed(()=>{
  const r=top.value
  const boxes:{x:number;y:number;w:number;h:number;filled:boolean}[]=[]
  let used=props.edge
  const filled=r.loaded-(r.used_layers-1)*r.per_layer
  for(const band of r.layout) {
    const horizontal=band.axis==='x'
    for(let a=0;a<band.runs;a++) {
      for(let b=0;b<band.across;b++)boxes.push({
        x:horizontal?props.edge+b*band.length:used,
        y:horizontal?used:props.edge+b*band.width,
        w:band.length,h:band.width,filled:boxes.length<filled,
      })
      used+=horizontal?band.width:band.length
    }
  }
  return boxes
})
</script>

<template>
  <div class="layout" v-if="row.fit">
    <div class="diagram">
      <svg :viewBox="'0 0 '+length+' '+width" role="img" :aria-label="row.name+' 顶层码放'">
        <rect :width="length" :height="width" fill="var(--page)"/>
        <g v-for="(b,i) in pieces" :key="i">
          <rect :x="b.x" :y="b.y" :width="b.w" :height="b.h"
            :fill="b.filled?'var(--port)':'var(--line)'" stroke="white" stroke-width="5"/>
          <text v-if="b.filled" :x="b.x+b.w/2" :y="b.y+b.h/2" text-anchor="middle"
            dominant-baseline="middle" fill="white" :font-size="Math.min(b.w,b.h)/3">{{i+1}}</text>
        </g>
      </svg>
      <small class="subtle">顶层俯视 · {{length}} × {{width}} mm</small>
    </div>
    <div class="stack">
      <div class="actions">
        <b>{{row.full_pallets}} 整托{{row.last?' ＋ 1 尾托':''}}</b>
        <div v-if="row.last&&row.full_pallets" class="segments">
          <button type="button" :aria-pressed="!last" @click="last=false">整托</button>
          <button type="button" :aria-pressed="last" @click="last=true">尾托</button>
        </div>
      </div>
      <dl class="stub-list">
        <dt>本托装载</dt><dd>{{top.loaded}} 箱 · {{top.used_layers}} 层</dd>
        <dt>层容</dt><dd>{{top.per_layer}} 箱 · 最多 {{top.layers}} 层</dd>
        <dt>顶层余位</dt><dd>{{top.unfilled_last_layer}} 箱</dd>
        <dt>码放</dt><dd>{{top.layout.map(r=>r.runs+' 排 × '+r.across+' 箱').join(' ＋ ')}}</dd>
        <dt>整托限量</dt><dd>{{row.full.capacity}} 箱 · 含托 {{kilograms(row.gross_per_full)}} kg</dd>
        <dt>全部外箱</dt><dd>{{row.cartons}} 箱 · {{cube(row.volume)}} m³</dd>
        <dt>全部含托毛重</dt><dd>{{kilograms(row.freight_weight)}} kg</dd>
        <template v-if="row.last_milli"><dt>尾箱实装</dt><dd>{{qty(row.last_milli)}} 基本单位</dd></template>
      </dl>
    </div>
  </div>
  <p v-else>当前外箱无法按指定尺寸装托，请核对托盘限高、限重和边距。</p>
</template>

<style scoped>
.layout { display:grid; grid-template-columns:minmax(180px,32%) minmax(0,1fr); gap:24px; margin:12px 0; align-items:center }
.diagram { text-align:center }
svg { width:100%; max-height:220px; display:block; margin-bottom:6px }
@media(max-width:640px) { .layout { grid-template-columns:1fr } }
</style>
