<script setup lang="ts">
import { ref } from 'vue'
import { current } from '@/core/district'
import { type Estimate } from '@/core/pilots'
import { useRead } from '@/core/lists'
import { today, currency } from '@/core/station'
import { money, signedMoney, qty } from '@/core/format'
import AsyncState from '@/shared/AsyncState.vue'

const props=defineProps<{path:string}>()
defineEmits<{show:[position:number]}>()
const start=ref(today.value)
const end=ref(today.value)
const {data,error,loading,refresh}=useRead<Estimate>(props.path+'/sales',current(()=>({from:start.value,to:end.value})))
</script>

<template>
  <div class="surface">
    <div class="tools">
      <label class="row-tight">销售自 <input type="date" v-model="start"></label>
      <label class="row-tight">至 <input type="date" v-model="end"></label>
      <button class="btn-link" @click="refresh">重新测算</button>
    </div>
    <AsyncState :loading="loading" :error="error" :empty="!data?.items.length" label="本次核对未列出售价差异" @retry="refresh">
      <template v-if="data">
        <dl class="paper-band">
          <div><dt>净销售</dt><dd>{{money(data.totals.net,currency,true)}}</dd></div>
          <div><dt>销售价差</dt><dd>{{signedMoney(data.totals.sales_gap,currency)}}</dd></div>
          <div><dt>可售库存价差</dt><dd>{{signedMoney(data.totals.inventory_gap,currency)}}</dd></div>
        </dl>
        <div class="grid-wrap">
          <table class="grid-table small">
            <thead><tr><th>品项</th><th class="num">原价</th><th class="num">新价</th><th class="num">单价差</th>
              <th class="num">净销量</th><th class="num">销售价差</th><th class="num">可售</th><th class="num">库存价差</th></tr></thead>
            <tbody><tr v-for="r in data.items" :key="r.position">
              <td><button class="btn-link" @click="$emit('show',r.position)">{{r.title}}</button><p class="subtle">{{r.local_no}}</p></td>
              <td class="num">{{money(r.source,currency)}}</td><td class="num">{{money(r.proposal,currency)}}</td>
              <td class="num">{{signedMoney(r.price_gap,currency)}}</td><td class="num">{{qty(r.qty_milli)}}</td>
              <td class="num">{{signedMoney(r.sales_gap,currency)}}</td>
              <td class="num">{{qty(r.on_hand_milli-r.reserved_milli-r.blocked_milli)}}</td>
              <td class="num">{{signedMoney(r.inventory_gap,currency)}}</td>
            </tr></tbody>
          </table>
        </div>
        <p class="body-line gloss">销售按所选期间扣退后的数量测算，库存按当前可售量测算，单价差取点收时新册减原价。</p>
      </template>
    </AsyncState>
  </div>
</template>
