<script setup lang="ts">
import { ref } from 'vue'
import { type Shift,currency,refreshStatus,shift } from '@/core/station'
import { money,amountStep,fromMinor,toMinor } from '@/core/format'
import { storeForm } from '@/core/catalog'
import { post } from '@/core/rpc'
import { notify,useAction } from '@/core/notices'
import Modal from '@/shared/Modal.vue'

const props=defineProps<{direction?:string}>()
const emit=defineEmits<{close:[];saved:[row:Shift]}>()
const direction=ref(props.direction||'in')
const note=ref('')
const receipt=ref('')
const amount=ref('')
const {perform,working,reason}=useAction()
function save() {
  perform(async()=>{
    const row=await post<Shift>('shift/float',{
      ...storeForm(),direction:direction.value,amount:toMinor(amount.value,currency.value),
      reason:note.value,receipt:receipt.value||undefined,
    })
    await refreshStatus()
    notify('钱箱记录已更新',row.id)
    emit('saved',row)
  },true)
}
</script>

<template>
  <Modal title="备用金存取" :subtitle="shift?.id" size="sm" :submit="direction==='in'?'确认存入':'确认取出'"
    :pending="working" :error="reason" :disabled="!amount||!note.trim()" @close="emit('close')" @submit="save">
    <div v-if="shift" class="stack">
      <div class="row-between"><span>当前钱箱应有</span><strong class="price">{{ money(shift.expected_cash,currency,true) }}</strong></div>
      <div class="option-group">
        <label class="option"><input type="radio" v-model="direction" value="in">存入</label>
        <label class="option"><input type="radio" v-model="direction" value="out">取出</label>
      </div>
      <label class="field"><span class="required">金额 · {{ currency }}</span>
        <input type="number" v-model="amount" :max="direction==='out'?fromMinor(shift.expected_cash,currency):undefined"
          :min="amountStep(currency)" :step="amountStep(currency)" required autofocus>
      </label>
      <label class="field"><span class="required">事由</span><input v-model.trim="note" list="move-options" required placeholder="选择或输入">
        <datalist id="move-options"><option value="补充零钱"/><option value="大额缴存"/><option value="差额补回"/><option value="交接调拨"/></datalist>
      </label>
      <label class="field">收据编号<input v-model.trim="receipt" placeholder="选填"></label>
    </div>
  </Modal>
</template>
