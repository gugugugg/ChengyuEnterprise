<script setup lang="ts">
import { current, shortName } from '@/core/district'
import { useRead } from '@/core/lists'
import { reportNumber } from '@/core/reports'
import type { Check,Plan } from '@/core/targets'
import AsyncState from '@/shared/AsyncState.vue'

const props=defineProps<{plan:Plan}>()
const labels:Record<string,string>={opens:'开门',closes:'闭店',trading:'营业',minutes:'分钟数',weight:'权重'}
const {data,loading,error,refresh}=useRead<Check>(()=>'targets/'+props.plan.id+'/check',current())
function value(v:unknown){
  return v===true?'是':v===false?'否':v
}
function show(ref:string,v:number){
  const metric=props.plan.terms.items.find(r=>r.ref===ref)?.metric||ref.split('/').pop()!
  return reportNumber(v,metric,props.plan.currency)
}
</script>

<template>
  <AsyncState :loading :error @retry="refresh">
    <section v-if="data" class="stack">
      <div class="actions">
        <h3>计划依据核对</h3><span class="grow subtle">{{plan.source||'门店自编'}} · {{plan.starts}} 至 {{plan.ends}}</span>
        <button class="btn btn-small" @click="refresh">复核</button>
      </div>
      <p v-if="data.current" class="attention-line">日历与预算依据未变。</p>
      <div v-if="data.calendar.length" class="grid-wrap">
        <table class="grid-table">
          <thead><tr><th>目标行</th><th>营业日</th><th>门店</th><th>编制时 → 当前</th><th>通知内容</th></tr></thead>
          <tbody><tr v-for="(r,i) in data.calendar" :key="i">
            <td>{{r.ref}}</td><td>{{r.day}}</td><td>{{shortName(r.store)}}</td>
            <td><p v-for="(p,key) in r.fields" :key="key">{{labels[key]}}　{{value(p.original)}} → {{value(p.current)}}</p></td>
            <td>{{r.reasons.join('、')}}</td>
          </tr></tbody>
        </table>
      </div>
      <div v-if="data.head_office.length" class="grid-wrap">
        <table class="grid-table">
          <thead><tr><th>集团预算行</th><th class="num">编制时</th><th class="num">当前</th><th class="num">差额</th></tr></thead>
          <tbody><tr v-for="r in data.head_office" :key="r.ref">
            <td>{{r.ref}}</td><td class="num">{{show(r.ref,r.applied)}}</td>
            <td class="num">{{show(r.ref,r.central)}}</td><td class="num">{{show(r.ref,r.delta)}}</td>
          </tr></tbody>
        </table>
      </div>
    </section>
  </AsyncState>
</template>
