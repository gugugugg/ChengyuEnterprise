<script setup lang="ts">
import { computed } from 'vue'
import { money, type Currency } from '@/core/format'
import type { Settlement } from '@/core/advances'
import { shortName } from '@/core/district'

const props=defineProps<{step:Settlement;unit:Currency}>()
const debit=computed(()=>props.step.entries.reduce((n,r)=>n+r.debit,0))
const credit=computed(()=>props.step.entries.reduce((n,r)=>n+r.credit,0))
</script>

<template>
  <div class="stack">
    <div class="row-between wrap">
      <strong>{{shortName(step.store_id)}} · {{step.title}}</strong>
      <span class="gloss">往来户 {{shortName(step.party)}} / {{unit}}</span>
    </div>
    <div class="grid-wrap">
      <table class="grid-table">
        <thead><tr>
          <th>科目</th><th>摘要</th><th>辅助核算</th><th class="num">借方</th><th class="num">贷方</th>
        </tr></thead>
        <tbody>
          <tr v-for="(r,i) of step.entries" :key="i">
            <td class="mono">{{r.account}}</td><td class="nowrap">{{r.memo}}</td>
            <td>{{r.dimension||r.counterpart||'—'}}</td>
            <td class="num">{{r.debit?money(r.debit,unit):''}}</td><td class="num">{{r.credit?money(r.credit,unit):''}}</td>
          </tr>
        </tbody>
        <tfoot><tr>
          <th colspan="3">合计</th><th class="num">{{money(debit,unit,true)}}</th>
          <th class="num" :class="{warning:debit!==credit}">{{money(credit,unit,true)}}</th>
        </tr></tfoot>
      </table>
    </div>
  </div>
</template>
