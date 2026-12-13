<script setup lang="ts">
import { ref } from 'vue'
import { current, shortName } from '@/core/district'
import { today } from '@/core/station'
import { stages, type Summary } from '@/core/aftercare'
import { payments } from '@/core/labels'
import { numeric, money } from '@/core/format'
import { useRead } from '@/core/lists'
import AsyncState from '@/shared/AsyncState.vue'

const start=ref(today.value)
const end=ref(today.value)
const group=ref('outlet')
const names:Record<string,string>={
  outlet:'受理店',home:'原销售店',day:'受理日',clerk:'受理员',state:'办理进度',method:'付款方式',
}
const filter=current(()=>({from:start.value,to:end.value,group:group.value}))
const {data:book,error,loading,refresh}=useRead<Summary>('agency/summary',filter)
function name(code:string) {
  if (['outlet','home'].includes(group.value)) return shortName(code)
  if (group.value==='method') return payments[code]||code
  if (group.value==='state') return stages[code]?.[0]||code
  return code
}
defineExpose({reload:refresh})
</script>

<template>
  <div class="tools">
    <select v-model="group" aria-label="统计分组">
      <option v-for="(v,k) in names" :key="k" :value="k">按{{v}}</option>
    </select>
    <input type="date" v-model="start" aria-label="受理起日">至<input type="date" aria-label="受理止日" v-model="end">
    <button class="btn-link" @click="start=end=today">当日</button>
    <span class="gloss" v-if="book">金额按 {{book.currency}} 汇总</span>
  </div>
  <AsyncState :error="error" :loading="loading" @retry="refresh">
    <template v-if="book">
      <dl class="paper-band">
        <div><dt>申请笔数</dt><dd>{{numeric(book.totals.applications)}}</dd></div>
        <div><dt>其中异店</dt><dd>{{numeric(book.totals.remote)}}</dd></div>
        <div><dt>已占原票额度</dt><dd>{{money(book.totals.reserved,book.currency,true)}}</dd></div>
        <div><dt>实付退款</dt><dd>{{money(book.totals.paid,book.currency,true)}}</dd></div>
      </dl>
      <div class="grid-wrap">
        <table class="grid-table">
          <thead><tr>
            <th>{{names[group]}}</th><th class="num">申请</th><th class="num">异店</th><th class="num">待批</th>
            <th class="num">核准</th><th class="num">终止</th><th class="num">已退</th>
            <th class="num">申请额</th><th class="num">占用额</th><th class="num">实付额</th><th class="num">实付偏差</th>
          </tr></thead>
          <tbody>
            <tr v-for="row in [...book.items,{code:'合计',...book.totals}]" :key="row.code">
              <td class="nowrap"><strong>{{row.code==='合计'?row.code:name(row.code)}}</strong></td>
              <td class="num">{{numeric(row.applications)}}</td><td class="num">{{numeric(row.remote)}}</td>
              <td class="num">{{numeric(row.waiting)}}</td><td class="num">{{numeric(row.authorized)}}</td>
              <td class="num">{{numeric(row.discontinued)}}</td><td class="num">{{numeric(row.completed)}}</td>
              <td class="num">{{money(row.proposed,book.currency)}}</td><td class="num">{{money(row.reserved,book.currency)}}</td>
              <td class="num">{{money(row.paid,book.currency)}}</td>
              <td class="num" :class="{warning:row.variance}">{{money(row.variance,book.currency)}}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </template>
  </AsyncState>
</template>
