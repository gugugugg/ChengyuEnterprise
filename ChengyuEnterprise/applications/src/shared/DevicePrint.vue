<script setup lang="ts">
import { ref,shallowRef } from 'vue'
import { Printer } from 'lucide-vue-next'
import { post } from '@/core/rpc'
import { storeForm } from '@/core/catalog'
import { shop } from '@/core/station'
import { useAction } from '@/core/notices'
import DocRef from './DocRef.vue'
import StateTag from './StateTag.vue'
import Modal from './Modal.vue'

interface PrintResult {
  id:string
  text:string
  status:string
  copies:number
  printed:number
  last_error?:string
}
const props=defineProps<{id:string;template:'sale'|'refund'|'shift'|'shelf'|'scale';label?:string}>()
const emit=defineEmits<{paper:[];done:[job:PrintResult]}>()
const open=ref(false)
const quantity=ref(1)
const memo=ref('')
const result=shallowRef<PrintResult>()
const {perform,working,reason}=useAction()
function begin() {
  quantity.value=1
  memo.value=''
  reason.value=''
  result.value=undefined
  open.value=true
}
function print() {
  perform(async()=>{
    const job=await post<PrintResult>('devices/print',{
      ...storeForm(),order_id:props.id,template:props.template,copies:quantity.value,source:'counter',reason:memo.value,
    })
    result.value=job
    emit('done',job)
  },true)
}
</script>

<template>
  <button type="button" class="btn" @click="begin"><Printer :size="16"/>{{ label||'补打' }}</button>
  <Modal v-if="open" :title="result?'打印回单':'柜台打印'" :subtitle="id" size="sm"
    :submit="result?undefined:'发送到打印机'" :error="reason" :pending="working" @close="open=false" @submit="print">
    <div class="stack" v-if="result">
      <div class="row-between"><DocRef :code="result.id"/><StateTag :value="result.status"/></div>
      <p>已出纸 {{ result.printed }} / {{ result.copies }} 份</p>
      <p class="warning" v-if="result.last_error">{{ result.last_error }}</p>
      <pre>{{ result.text }}</pre>
    </div>
    <div class="stack" v-else>
      <p>门店　{{ shop.name }}</p>
      <label class="field">打印份数<input type="number" min="1" v-model.number="quantity" required autofocus></label>
      <label class="field">备注<input v-model="memo" placeholder="如顾客留存、账务复核"></label>
    </div>
    <template #leading><button type="button" class="btn-link" @click="emit('paper')">系统打印</button></template>
    <template #actions><button class="btn-primary" @click="open=false">完成</button></template>
  </Modal>
</template>

<style scoped>
pre { background:var(--light); border-radius:8px; padding:13px; font-size:13px; white-space:pre-wrap; overflow-wrap:anywhere; line-height:1.75 }
</style>
