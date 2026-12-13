<script setup lang="ts">
import { computed, ref } from 'vue'
import { amountStep,fromMinor,money,toMinor,signedMoney } from '@/core/format'
import { useAction,notify } from '@/core/notices'
import { doc,post } from '@/core/rpc'
import { currency,shop,today } from '@/core/station'
import { type Product,type PriceChange,marginRate,storeForm } from '@/core/catalog'
import Modal from '@/shared/Modal.vue'
import ProductLookup from '@/shared/ProductLookup.vue'

const props=defineProps<{product?:Product}>()
const emit=defineEmits<{close:[];saved:[]}>()
const selected=ref<Product|undefined>(props.product)
const price=ref(props.product?fromMinor(props.product.price,currency.value):'')
const effective=ref(today.value)
const memo=ref('')
const {working,perform,reason}=useAction()
const current=computed(()=>toMinor(price.value,currency.value))
function entered(item:Product) {
  price.value=fromMinor(item.price,currency.value)
}
function save() {
  perform(async()=>{
    const result=await post<PriceChange>(doc('products',selected.value!.sku,'price'),{
      ...storeForm(),effective:effective.value,price:current.value,reason:memo.value,
    })
    notify(effective.value>today.value?'调价已排期':'调价单已登记',result.id)
    emit('saved')
  },true)
}
</script>

<template>
  <Modal title="新建调价单" :subtitle="shop.name+' · '+currency"
    submit="确认调价" :pending="working" :error="reason" :disabled="!selected || !memo"
    @submit="save" @close="emit('close')"
  >
    <div class="stack-wide">
      <div v-if="!product" class="field">
        <span class="required">选择商品</span>
        <ProductLookup v-model="selected" all @select="entered"/>
      </div>
      <template v-if="selected">
        <div v-if="product" class="row-between">
          <h3>{{ selected.name }}</h3><code>{{ selected.sku }}</code>
        </div>
        <dl class="detail-grid three">
          <div><dt>当前售价</dt><dd>{{ money(selected.price,currency,true) }}</dd></div>
          <div><dt>目录价</dt><dd>{{ money(selected.list_price,currency,true) }}</dd></div>
          <div><dt>标准成本</dt><dd>{{ money(selected.cost,currency,true) }}</dd></div>
        </dl>
      </template>
      <div class="form-grid">
        <label class="field">
          <span class="required">调整后售价</span>
          <input v-model="price" type="number" min="0" :step="amountStep(currency)" required :autofocus="!!product">
        </label>
        <label class="field">
          <span class="required">生效日</span><input v-model="effective" type="date" required>
        </label>
        <label class="field span-all">
          <span class="required">调价原因</span>
          <textarea v-model.trim="memo" required rows="2" placeholder="门店定价、市场变化或调价通知编号"/>
        </label>
      </div>
      <div v-if="selected" class="notch row-between wrap" :class="{warn:current<selected.cost}">
        <span>变动 {{ signedMoney(current-selected.price,currency) }}</span>
        <span>预计毛利率 {{ marginRate(current,selected.cost) }}</span>
      </div>
    </div>
  </Modal>
</template>
