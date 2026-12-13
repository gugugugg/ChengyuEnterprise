<script setup lang="ts">
import { reactive } from 'vue'
import { post,doc } from '@/core/rpc'
import { storeForm } from '@/core/catalog'
import { type Profile } from '@/core/club'
import { useAction,notify } from '@/core/notices'
import { shopId,shop,stores,today } from '@/core/station'
import Modal from '@/shared/Modal.vue'

const props=defineProps<{person?:Profile;phone?:string}>()
const emit=defineEmits<{saved:[value:Profile];close:[]}>()
const {working,perform,reason}=useAction()
const src=props.person
const draft=reactive({
  name:src?.name||'',phone:src?.phone||props.phone||'',email:src?.email||'',birthday:src?.birthday||'',
  favorite_store:src?.favorite_store || shopId.value,note:src?.note||'',opt_in:!!src?.opt_in,card_number:'',
})
function save() {
  perform(async()=>{
    const action=src?doc('members',src.id,'edit'):'members'
    const result=await post<Profile>(action,{...storeForm(),...draft,opt_in:Number(draft.opt_in)})
    notify(src?'会员资料已更新':'已登记会员',result.id+' · '+result.name)
    emit('saved',result)
  },true)
}
</script>

<template>
  <Modal
    :title="src?'修改会员资料':'登记新会员'" :subtitle="src?.id||shop.name"
    :submit="src?'保存':'确认登记'" :pending="working" :error="reason" @submit="save" @close="emit('close')"
  >
    <div class="form-grid">
      <label class="field"><span class="required">姓名</span><input v-model.trim="draft.name" required autofocus></label>
      <label class="field"><span class="required">手机号码</span><input v-model.trim="draft.phone" type="tel" required></label>
      <label class="field"><span>生日</span><input v-model="draft.birthday" type="date" :max="today"></label>
      <label class="field">
        <span>常用门店</span>
        <select v-model="draft.favorite_store">
          <option v-for="store in stores" :key="store.id" :value="store.id">{{ store.name }}</option>
        </select>
      </label>
      <label class="field" :class="{'span-all':src}"><span>电子邮箱</span><input v-model.trim="draft.email" type="email"></label>
      <label v-if="!src" class="field">
        <span>实体卡号</span><input v-model.trim="draft.card_number" placeholder="留空签发电子卡">
      </label>
      <label class="field span-all">
        <span>服务备注</span><textarea v-model="draft.note" rows="2" placeholder="记录常用称呼、服务偏好等"/>
      </label>
      <label class="option span-all"><input v-model="draft.opt_in" type="checkbox">会员同意接收优惠与活动通知</label>
    </div>
  </Modal>
</template>
