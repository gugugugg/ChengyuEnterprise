<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useAction } from '@/core/notices'
import { useList } from '@/core/lists'
import { doc, post } from '@/core/rpc'
import { qty, money, milli, quantityInput, shortDate } from '@/core/format'
import { operator } from '@/core/station'
import Modal from '@/shared/Modal.vue'
import RecordSet from '@/shared/RecordSet.vue'
import { type Lot, valuation } from '../stock/stock'
import type { Purchase, VendorClaim } from './purchase'

const props=defineProps<{order:Purchase}>()
const emit=defineEmits<{saved:[record:VendorClaim];close:[]}>()
const {perform,working,reason}=useAction()
const options = props.order.lines.filter(row=>row.received_milli>row.returned_milli)
const position = ref(options[0].position)
const line = computed(()=>options.find(r=>r.position===position.value)!)
const count = ref('')
const note = ref('')
const receipt = ref('')
const lot = ref<Lot>()
const max = computed(()=>Math.min(line.value.received_milli-line.value.returned_milli,lot.value?.qty_milli??Infinity))
const lots = useList<Lot>('stock/lots',()=>({
  warehouse_id:props.order.warehouse_id,receipt:receipt.value,sku:line.value.sku,status:'available',
}),{enabled:()=>!!receipt.value,size:8})
watch([position,receipt],()=>{lot.value=undefined;count.value=''})
function save() {
  perform(async()=>{
    const result=await post<VendorClaim>(doc('purchases',props.order.id,'return'),{
      sku:line.value.sku,position:line.value.position,qty_milli:milli(count.value),
      reason:note.value.trim(),operator:operator.value,lot_id:lot.value?.id,
    })
    emit('saved',result)
  },true)
}
</script>

<template>
  <Modal
    title="办理退供" :subtitle="order.id+' · '+order.supplier_name" size="lg"
    :disabled="!note.trim() || (!!receipt && !lot)" :pending="working" :error="reason"
    submit="确认退供" @submit="save" @close="emit('close')"
  >
    <div class="stack-wide">
      <div class="form-grid">
        <label class="field">
          <span>采购行</span>
          <select v-model="position">
            <option v-for="r in options" :key="r.position" :value="r.position">{{ r.position }} · {{ r.name }} · {{ r.sku }}</option>
          </select>
        </label>
        <label class="field">
          <span>来源入库单</span>
          <select v-model="receipt">
            <option value="">自动匹配本采购单批次</option>
            <option v-for="r in order.receipts" :key="r.id" :value="r.id">{{ r.id }} · {{ shortDate(r.created_at) }}</option>
          </select>
        </label>
      </div>
      <RecordSet v-if="receipt" :source="lots" v-slot="{items}" compact label="本入库单暂无可退的放行批次">
        <table class="grid-table small">
          <thead><tr><th>选择</th><th>生产批号</th><th>货位</th><th>到期日</th><th class="num">剩余</th></tr></thead>
          <tbody>
            <tr v-for="r in items" :key="r.id" class="clickable" @click="lot=r">
              <td><input v-model="lot" type="radio" :aria-label="r.batch" :value="r"></td>
              <td>{{ r.batch }}</td><td>{{ r.bin }}</td><td>{{ shortDate(r.expires) }}</td>
              <td class="num">{{ qty(r.qty_milli) }} {{ r.unit }}</td>
            </tr>
          </tbody>
        </table>
      </RecordSet>
      <div class="form-grid">
        <label class="field">
          <span class="required">退供量 · 上限 {{ qty(max) }} {{ line.unit }}</span>
          <span class="unit-input">
            <input v-model="count" type="number" required autofocus
              :step="line.weighted ? .001 : 1" :min="line.weighted ? .001 : 1" :max="quantityInput(max)">
            <span>{{ line.unit }}</span>
          </span>
        </label>
        <label class="field">
          <span class="required">退供原因</span>
          <input v-model="note" placeholder="商品瑕疵、交付不符等" required>
        </label>
      </div>
      <div class="notch row-between wrap">
        <span>原采购单价 {{ money(line.cost,order.currency,true) }}</span>
        <span>预计退供金额　<b>{{ money(valuation(milli(count),line.cost),order.currency,true) }}</b></span>
      </div>
    </div>
  </Modal>
</template>
