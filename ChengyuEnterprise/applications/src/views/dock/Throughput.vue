<script setup lang="ts">
import { computed, ref } from 'vue'
import { dockScope,areas,percent,way,type Turn,type Card } from '@/core/receiving'
import { useRead } from '@/core/lists'
import { money,qty,numeric,stamp,type Currency } from '@/core/format'
import AsyncState from '@/shared/AsyncState.vue'
import Modal from '@/shared/Modal.vue'

const props=defineProps<{filter:{from:string;to:string;carrier:string}}>()
const groups:Record<string,string>={day:'预约日',bay:'月台',area:'温层',carrier:'承运方',supplier:'供方',driver:'司机',plate:'车牌',agent:'内勤',hour:'到货时段'}
const group=ref('day')
const area=ref('')
const grace=ref(10)
const selected=ref('')
type Time=Card&{waiting:number;minutes:number;handling:number;late:number;accepted:number}
const {data,error,loading,refresh}=useRead<{currency:Currency;totals:Turn;rows:Turn[];detail:Time[]}>('reports/inbound',
  dockScope(()=>({...props.filter,group:group.value,area:area.value,grace:grace.value,detail:1})))
const total=computed(()=>data.value?.totals)
function caption(groupName:string) {
  return group.value==='area'?areas[groupName]||groupName:groupName
}
const members=computed(()=>data.value?.detail.filter(r=>{
  if(group.value==='hour')return String(Math.floor((r.appointment??r.earliest)/60)).padStart(2,'0')+':00'===selected.value
  return (r[group.value as keyof Time]||'未分配')===selected.value
}))
defineExpose({refresh})
</script>

<template>
  <div class="tools">
    <label class="field-inline">分组
      <select v-model="group"><option v-for="(label,k) in groups" :key="k" :value="k">{{label}}</option></select>
    </label>
    <select v-model="area" aria-label="温层">
      <option value="">全部温层</option><option v-for="(name,k) in areas" :key="k" :value="k">{{name}}</option>
    </select>
    <label class="field-inline">迟到宽限<input v-model.number="grace" type="number" style="width:6em">分</label>
    <span class="subtle">按预约日归集，时长以分钟计。</span>
  </div>
  <AsyncState :loading :error :empty="!data?.rows.length" @retry="refresh">
    <dl v-if="total" class="paper-band">
      <div><dt>到场车次</dt><dd>{{total.arrivals||0}}<span>预约 {{total.bookings}}</span></dd></div>
      <div><dt>准时到场率</dt><dd>{{percent(total.on_time_bp)}}</dd></div>
      <div><dt>平均周转</dt><dd>{{numeric(total.turn_average)}}<span>分</span></dd></div>
      <div><dt>候卸第 90 百分位</dt><dd>{{numeric(total.p90_wait)}}<span>分</span></dd></div>
      <div><dt>实收</dt><dd>{{qty(total.accepted_milli)}}<span>拒收 {{qty(total.refused_milli)}}</span></dd></div>
    </dl>
    <div class="grid-wrap">
      <table class="grid-table">
        <thead><tr><th>{{groups[group]}}</th><th class="num">到场 / 预约</th><th class="num">迟到</th>
          <th class="num">平均候卸</th><th class="num">平均卸货</th><th class="num">平均在场</th>
          <th class="num">实收量</th><th class="num">每小时实收</th><th class="num">费用</th></tr></thead>
        <tbody><tr v-for="r in data?.rows" :key="r.group">
          <td><button class="btn-link" @click="selected=r.group">{{caption(r.group)}}</button></td>
          <td class="num">{{r.arrivals||0}} / {{r.bookings}}</td>
          <td class="num">{{r.late_arrivals}} 车 · {{r.late_minutes}} 分</td>
          <td class="num">{{numeric(r.waiting_average)}}</td><td class="num">{{numeric(r.unload_average)}}</td>
          <td class="num">{{numeric(r.turn_average)}}</td><td class="num">{{qty(r.accepted_milli)}}</td>
          <td class="num">{{qty(r.units_per_hour)}}</td><td class="num">{{money(r.cost,data?.currency)}}</td>
        </tr></tbody>
      </table>
    </div>
  </AsyncState>
  <Modal v-if="selected" :title="caption(selected)" subtitle="月台周转明细" size="xl" @close="selected=''">
    <div class="grid-wrap"><table class="grid-table">
      <thead><tr><th>预约</th><th>车牌</th><th>入场</th><th>出场</th><th class="num">迟到</th>
        <th class="num">候卸</th><th class="num">卸货</th><th class="num">周转</th><th class="num">实收</th></tr></thead>
      <tbody><tr v-for="r in members" :key="r.id">
        <td><RouterLink class="btn-link" :to="{path:way(),query:{day:r.day,id:r.id}}">{{r.id}}</RouterLink>
          <p class="subtle">{{r.day}} · {{r.bay}}　{{r.arrival}}</p></td>
        <td>{{r.plate||'—'}}<p class="subtle">{{r.carrier}}</p></td>
        <td>{{stamp(r.gate_in)}}</td><td>{{stamp(r.gate_out)}}</td>
        <td class="num">{{numeric(r.late)}}</td><td class="num">{{numeric(r.waiting)}}</td>
        <td class="num">{{numeric(r.handling)}}</td><td class="num">{{numeric(r.minutes)}}</td>
        <td class="num">{{qty(r.accepted)}}</td>
      </tr></tbody>
    </table></div>
  </Modal>
</template>
