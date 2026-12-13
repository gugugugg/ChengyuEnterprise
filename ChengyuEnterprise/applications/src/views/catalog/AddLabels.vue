<script setup lang="ts">
import { computed, ref } from 'vue'
import { Trash2 } from 'lucide-vue-next'
import { post } from '@/core/rpc'
import { currency,shop } from '@/core/station'
import { type Product, type PriceLabel,storeForm } from '@/core/catalog'
import { money } from '@/core/format'
import { notify,useAction } from '@/core/notices'
import Modal from '@/shared/Modal.vue'
import ProductLookup from '@/shared/ProductLookup.vue'
import LabelPress from './LabelPress.vue'

const props=defineProps<{products?:Product[]}>()
const emit=defineEmits<{close:[];saved:[]}>()
const {perform,reason,working}=useAction()
const copies=ref(1)
const preview=ref(false)
const items=ref((props.products || []).map(product=>({product,quantity:1})))
const submitted=ref<PriceLabel[]>([])
const amount=computed(()=>items.value.reduce((s,r)=>s+Number(r.quantity),0))
function add(product:Product) {
  const existing=items.value.find(r=>r.product.sku===product.sku)
  if (existing) existing.quantity+=copies.value
  else items.value.push({product,quantity:copies.value})
}
function save() {
  perform(async()=>{
    const rows=[...items.value]
    for (const item of rows) {
      const issued=await post<PriceLabel>('labels',{...storeForm(),sku:item.product.sku,quantity:item.quantity})
      submitted.value.push(issued)
      items.value.shift()
    }
    notify('价签已加入队列',submitted.value.length+' 个商品')
    preview.value=true
  },true)
}
function close() {
  if (submitted.value.length) emit('saved')
  else emit('close')
}
</script>

<template>
  <Modal
    v-if="!preview" size="lg" title="制作价签" :subtitle="shop.name"
    submit="生成并预览" :pending="working" :error="reason" :disabled="!items.length"
    @submit="save" @close="close"
  >
    <div class="stack-wide">
      <ProductLookup repeated all @select="add" :placeholder="'搜索要追加的商品'"/>
      <div class="row wrap">
        <label class="field-inline">统一份数<input v-model="copies" type="number" min="1" step="1" required></label>
        <button type="button" class="btn-link" @click="items.forEach(r=>r.quantity=copies)">应用到全部</button>
      </div>
      <div class="empty-state" v-if="!items.length">请选择要制作价签的商品</div>
      <div class="grid-wrap line" v-else>
        <table class="grid-table small">
          <thead><tr><th>商品</th><th>单位</th><th class="num">当前门店价</th><th>份数</th><th>操作</th></tr></thead>
          <tbody>
            <tr v-for="(r,i) in items" :key="r.product.sku">
              <td><div class="main-item">{{ r.product.name }}</div><span class="aux">{{ r.product.sku }} · {{ r.product.size }}</span></td>
              <td>{{ r.product.unit }}</td>
              <td class="num">{{ money(r.product.price,currency,true) }}</td>
              <td><input v-model="r.quantity" :aria-label="r.product.sku+'价签份数'" class="qty-field" type="number" min="1" required></td>
              <td><button class="btn-icon" type="button" :disabled="working" @click="items.splice(i,1)" title="移除"><Trash2 :size="16"/></button></td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
    <template #leading><span class="gloss">{{ items.length }} 个商品 · {{ amount }} 张价签</span></template>
  </Modal>
  <LabelPress v-else :records="submitted" @close="emit('saved')" @saved="emit('saved')"/>
</template>

<style scoped>
.field-inline input { width: 95px }
.grid-wrap { max-height: 50vh }
</style>
