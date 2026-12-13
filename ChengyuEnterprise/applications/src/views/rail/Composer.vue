<script setup lang="ts">
import { computed, reactive, ref, shallowRef, watch } from 'vue'
import { currency } from '@/core/station'
import { issue } from '@/core/district'
import { notify, useAction } from '@/core/notices'
import { amountStep, toMinor } from '@/core/format'
import { separate } from '@/core/register'
import { faces, type Order, type Preview } from '@/core/rail'
import Modal from '@/shared/Modal.vue'
import Proofs from './Proofs.vue'

const props=defineProps<{panel:string;addresses:number[];day:string}>()
const emit=defineEmits<{close:[];save:[string]}>()
const {reason,working,perform}=useAction()
const spec=reactive({
  day:props.day,offer:'standard',title:'',face:'',addresses:props.addresses.join('、'),skus:'',
  changed:false,first:props.day,last:props.day,price:'',reduction:10,fixed:false,tail:'',right:false,
})
const preview=shallowRef<Preview>()
const memo=ref('')
const special=computed(()=>['member','special'].includes(spec.offer))
const overrides=reactive<Record<number,{price:string;title:string;tail:string}>>({})
const separatePrices=ref(false)
const products=computed(()=>Object.keys(overrides).map(Number))
function prepare(){
  const rows=separate(spec.addresses).map(a=>Number(a.replace('-','')))
  const adjustments=separatePrices.value?products.value.map(address=>{
    const change=overrides[address]
    return {address,title:change.title||undefined,tail:change.tail||undefined,
      additional:change.price!==''?toMinor(change.price,currency.value):undefined}
  }):[]
  return {
    panel:props.panel,title:spec.title,day:spec.day,face:spec.face,changed_only:spec.changed,
    addresses:rows,skus:separate(spec.skus),memo:memo.value,overrides:adjustments,
    tag:{
      offer:spec.offer,first_day:special.value?spec.first:undefined,last_day:special.value?spec.last:undefined,
      additional:special.value&&spec.fixed?toMinor(spec.price,currency.value):undefined,
      discount_bp:special.value&&!spec.fixed?Math.round(spec.reduction*100):undefined,
      tail:spec.tail,right:spec.right,
    },
  }
}
function submit(){
  perform(async()=>{
    if(!preview.value){
      preview.value=await issue<Preview>('rail/orders/preview',prepare())
      return
    }
    const result=await issue<Order>('rail/orders',prepare())
    notify('编版单已送审',result.id+' · '+result.pieces+' 张')
    emit('save',result.id)
  },true)
}
function modify(){
  if(preview.value){
    for(const item of preview.value.items){
      overrides[item.address]??={price:'',title:'',tail:''}
    }
    separatePrices.value=true
    preview.value=undefined
  }
}
watch(()=>[spec.skus,spec.addresses,spec.face],()=>{
  separatePrices.value=false
  for(const id of products.value)delete overrides[id]
})
</script>

<template>
  <Modal :title="preview?'核对签样':'编制价签'" :subtitle="panel+' · '+currency" :size="preview?'xl':'lg'"
    :submit="preview?'留底送审':'预览签样'" :disabled="!!preview&&!preview.pieces"
    :error="reason" :pending="working" @close="emit('close')" @submit="submit">
    <div class="stack">
      <Proofs v-if="preview" :doc="preview"/>
      <template v-else>
        <div class="form-grid three">
          <label class="field span-2"><span>换签主题</span>
            <input v-model.trim="spec.title" autofocus placeholder="默认使用营业日和货架号">
          </label>
          <label class="field"><span>营业日</span><input v-model="spec.day" type="date" required></label>
          <label class="field span-2"><span>签位号</span>
            <input v-model="spec.addresses" placeholder="留空整排编制，多个以逗号隔开">
          </label>
          <label class="field"><span>夹条型号</span>
            <select v-model="spec.face">
              <option value="">全部型号</option>
              <option v-for="(name,k) in faces" :key="k" :value="k">{{name}}</option>
            </select>
          </label>
          <label class="field span-2"><span>指定货号</span><input v-model="spec.skus" placeholder="留空全部商品"></label>
          <label class="field-inline"><input type="checkbox" v-model="spec.changed">只编有变更的签位</label>
        </div>
        <h3>签面内容</h3>
        <div class="form-grid three">
          <label class="field"><span>价格方式</span>
            <select v-model="spec.offer">
              <option value="standard">正常售价</option><option value="special">促销</option>
              <option value="member">会员双价</option><option value="clear">清货</option><option value="pause">摘牌</option>
            </select>
          </label>
          <label class="field"><span>统一附注</span><input v-model.trim="spec.tail" placeholder="默认按签位"></label>
          <label class="field-inline"><input type="checkbox" v-model="spec.right">靠右排字</label>
          <template v-if="special">
            <label class="field"><span>活动首日</span><input v-model="spec.first" type="date" required></label>
            <label class="field"><span>活动末日</span><input v-model="spec.last" type="date" required></label>
            <label v-if="spec.fixed" class="field"><span>活动价 · 每件或千克</span>
              <input type="number" v-model="spec.price" :step="amountStep(currency)" min="0" required>
            </label>
            <label v-else class="field"><span>降价比例（%）</span>
              <input type="number" v-model.number="spec.reduction" min="0" max="100" step="0.01" required>
            </label>
            <label class="field-inline span-all"><input v-model="spec.fixed" type="checkbox">统一指定活动价</label>
          </template>
        </div>
        <template v-if="separatePrices">
          <h3>分签位调整</h3>
          <div class="grid-wrap surface">
            <table class="grid-table small">
              <thead><tr><th>签位</th><th>简称</th><th>附注</th><th v-if="special">单独活动价</th></tr></thead>
              <tbody><tr v-for="n in products" :key="n">
                <td>{{n}}</td>
                <td><input v-model.trim="overrides[n].title" :aria-label="n+' 简称'"></td>
                <td><input v-model.trim="overrides[n].tail" :aria-label="n+' 附注'"></td>
                <td v-if="special"><input v-model="overrides[n].price" type="number" :step="amountStep(currency)"
                  min="0" :aria-label="n+' 活动价'"></td>
              </tr></tbody>
            </table>
          </div>
        </template>
      </template>
      <label class="field"><span>编版说明</span><input v-model.trim="memo"></label>
    </div>
    <template #leading>
      <button v-if="preview" type="button" class="btn" @click="preview=undefined">返回修改</button>
      <button v-if="preview?.pieces" type="button" class="btn-link" @click="modify">逐签调整</button>
    </template>
  </Modal>
</template>
