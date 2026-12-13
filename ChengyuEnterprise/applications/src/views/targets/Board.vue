<script setup lang="ts">
import { computed,ref } from 'vue'
import { useRead } from '@/core/lists'
import { current,shortName } from '@/core/district'
import { reportNumber } from '@/core/reports'
import { percent,stamp } from '@/core/format'
import { groups,type Options,type Plan,type Pace,type Grouping } from '@/core/targets'
import AsyncState from '@/shared/AsyncState.vue'
import TrendChart from '@/shared/TrendChart.vue'

const props=defineProps<{plan:Plan;dictionary:Options;branch:string;item:string;at:string}>()
defineEmits<{inspect:[store:string,ref:string]}>()
const group=ref<keyof typeof groups>('store')
const cumulative=ref(true)
const url='targets/'+props.plan.id
const selection=computed(()=>({branch:props.branch,ref:props.item,at:props.at}))
const {data,loading,error,refresh}=useRead<Grouping>(url+'/board',current(()=>({...selection.value,group:group.value})))
const trend=useRead<Pace>(url+'/pace',current(selection))
function title(s:string){
  if(group.value==='store')return shortName(s)
  if(group.value==='metric')return props.dictionary.metrics[s]
  return s
}
function show(n:number,k:string){
  return reportNumber(n,k,props.plan.currency)
}
const points=computed(()=>trend.data.value?.series.map(chart=>{
  const through=trend.data.value!.at.slice(0,10)
  const observed=chart.points.filter(p=>p.day<=through)
  function samples(key:'posted'|'expected'){
    return observed.map(p=>({label:p.day.slice(5),value:cumulative.value?p.cumulative[key]:p[key]}))
  }
  return {metric:chart.metric,posted:samples('posted'),expected:samples('expected')}
}))
</script>

<template>
  <div class="surface">
    <header class="desk-title">
      <h2>执行进度</h2>
      <div class="actions">
        <span class="subtle" v-if="data">截至 {{stamp(data.as_of)}}</span>
        <select v-model="group" aria-label="汇总方式">
          <option v-for="(text,k) in groups" :key="k" :value="k">按{{text}}</option>
        </select>
      </div>
    </header>
    <AsyncState :loading :error :empty="data?.rows.length===0" @retry="refresh">
      <template v-if="data">
        <dl class="paper-band dark" v-for="r in data.totals" :key="r.metric">
          <div><dt>{{r.title}} · 实绩</dt><dd>{{show(r.posted,r.metric)}}</dd></div>
          <div><dt>截至应完</dt><dd>{{show(r.expected,r.metric)}}</dd></div>
          <div><dt>进度差</dt><dd>{{show(r.delta,r.metric)}}</dd></div>
          <div><dt>进度达成率</dt><dd>{{percent(r.pace_bp)}}</dd></div>
          <div><dt>全期达成率</dt><dd>{{percent(r.achievement_bp)}}</dd></div>
        </dl>
        <div class="grid-wrap">
          <table class="grid-table">
            <thead><tr>
              <th>{{groups[group]}}</th><th>指标</th><th class="num">计划</th><th class="num">应完</th>
              <th class="num">实绩</th><th class="num">进度差</th><th class="num">进度达成率</th>
              <th class="num">全期达成率</th><th class="num">剩余任务量</th>
            </tr></thead>
            <tbody><tr v-for="r in data.rows" :key="r.value+r.metric">
              <td>
                <button v-if="group==='store'" class="btn-link" @click="$emit('inspect',r.value,item)">{{title(r.value)}}</button>
                <button v-else-if="group==='item'" class="btn-link" @click="$emit('inspect',branch,r.value)">{{r.value}}</button>
                <b v-else>{{title(r.value)}}</b>
                <p class="subtle">{{r.stores}} 店 · {{r.days}} 天</p>
              </td>
              <td>{{r.title}}</td>
              <td class="num">{{show(r.planned,r.metric)}}</td>
              <td class="num">{{show(r.expected,r.metric)}}</td>
              <td class="num"><strong>{{show(r.posted,r.metric)}}</strong></td>
              <td class="num" :class="r.delta<0?'loss':'success'">{{show(r.delta,r.metric)}}</td>
              <td class="num">{{percent(r.pace_bp)}}</td>
              <td class="num">{{percent(r.achievement_bp)}}</td>
              <td class="num">{{show(r.remaining,r.metric)}}</td>
            </tr></tbody>
          </table>
        </div>
      </template>
    </AsyncState>
  </div>
  <div class="surface">
    <header class="desk-title">
      <h2>达成走势</h2>
      <div class="segments">
        <button :aria-pressed="cumulative" @click="cumulative=true">累计</button>
        <button :aria-pressed="!cumulative" @click="cumulative=false">逐日</button>
      </div>
    </header>
    <AsyncState :loading="trend.loading.value" :error="trend.error.value" @retry="trend.refresh">
      <div v-for="r in points" :key="r.metric" class="pad">
        <TrendChart v-if="r.posted.length" :series="r.posted" :previous="r.expected" :metric="r.metric"
          :label="dictionary.metrics[r.metric]+'实绩'" comparison="应完" :unit="plan.currency"/>
        <p v-else class="subtle">尚未到达计划的首个营业日。</p>
      </div>
    </AsyncState>
  </div>
</template>
