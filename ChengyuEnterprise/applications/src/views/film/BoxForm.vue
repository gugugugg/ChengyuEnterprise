<script setup lang="ts">
import { ref } from 'vue'
import { operator, shop } from '@/core/station'
import { issue } from '@/core/district'
import { notify, useAction } from '@/core/notices'
import type { Box } from '@/core/film'
import Modal from '@/shared/Modal.vue'

const props=defineProps<{original?:Box}>()
const emit=defineEmits<{close:[];done:[created:Box]}>()
const title=ref(props.original?.title||'')
const location=ref(props.original?.location||'')
const custodian=ref(props.original?.custodian||operator.value)
const slots=ref(props.original?.current_limit||24)
const notes=ref(props.original?.notes||'')
const {perform,working,reason}=useAction()
function register() {
  perform(async()=>{
    const url=props.original?'film-boxes/'+props.original.id+'/revise':'film-boxes'
    const result=await issue<Box>(url,{
      title:title.value,location:location.value,custodian:custodian.value,slots:slots.value,notes:notes.value,
    })
    notify(props.original?'资料柜已更新':'资料柜已登记',result.id)
    emit('done',result)
  },true)
}
</script>

<template>
  <Modal :title="original?'调整资料柜':'登记资料柜'" :subtitle="shop.name" :submit="original?'保存调整':'登记新柜'"
      :pending="working" :error="reason" @submit="register" @close="emit('close')">
    <div class="stack">
      <label class="field"><span>柜名</span><input required v-model.trim="title" placeholder="如 12 月营业凭单"></label>
      <label class="field"><span>存放位置</span><input required v-model.trim="location" placeholder="楼层、房间、柜列"></label>
      <div class="form-grid">
        <label class="field"><span>保管员</span><input required v-model.trim="custodian"></label>
        <label class="field"><span>格数</span><input type="number" min="1" required v-model.number="slots"></label>
      </div>
      <label class="field"><span>备注</span><textarea v-model.trim="notes" rows="3"/></label>
    </div>
  </Modal>
</template>
