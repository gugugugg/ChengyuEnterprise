<script setup lang="ts">
import { computed } from 'vue'
import type { Refund } from '@/core/advances'
import { money, stamp, type Currency } from '@/core/format'
import { payments } from '@/core/labels'

const props=defineProps<{items:Refund[];unit:Currency;selectable?:boolean}>()
const emit=defineEmits<{open:[id:string]}>()
const chosen=defineModel<string[]>({default:()=>[]})
const all=computed(()=>!!props.items.length&&props.items.every(r=>chosen.value.includes(r.application)))
function toggle() {
  chosen.value=all.value?[]:props.items.map(r=>r.application)
}
</script>

<template>
  <div class="grid-wrap">
    <table class="grid-table">
      <thead><tr>
        <th v-if="selectable"><input type="checkbox" :checked="all" :indeterminate="!all&&!!chosen.length"
          @change="toggle" aria-label="选择全部退款"></th>
        <th>付款 / 申请</th><th>实付时间</th><th>受理人</th><th class="num">垫付</th>
        <th class="num">内含税</th><th class="num">货品成本</th><th class="num">手续费</th><th class="num">应拨</th>
      </tr></thead>
      <tbody>
        <tr v-for="r of items" :key="r.application">
          <td v-if="selectable">
            <input type="checkbox" v-model="chosen" :value="r.application" :aria-label="'选择 '+r.refund_no">
          </td>
          <td>
            <span class="mono" v-if="selectable">{{r.refund_no}}</span>
            <button v-else class="stub-number" @click="emit('open',r.application)">{{r.refund_no}}</button>
            <span class="aux mono">{{r.application}}</span>
          </td>
          <td class="nowrap">{{stamp(r.paid_at)}}<span class="aux">{{payments[r.method]||r.method}}</span></td>
          <td class="nowrap">{{r.operator}}<span class="aux">{{r.customer||'散客'}}</span></td>
          <td class="num">{{money(r.amount,unit)}}</td><td class="num">{{money(r.tax,unit)}}</td>
          <td class="num">{{money(r.goods,unit)}}</td><td class="num">{{money(r.commission,unit)}}</td>
          <td class="num"><strong>{{money(r.payable,unit)}}</strong></td>
        </tr>
      </tbody>
    </table>
  </div>
</template>
