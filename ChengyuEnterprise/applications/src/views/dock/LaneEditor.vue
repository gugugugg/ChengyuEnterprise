<script setup lang="ts">
import { reactive } from 'vue'
import { postDock,areas,clock,type Slot } from '@/core/receiving'
import { useAction,notify } from '@/core/notices'
import Modal from '@/shared/Modal.vue'

const props=defineProps<{slotData?:Slot}>()
const emit=defineEmits<{saved:[];close:[]}>()
const src=props.slotData
const lane=reactive({
  code:src?.code||'',name:src?.name||'',area:src?.area||'ambient',trailer_max:src?.trailer_max||13000,
  opens:clock(src?.opens??360),closes:clock(src?.closes??1080),cleanup:src?.cleanup??10,lift:!!src?.lift,
  crew:src?.crew||'',status:src?.status||'open',
})
const {working,reason,perform}=useAction()
function save(){
  perform(async()=>{
    await postDock('lanes',lane)
    notify('月台资料已保存',lane.name)
    emit('saved')
  },true)
}
</script>

<template>
  <Modal title="月台资料" :subtitle="lane.code" submit="保存" :error="reason" :pending="working"
    @submit="save" @close="emit('close')">
    <div class="form-grid">
      <label class="field"><span>编号</span><input v-model.trim="lane.code" :readonly="!!src" required></label>
      <label class="field"><span>名称</span><input v-model.trim="lane.name" required></label>
      <label class="field"><span>温层</span><select v-model="lane.area">
        <option v-for="(name,k) in areas" :key="k" :value="k">{{name}}</option>
      </select></label>
      <label class="field"><span>作业班组</span><input v-model.trim="lane.crew"></label>
      <label class="field"><span>开放时刻</span><input v-model="lane.opens" type="time" required></label>
      <label class="field"><span>结束时刻</span><input v-model="lane.closes" type="time" required></label>
      <label class="field"><span>车长上限（毫米）</span><input v-model.number="lane.trailer_max" type="number" required></label>
      <label class="field"><span>清洁间隔（分钟）</span><input v-model.number="lane.cleanup" type="number" required></label>
      <label class="field"><span>排车状态</span><select v-model="lane.status">
        <option value="open">正常</option><option value="closed">暂停</option>
      </select></label>
      <label class="row-tight"><input type="checkbox" v-model="lane.lift">配有升降台</label>
    </div>
  </Modal>
</template>
