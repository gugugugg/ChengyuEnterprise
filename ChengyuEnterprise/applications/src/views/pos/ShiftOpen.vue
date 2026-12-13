<script setup lang="ts">
import { ref } from 'vue'
import { type Shift,currency,shop,workstation,operator,refreshStatus,activate } from '@/core/station'
import { amountStep,toMinor } from '@/core/format'
import { storeQuery } from '@/core/catalog'
import { post } from '@/core/rpc'
import { notify,useAction } from '@/core/notices'
import Modal from '@/shared/Modal.vue'

const emit=defineEmits<{close:[];saved:[shift:Shift]}>()
const person=ref(operator.value)
const amount=ref('')
const {perform,working,reason}=useAction()
function save() {
  perform(async()=>{
    const data=await post<Shift>('shift/open',{...storeQuery(),operator:person.value.trim(),opening:toMinor(amount.value,currency.value)})
    if (workstation.role==='pos') activate('pos',data.operator)
    await refreshStatus()
    notify('已开班',data.operator+' · '+data.id)
    emit('saved',data)
  },true)
}
</script>

<template>
  <Modal title="开班登记" :subtitle="shop.name" size="sm" submit="确认开班"
    :disabled="!person.trim()" :pending="working" :error="reason" @close="emit('close')" @submit="save">
    <section class="stack">
      <label class="field"><span class="required">收银员</span><input v-model="person" required></label>
      <label class="field"><span class="required">备用金 · {{ currency }}</span>
        <input type="number" v-model="amount" :step="amountStep(currency)" min="0" required autofocus placeholder="实点金额">
      </label>
      <div class="actions">
        <button v-for="n in (currency==='JPY'?[0,5000,10000,20000]:[0,100,200,500])" :key="n" type="button" class="btn" @click="amount=String(n)">{{ n }}</button>
      </div>
    </section>
  </Modal>
</template>
