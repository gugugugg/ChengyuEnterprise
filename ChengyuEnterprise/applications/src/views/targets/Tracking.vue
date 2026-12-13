<script setup lang="ts">
import { computed,ref,watch } from 'vue'
import { useRead } from '@/core/lists'
import { current,shortName } from '@/core/district'
import { reportNumber } from '@/core/reports'
import { percent,stamp } from '@/core/format'
import { type Options,type Plan,type Progress,type Goal } from '@/core/targets'
import AsyncState from '@/shared/AsyncState.vue'
import Pager from '@/shared/Pager.vue'

const props=defineProps<{plan:Plan;dictionary:Options;branch:string;item:string;at:string;daily:boolean}>()
defineEmits<{
  tickets:[selection:{store:string;ref:string;day?:string}]
  assign:[target:Goal]
}>()
const selected=ref(false)
const threshold=ref(90)
const forecast=ref(false)
const day=ref('')
const page=ref(1)
const size=ref(20)
const criteria=current(()=>({
  branch:props.branch,ref:props.item,at:props.at,warning:Number(threshold.value)*100,
  day:day.value,limit:props.daily?size.value:1,
}))
watch(criteria,()=>{page.value=1})
const {data,loading,error,refresh}=useRead<Progress>('targets/'+props.plan.id+'/progress',()=>({
  ...criteria.value,page:page.value,
}))
const goals=computed(()=>data.value?.stores.filter(r=>!selected.value||late(r))||[])
function late(r:Goal){
  return r.pace_bp!==null&&r.pace_bp<threshold.value*100
}
function show(n:number|null,k:string){
  return reportNumber(n,k,props.plan.currency)
}
</script>

<template>
  <div class="surface">
    <header class="desk-title">
      <h2>{{daily?'逐日实绩':'分店目标行'}}</h2>
      <div class="actions">
        <span v-if="data" class="subtle">截至 {{stamp(data.at)}}</span>
        <label v-if="daily" class="field-inline">营业日
          <input type="date" v-model="day" :min="plan.starts" :max="plan.ends">
        </label>
        <template v-else>
          <label class="row-tight"><input type="checkbox" v-model="selected">仅显示落后项</label>
          <label class="field-inline">进度低于
            <select v-model="threshold">
              <option v-for="bp in [100,95,90,80,75,60,50]" :key="bp" :value="bp">{{bp}}%</option>
            </select>
          </label>
          <button class="btn btn-small" @click="forecast=!forecast">{{forecast?'查看实绩':'查看预测'}}</button>
        </template>
      </div>
    </header>
    <AsyncState :loading :error :empty="daily?!data?.items.length:!goals.length" @retry="refresh">
      <template v-if="data">
        <div class="grid-wrap" v-if="!daily">
          <table class="grid-table">
            <thead><tr>
              <th>门店</th><th>目标行</th>
              <th class="num">全期计划</th><th class="num">实绩</th>
              <template v-if="forecast">
                <th class="num">剩余天数</th><th class="num">日均任务</th><th class="num">预测全期</th><th class="num">预计缺口</th>
              </template>
              <template v-else>
                <th class="num">应完</th><th class="num">进度差</th><th class="num">进度达成率</th><th class="num">全期达成率</th>
              </template>
              <th>操作</th>
            </tr></thead>
            <tbody>
              <tr v-for="r in goals" :key="r.store+r.ref">
                <td>{{shortName(r.store)}}<p class="subtle">{{r.department||'全店'}}</p></td>
                <td>{{r.ref}}<p class="subtle">{{dictionary.metrics[r.metric]}}</p></td>
                <td class="num">{{show(r.planned,r.metric)}}</td>
                <td class="num"><strong>{{show(r.posted,r.metric)}}</strong></td>
                <template v-if="forecast">
                  <td class="num">{{r.days_left}}</td><td class="num">{{show(r.needed_daily,r.metric)}}</td>
                  <td class="num">{{show(r.projected,r.metric)}}</td><td class="num">{{show(r.gap,r.metric)}}</td>
                </template>
                <template v-else>
                  <td class="num">{{show(r.applied,r.metric)}}</td><td class="num">{{show(r.delta,r.metric)}}</td>
                  <td class="num" :class="{behind:late(r)}">{{percent(r.pace_bp)}}</td><td class="num">{{percent(r.achievement_bp)}}</td>
                </template>
                <td><div class="actions">
                  <button class="btn-link" @click="$emit('tickets',{store:r.store,ref:r.ref})">查小票</button>
                  <button v-if="plan.stage==='approved'" class="btn btn-small" @click="$emit('assign',r)">跟进</button>
                </div></td>
              </tr>
            </tbody>
          </table>
        </div>
        <template v-else>
          <div class="grid-wrap">
            <table class="grid-table">
              <thead><tr>
                <th>营业日</th><th>门店</th><th>目标行</th><th class="num">计划</th><th class="num">时段进度</th>
                <th class="num">应完</th><th class="num">实绩</th><th class="num">进度差</th><th>依据</th>
              </tr></thead>
              <tbody>
                <tr v-for="r in data.items" :key="r.day+r.ref+r.store">
                  <td>{{r.day}}</td><td>{{shortName(r.store)}}</td><td>{{r.ref}}</td>
                  <td class="num">{{show(r.planned,r.metric)}}</td><td class="num">{{percent(r.progress_bp)}}</td>
                  <td class="num">{{show(r.expected,r.metric)}}</td><td class="num">{{show(r.posted,r.metric)}}</td>
                  <td class="num" :class="{behind:r.delta<0}">{{show(r.delta,r.metric)}}</td>
                  <td><button class="btn-link" @click="$emit('tickets',{store:r.store,ref:r.ref,day:r.day})">查小票</button></td>
                </tr>
              </tbody>
            </table>
          </div>
          <Pager v-model="page" v-model:size="size" :total="data.total"/>
        </template>
      </template>
    </AsyncState>
  </div>
</template>

<style scoped>
.behind { font-weight: var(--medium); color: var(--copper-dark); background: var(--peach) }
</style>
