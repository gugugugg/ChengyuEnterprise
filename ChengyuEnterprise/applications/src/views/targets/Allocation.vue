<script setup lang="ts">
import { computed, ref } from 'vue'
import { reportNumber } from '@/core/reports'
import { shortName } from '@/core/district'
import { unitName,type Allocation,type Options } from '@/core/targets'
const props=defineProps<{plan:Allocation;dictionary:Options}>()
const daily=ref(false)
const measures=computed(()=>Object.keys(props.plan.targets))
const amounts=computed(()=>daily.value
  ?props.plan.daily.map(r=>({name:r.day,values:r}))
  :props.plan.stores.map(r=>({name:shortName(r.store),values:r})))
function view(number:number,key:string){
  return reportNumber(number,key,props.plan.currency)
}
</script>

<template>
  <div class="surface">
    <header class="desk-title">
      <h3>分配结果</h3>
      <div class="segments">
        <button type="button" :aria-pressed="!daily" @click="daily=false">按门店</button>
        <button type="button" :aria-pressed="daily" @click="daily=true">按日期</button>
      </div>
    </header>
    <div class="grid-wrap">
      <table class="grid-table">
        <thead>
          <tr><th>{{daily?'营业日':'门店'}}</th>
            <th class="num" v-for="k in measures" :key="k">{{dictionary.metrics[k]}} · {{unitName(k,plan.currency)}}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="r in amounts" :key="r.name">
            <td>{{r.name}}</td>
            <td class="num" v-for="k in measures" :key="k">{{view(r.values[k],k)}}</td>
          </tr>
        </tbody>
        <tfoot>
          <tr><th>已分配</th><td class="num" v-for="k in measures" :key="k">{{view(plan.allocated[k],k)}}</td></tr>
          <tr><th>计划合计</th><td class="num" v-for="k in measures" :key="k">{{view(plan.targets[k],k)}}</td></tr>
          <tr v-if="measures.some(k=>plan.targets[k]!==plan.allocated[k])"><th>待分配</th>
            <td class="num" v-for="k in measures" :key="k">{{view(plan.targets[k]-(plan.allocated[k]||0),k)}}</td>
          </tr>
        </tfoot>
      </table>
    </div>
  </div>
</template>
