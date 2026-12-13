<script setup lang="ts">
import { ref, watch } from 'vue'
import { online } from '@/core/station'
import { issue } from '@/core/district'
import { delivery, type Parcel } from '@/core/parcel'
import { useAction, notify } from '@/core/notices'
import Modal from '@/shared/Modal.vue'

const props=defineProps<{code?:string}>()
const emit=defineEmits<{received:[sheet:Parcel];close:[]}>()
const number=ref(props.code||'')
const handling=ref('counter')
const label=ref('')
const memo=ref('')
const {working,reason,perform}=useAction()
watch(handling,kind=>{
  if (kind==='counter') label.value=''
})
function register() {
  perform(async()=>{
    const base='agency/requests/'+encodeURIComponent(number.value)
    if (online.value) await issue(base+'/receive')
    const sheet=await issue<Parcel>(base+'/check-in',{
      parcel:label.value||undefined,handling:handling.value,memo:memo.value||undefined,
    })
    notify('已收件，待清点',sheet.id)
    emit('received',sheet)
  },true)
}
</script>

<template>
  <Modal title="登记验退收件" :subtitle="online?'按核准申请收件':'按已领回执收件'" submit="登记收件"
      :pending="working" :error="reason" @close="emit('close')" @submit="register">
    <div class="stack">
      <label class="field">
        <span>联办申请号</span>
        <input v-model.trim="number" :readonly="!!code" required placeholder="扫描或输入申请号">
      </label>
      <div class="form-grid">
        <label class="field">
          <span>收件方式</span>
          <select v-model="handling">
            <option v-for="(title,k) of delivery" :value="k" :key="k">{{title}}</option>
          </select>
        </label>
        <label class="field"><span>包裹单号</span><input v-model.trim="label" placeholder="快递或调运编号"></label>
      </div>
      <label class="field"><span>外包装与附件</span><textarea v-model.trim="memo" rows="3" placeholder="记录封装状态、清单或附件"/></label>
    </div>
  </Modal>
</template>
