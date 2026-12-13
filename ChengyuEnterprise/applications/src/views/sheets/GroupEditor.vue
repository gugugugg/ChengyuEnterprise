<script setup lang="ts">
import { ref } from 'vue'
import { issue } from '@/core/district'
import { useAction, notify } from '@/core/notices'
import type { Recipient, Folder } from '@/core/workbooks'
import Modal from '@/shared/Modal.vue'
import Addresses from './Addresses.vue'

const props=defineProps<{folder?:Folder}>()
const emit=defineEmits<{close:[];saved:[]}>()
const name=ref(props.folder?.name||'')
const description=ref(props.folder?.description||'')
const active=ref(props.folder?!!props.folder.active:true)
const rows=ref<Recipient[]>(props.folder?.recipients.map(r=>({...r}))||[{recipient:'',desk:''}])
const {working,perform,reason}=useAction()
function submit() {
  perform(async()=>{
    const r=await issue<Folder>('forms/groups',{
      name:name.value,description:description.value,recipients:rows.value,active:active.value,
    })
    notify('收件组已保存',r.name+'　'+r.recipients.length+' 人')
    emit('saved')
  },true)
}
</script>

<template>
  <Modal :title="folder?'维护收件组':'登记收件组'" subtitle="同名登记沿用原收件组编号，整组替换收件名单。"
    submit="保存" :pending="working" :error="reason" :disabled="!rows.length" @close="emit('close')" @submit="submit">
    <div class="stack">
      <div class="actions">
        <label class="field grow"><span>组名</span>
          <input required v-model.trim="name" :readonly="!!folder" placeholder="例如　门店营运班">
        </label>
        <label class="row-tight"><input type="checkbox" v-model="active">启用</label>
      </div>
      <label class="field"><span>用途</span><input v-model.trim="description"></label>
      <Addresses v-model="rows"/>
    </div>
  </Modal>
</template>
