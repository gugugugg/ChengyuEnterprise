<script setup lang="ts">
import { ref } from 'vue'
import { type RequestDetail } from '@/core/onlineCare'
import { command } from '@/core/commerce'
import { post,doc } from '@/core/rpc'
import { useAction } from '@/core/notices'
import { amountStep,toMinor } from '@/core/format'
import Modal from '@/shared/Modal.vue'

const props=defineProps<{claim:RequestDetail}>()
const emit=defineEmits<{close:[];saved:[result:RequestDetail]}>()
const c=props.claim
const {working,perform,reason}=useAction()
const carrier=ref('门店自有运力')
const tracking=ref('')
const customer=ref('')
const phone=ref(c.phone)
const address=ref(c.address)
const appointment=ref('')
const cartons=ref(1)
const fee=ref<number|string>('')
const payer=ref('store')
function save() {
  perform(async()=>{
    const result=await post<RequestDetail>(doc('online/returns',c.id,'parcel'),{
      ...command(c.store_id),carrier:carrier.value,tracking:tracking.value||undefined,recipient:customer.value||undefined,
      phone:phone.value,address:address.value,appointment:appointment.value,cartons:cartons.value,
      fee:toMinor(fee.value,c.currency),who_pays:payer.value,
    })
    emit('saved',result)
  },true)
}
</script>

<template>
  <Modal title="登记回程运单" :subtitle="c.id" submit="登记运单" :pending="working" :error="reason" @submit="save" @close="$emit('close')">
    <div class="form-grid">
      <label class="field">取件联系人<input v-model.trim="customer" placeholder="沿用原收货人"></label>
      <label class="field">联系电话<input type="tel" v-model.trim="phone" required></label>
      <label class="field span-all">取件地址<input v-model.trim="address" required></label>
      <label class="field">承运方<input v-model.trim="carrier" required></label>
      <label class="field">回程运单号<input v-model.trim="tracking" placeholder="留空自动生成"></label>
      <label class="field">预约取件时间<input type="datetime-local" v-model="appointment"></label>
      <label class="field">包装件数<input type="number" v-model="cartons" min="1" required></label>
      <label class="field">运费（{{ c.currency }}）
        <input type="number" min="0" :step="amountStep(c.currency)" v-model="fee" placeholder="0">
      </label>
      <label class="field">承担方
        <select v-model="payer"><option value="store">门店</option><option value="customer">顾客</option><option value="supplier">供应商</option></select>
      </label>
    </div>
  </Modal>
</template>
