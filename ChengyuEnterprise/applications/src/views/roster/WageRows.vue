<script setup lang="ts">
import { currency } from '@/core/station'
import { money } from '@/core/format'
import type { WageRow } from '@/core/roster'
defineProps<{items:WageRow[];selected?:string;detail?:boolean}>()
const emit=defineEmits<{pick:[string]}>()
</script>

<template>
  <div class="surface grid-wrap amounts">
    <table class="grid-table small">
      <thead><tr><th>姓名</th><th>岗位</th><th>天</th><th>计薪 / 延时（分）</th><th class="num">基本</th>
        <th class="num">加成</th><th class="num">补贴</th><th class="num">提成</th>
        <th class="num">调整</th><th class="num">合计</th></tr></thead>
      <tbody><tr v-for="r in items" :key="r.staff" :class="{picked:selected===r.staff}">
        <td>
          <button v-if="detail" type="button" class="btn-link" @click="emit('pick',r.staff)">{{r.name}}</button>
          <span v-else>{{r.name}}</span><p class="subtle">{{r.staff}}</p>
        </td>
        <td>{{r.role}}</td><td>{{r.workdays}}</td><td>{{r.minutes}} / {{r.overtime}}</td>
        <td class="num">{{money(r.basic,currency)}}</td><td class="num">{{money(r.premium,currency)}}</td>
        <td class="num">{{money(r.allowances,currency)}}</td><td class="num">{{money(r.commission,currency)}}</td>
        <td class="num">{{money(r.amendments,currency)}}</td><td class="num"><b>{{money(r.total,currency)}}</b></td>
      </tr></tbody>
    </table>
    <p v-if="!items.length" class="tools subtle">此期间没有可结算的已签工时。</p>
  </div>
</template>

<style scoped>
.amounts { max-height:38vh;overflow:auto }
.picked { background:var(--mist) }
</style>
