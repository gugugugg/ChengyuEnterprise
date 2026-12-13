<script setup lang="ts">
import { reactive,ref } from 'vue'
import { doc,post } from '@/core/rpc'
import { useRead } from '@/core/lists'
import { useAction,notify } from '@/core/notices'
import { type Product, type ItemDetails,storeForm } from '@/core/catalog'
import { toMinor,fromMinor,amountStep } from '@/core/format'
import { currency } from '@/core/station'
import Modal from '@/shared/Modal.vue'

const props=defineProps<{product?:Product}>()
const emit=defineEmits<{saved:[data:ItemDetails];close:[]}>()
const {perform,working,reason}=useAction()
const source=props.product
const categories=useRead<string[]>('categories')
const cost=ref(source?fromMinor(source.cost,currency.value):'')
const price=ref(source?fromMinor(source.list_price,currency.value):'')
const tax=ref(source?String(source.tax_bp/100):'')
const shelf=ref(source?.shelf_days==null?'':String(source.shelf_days))
const form=reactive({
  sku:source?.sku||'',barcode:source?.barcode||'',name:source?.name||'',category:source?.category||'',
  unit:source?.unit||'件',weighted:!!source?.weighted,sale_pack:source?.sale_pack||1,active:source?.active??true,
  origin:source?.origin||'',size:source?.size||'',brand:source?.brand||'',supplier:source?.supplier||'',
})
function weighted() {
  if (form.weighted && form.unit==='件') form.unit='kg'
  else if (!form.weighted && form.unit==='kg') form.unit='件'
}
function save() {
  perform(async()=>{
    const path=source?doc('products',source.sku,'edit'):'products'
    const data=await post<ItemDetails>(path,{
      ...storeForm(),...form,
      price:toMinor(price.value,currency.value),cost:toMinor(cost.value,currency.value),
      tax_bp:tax.value===''?undefined:Math.round(Number(tax.value)*100),
      supplier:form.supplier||null,shelf_days:shelf.value===''?null:Number(shelf.value),
    })
    notify(source?'商品档案已更新':'商品已登记',data.name)
    emit('saved',data)
  },true)
}
</script>

<template>
  <Modal
    :title="source?'编辑商品档案':'新增商品'" size="lg" :subtitle="source?.sku"
    submit="保存档案" :error="reason" :pending="working" @submit="save" @close="emit('close')"
  >
    <div class="stack-wide">
      <div class="form-grid three">
        <label class="field span-2"><span class="required">商品名称</span><input v-model.trim="form.name" required autofocus></label>
        <label class="field">
          <span class="required">商品分类</span>
          <select v-model="form.category" required>
            <option value="" disabled>请选择分类</option>
            <option v-for="category in categories.data.value" :key="category">{{ category }}</option>
          </select>
        </label>
        <label class="field"><span class="required">货号</span><input v-model.trim="form.sku" :disabled="!!source" required></label>
        <label class="field"><span class="required">主条码</span><input v-model.trim="form.barcode" :disabled="!!source" required></label>
        <label class="field"><span>品牌</span><input v-model.trim="form.brand"></label>
        <label class="field"><span>产地</span><input v-model.trim="form.origin"></label>
        <label class="field"><span>规格</span><input v-model.trim="form.size" placeholder="如 500mL"></label>
        <label class="field"><span class="required">计量单位</span><input v-model.trim="form.unit" required></label>
        <label class="field"><span>主供商编号</span><input v-model.trim="form.supplier" placeholder="供应商编码"></label>
        <label class="field">
          <span>保质期</span>
          <span class="unit-input"><input v-model="shelf" type="number" min="0" step="1" placeholder="可留空"><span>天</span></span>
        </label>
        <label class="field"><span>标准包装量</span><input v-model="form.sale_pack" type="number" min="1" required step="1"></label>
      </div>
      <div class="row-wide wrap">
        <label class="option"><input v-model="form.weighted" type="checkbox" @change="weighted">按重量销售</label>
        <label v-if="source" class="option"><input v-model="form.active" type="checkbox">允许销售</label>
      </div>
      <hr>
      <div class="form-grid three">
        <label class="field">
          <span class="required">目录价 · {{ currency }}</span>
          <input v-model="price" type="number" min="0" :step="amountStep(currency)" required :disabled="!!source">
          <small v-if="source">门店售价通过调价单调整。</small>
        </label>
        <label class="field">
          <span class="required">标准成本 · {{ currency }}</span>
          <input v-model="cost" type="number" min="0" :step="amountStep(currency)" required>
        </label>
        <label class="field">
          <span>税率</span>
          <span class="unit-input"><input v-model="tax" type="number" step=".01" min="0" placeholder="按分类"><span>%</span></span>
        </label>
      </div>
    </div>
  </Modal>
</template>
