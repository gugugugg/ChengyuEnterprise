<script setup lang="ts">
import { ref,shallowRef } from 'vue'
import { CreditCard } from 'lucide-vue-next'
import { collect,paymentAction,deviceStates,type Payment } from '@/core/equipment'
import { payments } from '@/core/labels'
import { amountStep,toMinor,fromMinor,money } from '@/core/format'
import { currency } from '@/core/station'
import { useAction } from '@/core/notices'
import StateTag from '@/shared/StateTag.vue'
import DocRef from '@/shared/DocRef.vue'
import Modal from '@/shared/Modal.vue'

const props=defineProps<{amount?:number;method?:string;methods?:string[]}>()
const emit=defineEmits<{close:[];changed:[entry:Payment];collected:[entry:Payment]}>()
const method=ref(props.method||props.methods?.[0]||'card')
const sum=ref(props.amount?fromMinor(props.amount,currency.value):'')
const later=ref(false)
const record=shallowRef<Payment>()
const {perform,working,reason}=useAction()
function submit() {
  perform(async()=>{
    const amount=toMinor(sum.value,currency.value)
    const pay=record.value?await paymentAction(record.value.id,'check'):await collect(method.value,amount,later.value)
    record.value=pay
    emit('changed',pay)
    if(pay.local_state==='approved'&&props.amount!=null) emit('collected',pay)
  },true)
}
</script>

<template>
  <Modal :title="record?'终端回执':'终端收款'" :subtitle="record?.id" size="sm"
    :submit="record?(record.local_state==='waiting'?'取回回执':undefined):'发送到终端'"
    :pending="working" :error="reason" @submit="submit" @close="emit('close')">
    <div v-if="record" class="stack">
      <div class="row-between"><span>{{ payments[record.method] }}</span><StateTag :value="record.local_state" :terms="deviceStates"/></div>
      <strong class="price-big">{{ money(record.amount,currency,true) }}</strong>
      <div class="row-between" v-if="record.authorisation">授权号<DocRef :code="record.authorisation"/></div>
      <p v-else class="subtle">可在终端流水中取回回执，请勿重复扣款。</p>
    </div>
    <div v-else class="stack">
      <div class="row-between" v-if="amount!=null">
        <span class="row-tight"><CreditCard :size="18"/>{{ payments[method] }}</span>
        <strong class="price-big">{{ money(amount,currency,true) }}</strong>
      </div>
      <template v-else>
        <label class="field">收款渠道<select aria-label="收款渠道" v-model="method" required>
          <option v-for="m in methods" :key="m" :value="m">{{ payments[m] }}</option>
        </select></label>
        <label class="field">金额（{{ currency }}）<input type="number" v-model="sum" :min="amountStep(currency)" :step="amountStep(currency)" required autofocus></label>
      </template>
      <label class="field-inline"><input type="checkbox" v-model="later">稍后取回回执</label>
      <p class="subtle" v-if="amount==null">独立收款后，凭授权号在柜台补录关联小票。</p>
    </div>
    <template #actions><button class="btn-primary" @click="emit('close')">完成</button></template>
  </Modal>
</template>
