<script setup lang="ts">
import type { Teller } from '@/core/bursar'
import { money } from '@/core/format'
import { currency } from '@/core/station'

defineProps<{rows:Teller[]}>()
</script>

<template>
  <div class="surface grid-wrap">
    <table class="grid-table small">
      <thead><tr><th>付款专户</th><th class="num">起始</th><th class="num">留底</th><th class="num">付款笔数</th>
        <th class="num">预计划出</th><th class="num">预计手续费</th><th class="num">划后余额</th></tr></thead>
      <tbody><tr v-for="r in rows" :key="r.account">
        <td>{{r.bank}}<p class="subtle">{{r.account}}</p></td>
        <td class="num">{{money(r.starting,currency)}}</td><td class="num">{{money(r.reserve,currency)}}</td>
        <td class="num">{{r.count}}</td>
        <td class="num">{{money(r.payment,currency)}}</td><td class="num">{{money(r.fees,currency)}}</td>
        <td class="num">{{money(r.remaining,currency)}}</td>
      </tr></tbody>
    </table>
  </div>
</template>
