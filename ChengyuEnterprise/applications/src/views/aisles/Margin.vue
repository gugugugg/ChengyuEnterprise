<script setup lang="ts">
import { computed,ref } from 'vue'
import { current } from '@/core/district'
import { useList } from '@/core/lists'
import { currency } from '@/core/station'
import { money } from '@/core/format'
import { bridges,type Bridge,type Movement } from '@/core/merchandise'
import RecordSet from '@/shared/RecordSet.vue'

const props=defineProps<{group:string;month:string;comparison:string}>()
const cause=ref('')
const list=useList<Movement>('reports/margin',current(()=>({
  month:props.month,group:props.group,comparison:props.comparison,cause:cause.value,
})))
const details=computed(()=>list.data.value as unknown as Bridge|undefined)
const rows=computed(()=>details.value?.stages||[])
const graph=computed(()=>{
  const values=rows.value.flatMap(r=>[r.before,r.after])
  const low=Math.min(...values)
  const span=Math.max(...values)-low||1
  return rows.value.map(r=>({
    ...r,
    left:100*(Math.min(r.before,r.after)-low)/span+'%',
    width:100*Math.abs(r.amount)/span+'%',
  }))
})
function show(n:number){return money(n,currency.value)}
</script>

<template>
  <template v-if="details&&rows.length">
    <header class="desk-title">
      <h2>毛利变动分解</h2>
      <span class="subtle">{{details.comparison.from}} 至 {{details.comparison.to}}　→　{{month}} · {{currency}}</span>
    </header>
    <div class="margin-graph">
      <div v-for="r in graph" :key="r.kind" class="bar">
        <span>{{bridges[r.kind]}}</span>
        <span class="num">{{show(r.before)}}</span>
        <div class="range"><i :style="{left:r.left,width:r.width}" :class="{deduction:r.amount<0}"/></div>
        <b class="num">{{show(r.amount)}}</b>
        <span class="num">{{show(r.after)}}</span>
      </div>
    </div>
  </template>
  <div class="tools">
    <label class="field-inline">主要影响<select v-model="cause">
      <option value="">全部因素</option><option v-for="(name,k) in bridges" :key="k" :value="k">{{name}}</option>
    </select></label>
    <span class="subtle" v-if="details">分解后余差　{{show(details.difference)}}</span>
  </div>
  <RecordSet :source="list">
    <template #default="{items}">
      <table class="grid-table">
        <thead><tr><th>货品组</th><th class="num">原毛利</th><th class="num">本期毛利</th><th class="num">差额</th>
          <th class="num">量差</th><th class="num">价差</th><th class="num">成本</th><th class="num">新进与退出</th><th>主要影响</th></tr></thead>
        <tbody><tr v-for="r in items" :key="r.code">
          <td>{{r.name}}<p v-if="r.code!==r.name" class="subtle">{{r.code}}</p></td>
          <td class="num">{{show(r.opening)}}</td><td class="num">{{show(r.closing)}}</td>
          <td class="num"><b>{{show(r.movement)}}</b></td><td class="num">{{show(r.volume)}}</td>
          <td class="num">{{show(r.price)}}</td><td class="num">{{show(r.procurement)}}</td>
          <td class="num">{{show(r.added+r.removed)}}</td><td>{{bridges[r.main]||r.main}}</td>
        </tr></tbody>
      </table>
    </template>
  </RecordSet>
</template>

<style scoped>
.margin-graph { overflow-x:auto; padding:0 var(--space) 8px }
.bar { display:grid; grid-template-columns:80px 110px 1fr 115px 110px; min-width:625px; gap:12px; align-items:center; height:32px; font-size:13px }
.range { height:13px; background:var(--light); position:relative }
.range i { position:absolute; display:block; background:var(--sea); height:100% }
.range .deduction { background:var(--copper) }
</style>
