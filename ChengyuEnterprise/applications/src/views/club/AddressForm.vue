<script setup lang="ts">
import { reactive } from 'vue'
import { doc,post } from '@/core/rpc'
import { storeForm } from '@/core/catalog'
import { useAction,notify } from '@/core/notices'
import type { Address, Profile } from '@/core/club'
import Modal from '@/shared/Modal.vue'

const props=defineProps<{person:Profile;address?:Address}>()
const emit=defineEmits<{saved:[];close:[]}>()
const source=props.address
const {perform,working,reason}=useAction()
const draft=reactive({
  name:source?.name||props.person.name,phone:source?.phone||props.person.phone,
  city:source?.city||'',street:source?.street||'',postcode:source?.postcode||'',
  label:source?.label||'家庭',preferred:source ? !!source.preferred : !props.person.addresses.length,
})
function save() {
  perform(async()=>{
    const path=doc('members',props.person.id,'addresses')
    await post(source?doc(path,source.id):path,{...storeForm(),...draft})
    notify('收货地址已更新')
    emit('saved')
  },true)
}
</script>

<template>
  <Modal
    :title="address?'编辑收货地址':'添加收货地址'" :subtitle="person.id" submit="保存地址"
    :pending="working" :error="reason" @submit="save" @close="emit('close')"
  >
    <div class="form-grid">
      <label class="field"><span class="required">收货人</span><input v-model.trim="draft.name" required></label>
      <label class="field"><span class="required">电话</span><input v-model.trim="draft.phone" type="tel" required></label>
      <label class="field"><span class="required">城市</span><input v-model.trim="draft.city" required autofocus></label>
      <label class="field"><span>邮编</span><input v-model.trim="draft.postcode"></label>
      <label class="field span-all"><span class="required">详细地址</span><textarea v-model.trim="draft.street" required rows="2"/></label>
      <label class="field"><span>地址类型</span><input v-model="draft.label"></label>
      <label class="option"><input v-model="draft.preferred" type="checkbox">设为默认地址</label>
    </div>
  </Modal>
</template>
