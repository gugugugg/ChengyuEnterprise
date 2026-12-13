<script setup lang="ts">
import { computed, ref } from 'vue'
import { useAction, notify } from '@/core/notices'
import { doc, post } from '@/core/rpc'
import { operator } from '@/core/station'
import { qty, money, milli, amountStep, fromMinor, toMinor, quantityInput } from '@/core/format'
import Modal from '@/shared/Modal.vue'
import { valuation } from '../stock/stock'
import type { Purchase } from './purchase'

const props = defineProps<{order:Purchase}>()
const emit = defineEmits<{saved:[value:Purchase];close:[]}>()
const {perform,working,reason} = useAction()
const unit = props.order.currency
const expected = ref(props.order.expected)
const notes = ref(props.order.notes || '')
const rows = ref(props.order.lines.map(row=>({
  row,qty:quantityInput(row.qty_milli),price:fromMinor(row.cost,unit),day:row.expected,
})))
const changes = computed(()=>rows.value.map(edit=>({
  sku:edit.row.sku,position:edit.row.position,qty_milli:milli(edit.qty),
  cost:toMinor(edit.price,unit),expected:edit.day,
})))
const total = computed(()=>changes.value.reduce((n,r)=>n+valuation(r.qty_milli,r.cost),0)
  + props.order.freight-props.order.discount)
function applyDates() {
  for (const edit of rows.value) {
    if (edit.row.outstanding_milli) edit.day=expected.value
  }
}
function save() {
  perform(async()=>{
    const result = await post<Purchase>(doc('purchases',props.order.id,'revise'),{
      expected:expected.value,notes:notes.value,lines:changes.value,operator:operator.value,
    })
    notify('采购单已变更',result.id)
    emit('saved',result)
  },true)
}
</script>

<template>
  <Modal size="xl" title="变更采购单" :subtitle="order.id+' · '+order.supplier_name"
    submit="保存变更" :pending="working" :error="reason" @submit="save" @close="emit('close')">
    <div class="stack-wide">
      <div class="row wrap">
        <label class="field-inline">预计交货日<input v-model="expected" type="date" required></label>
        <button type="button" class="btn btn-small" @click="applyDates">套用到未收齐行</button>
      </div>
      <div class="grid-wrap line">
        <table class="grid-table small">
          <thead><tr><th>商品</th><th class="num">已收</th><th>采购量</th><th>单价</th><th>交期</th><th class="num">金额</th></tr></thead>
          <tbody>
            <tr v-for="(edit,i) in rows" :key="edit.row.position">
              <td><div class="main-item">{{ edit.row.name }}</div><span class="aux">{{ edit.row.sku }} · {{ edit.row.unit }}</span></td>
              <td class="num">{{ qty(edit.row.received_milli) }}</td>
              <td><input v-model="edit.qty" type="number" class="qty-field" :aria-label="edit.row.sku+'采购量'"
                :min="quantityInput(edit.row.received_milli || (edit.row.weighted?1:1000))"
                :step="edit.row.weighted ? .001 : 1" required></td>
              <td><input v-model="edit.price" type="number" class="qty-field" :aria-label="edit.row.sku+'单价'"
                :step="amountStep(unit)" min="0" :disabled="!!edit.row.received_milli" required></td>
              <td><input v-model="edit.day" type="date" :aria-label="edit.row.sku+'交期'" required></td>
              <td class="num">{{ money(valuation(changes[i].qty_milli,changes[i].cost),unit) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <label class="field">
        <span>订单备注</span>
        <textarea v-model="notes" rows="2"/>
      </label>
      <div class="row-between wrap">
        <span class="subtle">已实收行单价不可改。运费和折让沿用原单。</span>
        <span>调整后　<b class="price">{{ money(total,unit,true) }}</b></span>
      </div>
    </div>
  </Modal>
</template>
