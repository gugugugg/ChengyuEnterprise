<script setup lang="ts">
import { computed, ref,shallowRef } from 'vue'
import { useRead } from '@/core/lists'
import { current,shortName } from '@/core/district'
import { today } from '@/core/station'
import { percent, shiftDays,daysBetween } from '@/core/format'
import { reportNumber } from '@/core/reports'
import { type Options,type Plan,type LikePeriod,type Paired } from '@/core/targets'
import Modal from '@/shared/Modal.vue'
import AsyncState from '@/shared/AsyncState.vue'
import TrendChart from '@/shared/TrendChart.vue'

const props=defineProps<{plan:Plan;dictionary:Options}>()
const since=ref(props.plan.starts)
const until=ref(props.plan.ends>today.value&&since.value<=today.value?today.value:props.plan.ends)
const earliest=ref(shiftDays(since.value,-daysBetween(since.value,until.value)-1))
const last=ref(shiftDays(since.value,-1))
const required=ref(1)
const matched=ref(true)
const comparison=ref('previous')
const metric=ref('net')
const selected=shallowRef<Paired>()
const periods={previous:'紧邻上期',week:'上周',month:'上月',year:'上年同期',weekday:'上年同星期',manual:'指定期间'}
const custom=computed(()=>comparison.value==='manual')
const {data,loading,error,refresh}=useRead<LikePeriod>('reports/like-for-like',current(()=>({
  branches:props.plan.branches.join(','),from:since.value,to:until.value,comparison:comparison.value,
  prior_from:custom.value?earliest.value:undefined,prior_to:custom.value?last.value:undefined,
  detail:1,required_days:required.value,shared:matched.value?1:0,metric:metric.value,
})))
function show(n:number){
  return reportNumber(n,metric.value,props.plan.currency)
}
const series=computed(()=>selected.value?.pairs.map(p=>({label:p.current_day.slice(5),value:p.current}))||[])
const previous=computed(()=>selected.value?.pairs.map(p=>({label:p.old_day.slice(5),value:p.previous}))||[])
</script>

<template>
  <div class="surface">
    <div class="tools">
      <label class="field-inline">本期<input type="date" v-model="since"></label>
      <label class="field-inline">至<input type="date" :min="since" v-model="until"></label>
      <select v-model="comparison" aria-label="比较期间">
        <option v-for="(text,k) in periods" :value="k" :key="k">{{text}}</option>
      </select>
      <template v-if="custom">
        <label class="field-inline">对照<input type="date" v-model="earliest"></label>
        <label class="field-inline">至<input type="date" :min="earliest" v-model="last"></label>
      </template>
      <select v-model="metric" aria-label="同店指标">
        <option v-for="(v,k) in dictionary.metrics" :key="k" :value="k">{{v}}</option>
      </select>
      <label class="field-inline">共同营业至少<input type="number" min="1" style="width:5em" v-model.lazy="required">天</label>
      <label class="row-tight"><input type="checkbox" v-model="matched">按共同营业日</label>
    </div>
    <AsyncState :loading :error @retry="refresh">
      <template v-if="data">
        <dl class="paper-band">
          <div><dt>可比门店</dt><dd>{{data.stores.length}}<span>家</span></dd></div>
          <div><dt>{{data.current.from}} 至 {{data.current.to}}</dt><dd>{{show(data.total.current)}}</dd></div>
          <div><dt>{{data.previous.from}} 至 {{data.previous.to}}</dt><dd>{{show(data.total.previous)}}</dd></div>
          <div><dt>变化额</dt><dd>{{show(data.total.variance)}}</dd></div>
          <div><dt>变化率</dt><dd>{{percent(data.total.growth_bp)}}</dd></div>
        </dl>
        <div class="grid-wrap">
          <table class="grid-table">
            <thead><tr>
              <th>门店</th><th class="num">共同营业日</th><th class="num">本期</th><th class="num">对照期</th>
              <th class="num">变化额</th><th class="num">变化率</th><th>依据</th>
            </tr></thead>
            <tbody><tr v-for="r in data.stores" :key="r.store">
              <td>{{r.name}}</td><td class="num">{{r.common_days}}</td><td class="num">{{show(r.current)}}</td>
              <td class="num">{{show(r.previous)}}</td><td class="num">{{show(r.variance)}}</td>
              <td class="num">{{percent(r.growth_bp)}}</td>
              <td><button class="btn-link" @click="selected=r">配对日历</button></td>
            </tr></tbody>
          </table>
        </div>
        <div v-if="data.excluded.length" class="pad">
          <p v-for="r in data.excluded" :key="r.store">{{shortName(r.store)}}　{{r.reason==='trading_days'?'共同营业天数不足':'开业或停业日期不满足两期比较条件'}}</p>
        </div>
      </template>
    </AsyncState>
  </div>
  <Modal v-if="selected" :title="selected.name+' · '+dictionary.metrics[metric]" size="lg" subtitle="同店配对日历" @close="selected=undefined">
    <TrendChart :series :previous :metric label="本期" comparison="对照期" :unit="plan.currency"/>
    <div class="grid-wrap">
      <table class="grid-table">
        <thead><tr><th>本期</th><th>对照日</th><th>共同营业</th><th class="num">本期</th><th class="num">对照期</th>
          <th class="num">变化额</th><th class="num">变化率</th></tr></thead>
        <tbody><tr v-for="p in selected.pairs" :key="p.current_day">
          <td>{{p.current_day}}</td><td>{{p.old_day}}</td><td>{{p.shared?'是':'否'}}</td>
          <td class="num">{{show(p.current)}}</td><td class="num">{{show(p.previous)}}</td>
          <td class="num">{{show(p.variance)}}</td><td class="num">{{percent(p.growth_bp)}}</td>
        </tr></tbody>
      </table>
    </div>
  </Modal>
</template>
