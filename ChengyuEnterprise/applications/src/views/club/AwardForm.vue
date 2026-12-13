<script setup lang="ts">
import { ref,shallowRef } from 'vue'
import { post } from '@/core/rpc'
import { currency,today,shop } from '@/core/station'
import { amountStep,shiftDays,toMinor } from '@/core/format'
import { type Product,storeForm } from '@/core/catalog'
import type { Award } from '@/core/club'
import { notify,useAction } from '@/core/notices'
import ProductLookup from '@/shared/ProductLookup.vue'
import StepQty from '@/shared/StepQty.vue'
import Modal from '@/shared/Modal.vue'

const emit=defineEmits<{close:[];saved:[]}>()
const item=shallowRef<Product>()
const name=ref('')
const units=ref(1000)
const points=ref(100)
const extra=ref(0)
const stock=ref(10)
const cap=ref<number|''>('')
const start=ref(today.value)
const end=ref(shiftDays(today.value,30))
const {working,reason,perform}=useAction()
function select(p:Product) {
  if (!name.value) name.value=p.name
  units.value=1000
}
function save() {
  perform(async()=>{
    const result=await post<Award>('awards',{
      ...storeForm(),name:name.value,sku:item.value!.sku,qty_milli:units.value,
      required:points.value,stock:stock.value,extra:toMinor(extra.value,currency.value),
      limit_per_member:cap.value||null,starts:start.value,ends:end.value,
    })
    notify('礼品已上架',result.id)
    emit('saved')
  },true)
}
</script>

<template>
  <Modal title="上架礼品" :subtitle="shop.name" submit="确认上架" :pending="working" :error="reason" :disabled="!item"
    @close="$emit('close')" @submit="save">
    <div class="form-grid">
      <div class="field span-all"><span class="required">出库商品</span><ProductLookup v-model="item" autofocus @select="select"/></div>
      <label class="field">礼品名称<input v-model.trim="name" required></label>
      <div class="field"><span>每份数量 {{ item?.unit }}</span><StepQty v-model="units" :weighted="item?.weighted"/></div>
      <label class="field">每份积分<input type="number" min="1" v-model.number="points" required></label>
      <label class="field">每份补差款 · {{ currency }}<input type="number" min="0" :step="amountStep(currency)" v-model.number="extra" required></label>
      <label class="field">可兑换总份数<input type="number" min="1" v-model.number="stock" required></label>
      <label class="field">每人限兑<input type="number" min="1" v-model.number="cap" placeholder="不限"></label>
      <label class="field">起始日<input type="date" v-model="start" required></label>
      <label class="field">截止日<input type="date" v-model="end" :min="start" required></label>
      <p class="gloss span-all">预约时占用库存并扣减积分，领取时收取补差款并出库。</p>
    </div>
  </Modal>
</template>
