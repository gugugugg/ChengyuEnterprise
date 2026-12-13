<script setup lang="ts">
import { ref } from 'vue'
import { useAction,notify } from '@/core/notices'
import { post,doc } from '@/core/rpc'
import { today } from '@/core/station'
import { amountStep,toMinor,fromMinor,quantityInput,milli,shiftDays } from '@/core/format'
import Modal from '@/shared/Modal.vue'
import ProductPicker from '../stock/ProductPicker.vue'
import type { Stock } from '../stock/stock'
import type { Agreement,Vendor } from './purchase'

const props=defineProps<{vendor:Vendor;initial?:Agreement}>()
const emit=defineEmits<{close:[];saved:[]}>()
const {working,reason,perform}=useAction()
const source=props.initial
const vendor=props.vendor
const sku=ref(source?.sku||'')
const price=ref(source?fromMinor(source.price,vendor.currency):'')
const minimum=ref(quantityInput(source?.min_milli||0))
const pack=ref(source?.pack||1)
const lead=ref(source?.delivery_days||vendor.lead_days)
const start=ref(source && source.end>=today.value ? shiftDays(source.end,1):today.value)
const end=ref(shiftDays(start.value,89))
const priority=ref(source?.priority||0)
function select(row:Stock) {
  sku.value=row.sku
  pack.value=row.sale_pack
  price.value=fromMinor(row.cost,vendor.currency)
}
function save() {
  perform(async()=>{
    const record=await post<Agreement>(doc('suppliers',vendor.id,'agreements'),{
      sku:sku.value,price:toMinor(price.value,vendor.currency),
      min_milli:milli(minimum.value),pack:pack.value,delivery_days:lead.value,
      priority:priority.value,start:start.value,end:end.value,
    })
    notify('已登记供货协议',record.id)
    emit('saved')
  },true)
}
</script>

<template>
  <Modal
    :title="source?'续签供货协议':'新增供货协议'" :subtitle="vendor.name+' · '+vendor.currency"
    submit="保存协议" :disabled="!sku" :pending="working" :error="reason" @submit="save" @close="emit('close')"
  >
    <div class="form-grid">
      <div class="field span-all">
        <span class="required">协议商品</span>
        <div v-if="source" class="notch">{{ source.sku }} · {{ source.name }}</div>
        <ProductPicker v-else price @choose="select" @remove="sku=''"/>
      </div>
      <label class="field">
        <span class="required">开始日</span><input v-model="start" type="date" :max="end" required>
      </label>
      <label class="field">
        <span class="required">结束日</span><input v-model="end" type="date" :min="start" required>
      </label>
      <label class="field">
        <span class="required">协议单价</span><input v-model="price" type="number" min="0" :step="amountStep(vendor.currency)" required>
      </label>
      <label class="field">
        <span>起订量</span><input v-model="minimum" type="number" step="0.001" min="0" required>
      </label>
      <label class="field">
        <span>包装数量</span><input v-model="pack" type="number" min="1" step="1" required>
      </label>
      <label class="field">
        <span>供货周期</span>
        <span class="unit-input"><input v-model="lead" type="number" min="0" step="1" required><span>天</span></span>
      </label>
      <label class="field">
        <span>优先级</span><input v-model="priority" type="number" step="1" required>
      </label>
      <p class="gloss align-end">同一商品同时符合多份协议时，按优先级从高到低选取。</p>
    </div>
  </Modal>
</template>
