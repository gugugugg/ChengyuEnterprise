<script setup lang="ts">
import { ref } from 'vue'
import { current,issue } from '@/core/district'
import { useRead } from '@/core/lists'
import { useAction,notify } from '@/core/notices'
import { today,currency } from '@/core/station'
import { percent,money,stamp } from '@/core/format'
import { frequencies,type Proposal,type Impact } from '@/core/aisles'
import AsyncState from '@/shared/AsyncState.vue'
import OfficeNote from '@/shared/OfficeNote.vue'

const props=defineProps<{plan:Proposal}>()
const emit=defineEmits<{done:[]}>()
const to=ref(today.value)
const comparison=ref('previous')
const summarizing=ref(false)
const path='floor/proposals/'+props.plan.id
const filters=current(()=>({to:to.value,comparison:comparison.value}))
const {data,loading,error,refresh}=useRead<Impact>(path+'/impact',filters,()=>today.value>=props.plan.effective)
const {perform,reason,working}=useAction()
function finish(summary:string){
  perform(async()=>{
    await issue(path+'/complete',{...filters.value,summary})
    notify('调架已复盘',props.plan.title)
    summarizing.value=false
    emit('done')
  },true)
}
</script>

<template>
  <section class="surface">
    <header class="desk-title">
      <h3>调架效果</h3>
      <div class="actions" v-if="today>=plan.effective&&plan.stage==='confirmed'">
        <label class="field-inline">统计至<input type="date" v-model="to" :min="plan.effective" :max="today"></label>
        <select aria-label="调架比较期间" v-model="comparison">
          <option v-for="(n,k) in frequencies" :key="k" :value="k">{{n}}</option>
        </select>
        <button class="btn-primary" :disabled="!data" @click="summarizing=true">登记结论</button>
      </div>
    </header>
    <p class="pad subtle" v-if="today<plan.effective">待调架生效后再查看效果。</p>
    <AsyncState v-else :loading :error @retry="refresh">
      <template v-if="data">
        <dl class="paper-band">
          <div><dt>调架前 · {{data.before.interval.from}}</dt><dd>至 {{data.before.interval.to}}</dd></div>
          <div><dt>调架后 · {{data.after.interval.from}}</dt><dd>至 {{data.after.interval.to}}</dd></div>
          <div><dt>毛利改善</dt><dd>{{data.improved}}<span>品</span></dd></div>
          <div><dt>毛利变动 · {{currency}}</dt><dd>{{money(data.margin_difference,currency)}}</dd></div>
        </dl>
        <div class="grid-wrap">
          <table class="grid-table">
            <thead><tr><th>商品</th><th class="num">原销售</th><th class="num">现销售</th><th class="num">增幅</th>
              <th class="num">面均销售</th><th class="num">原联购</th><th class="num">现联购</th><th class="num">毛利变化</th></tr></thead>
            <tbody><tr v-for="r in data.items" :key="r.sku">
              <td>{{r.name}}<p class="subtle">{{r.source}} → {{r.destination}}</p></td>
              <td class="num">{{money(r.before.sales,currency)}}</td><td class="num">{{money(r.after.sales,currency)}}</td>
              <td class="num">{{percent(r.change_bp)}}</td><td class="num">{{money(r.revenue_per_face,currency)}}</td>
              <td class="num">{{r.before.pairs}}</td><td class="num">{{r.after.pairs}}</td>
              <td class="num">{{money(r.difference.profit,currency)}}</td>
            </tr></tbody>
          </table>
        </div>
        <p v-if="data.summary" class="pad">{{data.summary}}　{{data.supervisor}} · {{stamp(data.at)}}</p>
      </template>
    </AsyncState>
  </section>
  <OfficeNote v-if="summarizing" title="确认调架效果" prompt="复盘结论" :error="reason" :pending="working"
    @close="summarizing=false" @save="finish"/>
</template>
