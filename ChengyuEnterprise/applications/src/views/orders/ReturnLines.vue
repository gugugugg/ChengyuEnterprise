<script setup lang="ts">
import { computed } from 'vue'
import { type Currency,money,qty } from '@/core/format'
import { rest,conditions } from '@/core/trade'
import { type Choice,byWeight } from '@/core/returns'
import StepQty from '@/shared/StepQty.vue'

const rows=defineModel<Choice[]>({required:true})
defineProps<{unit:Currency;locked?:boolean;service?:boolean}>()
const all=computed(()=>rows.value.every(r=>r.selected))
function toggle() {
  const check=!all.value
  rows.value.forEach(r=>r.selected=check)
}
</script>

<template>
  <div v-if="rows.length" class="grid-wrap line">
    <table class="grid-table">
      <thead><tr>
        <th class="fit"><input type="checkbox" :checked="all" :disabled="locked" aria-label="选择全部商品" @change="toggle"></th>
        <th>商品</th><th class="num">剩余金额</th><th class="num">可退数量</th><th>{{ service?'涉及数量':'退回数量' }}</th>
        <th v-if="!service">货品状态</th>
      </tr></thead>
      <tbody><tr v-for="r in rows" :key="r.position" :data-selected="r.selected">
        <td><input type="checkbox" v-model="r.selected" :disabled="locked" :aria-label="'选择第'+r.position+'行'"></td>
        <td><button type="button" :disabled="locked" @click="r.selected=!r.selected">{{ r.name }}</button>
          <span class="aux">{{ r.sku }} · 原行 {{ r.position }}</span></td>
        <td class="num">{{ money(r.net-(r.returned_amount||0),unit) }}</td>
        <td class="num">{{ qty(rest(r)) }} {{ r.unit }}</td>
        <td><StepQty :label="'第'+r.position+'行数量'" :disabled="!r.selected||locked" :max="rest(r)" :weighted="byWeight(r)" v-model="r.amount"/></td>
        <td v-if="!service">
          <select v-model="r.quality" :disabled="!r.selected||locked" :aria-label="'第'+r.position+'行货品状态'">
            <option v-for="(name,k) in conditions" :key="k" :value="k">{{ name }}</option>
          </select>
        </td>
      </tr></tbody>
    </table>
  </div>
  <p v-else class="gloss">本单已无剩余可退商品。</p>
</template>
