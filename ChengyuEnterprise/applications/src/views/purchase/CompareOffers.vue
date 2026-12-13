<script setup lang="ts">
import { ref, computed } from 'vue'
import { Download } from 'lucide-vue-next'
import { useRead } from '@/core/lists'
import { today } from '@/core/station'
import { money, qty, fromMinor } from '@/core/format'
import { saveSheet } from '@/core/export'
import Modal from '@/shared/Modal.vue'
import AsyncState from '@/shared/AsyncState.vue'
import StepQty from '@/shared/StepQty.vue'
import ProductPicker from '../stock/ProductPicker.vue'
import { type Stock, valuation } from '../stock/stock'
import { type Offer } from './purchase'

defineEmits<{close:[];order:[offer:Offer,quantity:number]}>()
const product = ref<Stock>()
const count = ref(1000)
const date = ref(today.value)
const sorting = ref('price')
const {data,error,loading,refresh} = useRead<Offer[]>('sourcing/offers',()=>({
  sku:product.value?.sku,qty_milli:count.value,date:date.value,
}),()=>!!product.value)
const results = computed(() => {
  const list = [...(data.value||[])]
  if (sorting.value==='terms') return list.sort((a,b)=>b.terms-a.terms)
  if (sorting.value==='delivery') return list.sort((a,b)=>a.delivery_days-b.delivery_days)
  return list.sort((a,b)=>a.currency.localeCompare(b.currency)||a.price-b.price)
})
function select(item:Stock) {
  product.value=item
  count.value=item.sale_pack*1000
}
function download() {
  saveSheet('询价_'+product.value!.sku+'_'+date.value,
    ['货号','数量','供应商','等级','币种','单价','金额','协议','包装','交期','账期','免运费'],
    results.value.map(r=>[
      r.sku,count.value/1000,r.supplier_name,r.grade,r.currency,fromMinor(r.price,r.currency),
      fromMinor(valuation(count.value,r.price),r.currency),r.agreement,r.pack,r.expected,r.terms,r.free_freight?'是':'否',
    ]))
}
</script>

<template>
  <Modal size="xl" title="供应商比价" subtitle="参考指定日期的协议与供货条件" @close="$emit('close')">
    <div class="stack-wide">
      <div class="form-grid three">
        <div class="field"><span>商品</span><ProductPicker @choose="select" @remove="product=undefined"/></div>
        <label class="field"><span>询价日</span><input v-model="date" type="date"></label>
        <div class="field">
          <span>需求量 · {{ product?.unit || '单位' }}</span>
          <StepQty v-model="count" :weighted="!!product?.weighted" :disabled="!product" label="需求量"/>
        </div>
      </div>
      <div class="empty-state" v-if="!product">请选择需询价的商品</div>
      <AsyncState v-else :loading="loading" :error="error" :empty="!results.length" label="未找到可用报价" @retry="refresh">
        <div class="row-between wrap">
          <h3>{{ product.name }}　{{ qty(count) }} {{ product.unit }}</h3>
          <select v-model="sorting" aria-label="比价排序">
            <option value="price">同币种按价格</option>
            <option value="delivery">交货快优先</option>
            <option value="terms">长账期优先</option>
          </select>
        </div>
        <div class="grid-wrap line">
          <table class="grid-table">
            <thead>
              <tr><th>供应商</th><th>等级</th><th class="num">单价</th><th class="num">总价</th><th>预计交货</th><th>账期</th><th>运费</th><th>操作</th></tr>
            </thead>
            <tbody>
              <tr v-for="row in results" :key="row.supplier_id">
                <td><div class="main-item">{{ row.supplier_name }}</div><span class="aux">{{ row.agreement || '目录价' }}</span></td>
                <td>{{ row.grade }}</td>
                <td class="num">{{ money(row.price,row.currency,true) }}</td>
                <td class="num weight">{{ money(valuation(count,row.price),row.currency) }}<span class="aux">{{ row.currency }}</span></td>
                <td class="timestamp">{{ row.expected }}<span class="aux">{{ row.delivery_days }} 天</span></td>
                <td class="nowrap">{{ row.terms }} 天</td>
                <td class="nowrap">{{ row.free_freight?'免运费':'另计' }}</td>
                <td><button class="btn-link" @click="$emit('order',row,count)">开单</button></td>
              </tr>
            </tbody>
          </table>
        </div>
        <p class="gloss">下单时按营业日重新核价，实际金额以整单询价结果为准。</p>
      </AsyncState>
    </div>
    <template #actions>
      <button class="btn" @click="$emit('close')">关闭</button>
      <button class="btn-primary" :disabled="!results.length" @click="download"><Download :size="16"/>导出比价单</button>
    </template>
  </Modal>
</template>
