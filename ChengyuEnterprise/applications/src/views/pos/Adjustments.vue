<script setup lang="ts">
import { computed,ref } from 'vue'
import { type Basket,baseAmount } from './basket'
import { currency } from '@/core/station'
import { money,qty,percent } from '@/core/format'
import Modal from '@/shared/Modal.vue'

const props=defineProps<{basket:Basket}>()
const emit=defineEmits<{close:[]}>()
const {items,amend}=props.basket
const keys=ref(items.value.map(r=>r.key))
const bp=ref(10)
const memo=ref('')
const all=computed(()=>keys.value.length===items.value.length)
const selected=computed(()=>items.value.filter(r=>keys.value.includes(r.key)))
const full=computed(()=>selected.value.reduce((n,r)=>n+baseAmount(r),0))
const fraction=computed(()=>Math.round(Number(bp.value)*100))
const reduction=computed(()=>selected.value.reduce((n,r)=>n+Math.round(baseAmount(r)*fraction.value/10000),0))
function apply() {
  amend(keys.value,fraction.value,memo.value)
  emit('close')
}
</script>

<template>
  <Modal title="批量折让" :subtitle="'已选 '+keys.length+' 行，将覆盖各行原有的柜台折让'" submit="应用折让"
    :disabled="!keys.length" @close="emit('close')" @submit="apply">
    <div class="stack">
      <div class="form-grid">
        <label class="field">折让率（%）<input v-model.number="bp" aria-label="批量折让率" type="number" min="0" max="100" step=".01" required autofocus></label>
        <label class="field">柜台备注<input v-model.trim="memo" placeholder="如员工内购"></label>
      </div>
      <div class="row-tight wrap">
        <button type="button" class="btn btn-small" v-for="x in [0,5,10,15,20,30,50]" :key="x" @click="bp=x">{{ x?(100-x)/10+' 折':'恢复原价' }}</button>
      </div>
      <div class="grid-wrap line">
        <table class="grid-table">
          <thead><tr>
            <th class="fit"><input type="checkbox" aria-label="选择全部" :checked="all" @change="keys=all?[]:items.map(r=>r.key)"></th>
            <th>商品</th><th class="num">数量</th><th class="num">原折让</th><th class="num">原金额</th>
          </tr></thead>
          <tbody><tr v-for="r in items" :key="r.key">
            <td><input type="checkbox" v-model="keys" :value="r.key" :aria-label="'选择'+r.product.name"></td>
            <td>{{ r.product.name }}</td><td class="num">{{ qty(r.qty_milli) }}</td><td class="num">{{ percent(r.discount_bp) }}</td>
            <td class="num">{{ money(baseAmount(r),currency) }}</td>
          </tr></tbody>
        </table>
      </div>
      <div class="row-between">
        <span>柜台折让　{{ money(reduction,currency,true) }}</span>
        <strong>折后　{{ money(full-reduction,currency,true) }}</strong>
      </div>
      <p class="subtle">应用后重新计算会员权益与促销优惠。</p>
    </div>
  </Modal>
</template>
