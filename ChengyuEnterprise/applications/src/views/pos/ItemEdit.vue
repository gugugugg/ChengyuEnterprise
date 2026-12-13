<script setup lang="ts">
import { computed,ref } from 'vue'
import { Trash2 } from 'lucide-vue-next'
import { type Goods } from './basket'
import { currency } from '@/core/station'
import { money,milli,qty,quantityInput,percent } from '@/core/format'
import Modal from '@/shared/Modal.vue'

const props=defineProps<{row:Goods}>()
const emit=defineEmits<{close:[];remove:[];save:[value:Goods,split:number]}>()
const product=props.row.product
const unit=product.weighted?1:1000
const split=ref(false)
const value=ref(quantityInput(props.row.qty_milli))
const discount=ref(props.row.discount_bp/100)
const memo=ref(props.row.memo)
const available=computed(()=>split.value?props.row.qty_milli-unit:undefined)
const amount=computed(()=>milli(value.value))
const bp=computed(()=>Math.round(Number(discount.value)*100))
const gross=computed(()=>Math.round(amount.value*product.price/1000))
const savings=computed(()=>Math.round(gross.value*bp.value/10000))
function change(partial:boolean) {
  split.value=partial
  value.value=quantityInput(partial?props.row.qty_milli-unit:props.row.qty_milli)
}
function save() {
  const updated={...props.row,qty_milli:amount.value,discount_bp:bp.value,memo:memo.value}
  emit('save',updated,split.value?props.row.qty_milli-amount.value:0)
}
</script>

<template>
  <Modal :title="product.name" :subtitle="row.sku+' · '+product.size+' · '+product.barcode" :submit="split?'拆分明细':'保存修改'" @close="emit('close')" @submit="save">
    <div class="stack">
      <div class="row-between">
        <span>单价　<strong class="price">{{ money(product.price,currency,true) }} / {{ product.unit }}</strong></span>
        <span class="subtle">可用 {{ qty(product.stock_milli) }} {{ product.unit }}</span>
      </div>
      <div class="segments" v-if="row.qty_milli>unit">
        <button type="button" :aria-pressed="!split" @click="change(false)">整行调整</button>
        <button type="button" :aria-pressed="split" @click="change(true)">拆出部分商品</button>
      </div>
      <div class="form-grid">
        <label class="field">{{ split?'拆出数量':'销售数量' }} · {{ product.unit }}
          <input type="number" :step="unit/1000" :min="unit/1000" :max="available==null?undefined:available/1000" required autofocus
            v-model="value" aria-label="销售数量" @focus="($event.target as HTMLInputElement).select()">
        </label>
        <label class="field">柜台折让（%）
          <input type="number" min="0" max="100" step="0.01" v-model.number="discount" aria-label="柜台折让" placeholder="0">
        </label>
        <p class="subtle span-all" v-if="split">
          原行 {{ qty(row.qty_milli) }} {{ product.unit }}，保留 {{ qty(row.qty_milli-amount) }} {{ product.unit }}，原行折让 {{ percent(row.discount_bp) }}。
        </p>
        <div class="actions span-all">
          <button class="btn btn-small" type="button" v-for="x in [0,5,10,20,50,100]" :key="x" @click="discount=x">{{ x===0?'原价':x===100?'赠送':(100-x)/10+' 折' }}</button>
        </div>
        <label class="field span-all">柜台备注<input v-model.trim="memo" placeholder="如临期、陈列品或包装破损"></label>
      </div>
      <div class="row-between wrap">
        <span class="subtle">折让 {{ money(savings,currency,true) }}，另计会员和活动优惠</span>
        <strong class="price">{{ money(gross-savings,currency,true) }}</strong>
      </div>
    </div>
    <template #leading><button type="button" class="btn-link danger" @click="emit('remove')"><Trash2 :size="15"/>删除商品</button></template>
  </Modal>
</template>
