<script setup lang="ts">
import { computed,ref } from 'vue'
import { type Receipt,adjustable } from '@/core/trade'
import { storeForm } from '@/core/catalog'
import { doc,post } from '@/core/rpc'
import { money } from '@/core/format'
import { payments } from '@/core/labels'
import { notify,useAction } from '@/core/notices'
import Modal from '@/shared/Modal.vue'

const props=defineProps<{receipt:Receipt}>()
const emit=defineEmits<{close:[];saved:[row:Receipt]}>()
const {perform,working,reason}=useAction()
const methods=props.receipt.payments.filter(p=>adjustable.includes(p.method))
const index=ref(0)
const payment=computed(()=>methods[index.value])
const method=ref('')
const note=ref('')
const reference=ref('')
function save() {
  perform(async()=>{
    const row=await post<Receipt>(doc('orders',props.receipt.id,'correct-payment'),{
      ...storeForm(),position:index.value+1,method:method.value,reference:reference.value||undefined,reason:note.value,
    })
    notify('已更正收款方式',row.id)
    emit('saved',row)
  },true)
}
</script>

<template>
  <Modal title="更正收款方式" :subtitle="receipt.id" submit="确认更正" :pending="working" :error="reason"
    :disabled="!method||!note.trim()" @submit="save" @close="emit('close')">
    <div class="stack-wide">
      <div class="field">
        <span>原收款记录</span>
        <label v-for="(p,i) in methods" :key="i" class="option payment">
          <input type="radio" v-model="index" :value="i" @change="method=reference=''">
          <span>{{ payments[p.method] }}</span><span class="gloss grow">{{ p.reference }}</span>
          <strong>{{ money(p.amount,receipt.currency,true) }}</strong>
        </label>
      </div>
      <div class="form-grid">
        <label class="field"><span class="required">实际收款方式</span>
          <select v-model="method" required><option value="">请选择</option>
            <option v-for="m in adjustable.filter(v=>v!==payment?.method)" :key="m" :value="m">{{ payments[m] }}</option>
          </select>
        </label>
        <label class="field">实际收款流水号<input v-model.trim="reference" placeholder="凭据编号"></label>
      </div>
      <label class="field"><span class="required">更正原因</span><textarea v-model.trim="note" required rows="2"/></label>
      <p class="gloss">保留原交易金额，调整对应科目，留下更正凭据。</p>
    </div>
  </Modal>
</template>

<style scoped>
.payment { padding:10px 12px; background:var(--light); border-radius:8px }
.payment:has(input:checked) { background:var(--foam) }
</style>
