<script setup lang="ts">
import { money,qty,type Currency } from '@/core/format'
import type { Fee } from '@/core/receiving'
defineProps<{fee:Fee;unit:Currency}>()
</script>

<template>
  <div class="surface">
    <div class="paper-control">
      <span>计费量 {{qty(fee.quantity_milli)}} · {{fee.cartons}} 箱</span>
      <span>候卸 {{fee.on_site.waiting}} 分　卸货 {{fee.on_site.handling}} 分</span>
      <b>合计 {{money(fee.total,unit,true)}}</b>
    </div>
    <div class="grid-wrap">
      <table class="grid-table">
        <thead><tr><th class="num">入场费</th><th class="num">装卸费</th><th class="num">低温作业</th>
          <th class="num">超时（分）</th><th class="num">计费单位数</th><th class="num">等候费</th></tr></thead>
        <tbody><tr>
          <td class="num">{{money(fee.entry,unit)}}</td><td class="num">{{money(fee.handling,unit)}}</td>
          <td class="num">{{money(fee.cooling,unit)}}</td><td class="num">{{fee.excess}}</td>
          <td class="num">{{fee.steps}}</td><td class="num">{{money(fee.waiting,unit)}}</td>
        </tr></tbody>
      </table>
    </div>
  </div>
</template>
