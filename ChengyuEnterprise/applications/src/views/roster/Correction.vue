<script setup lang="ts">
import { ref } from 'vue'
import { issue } from '@/core/district'
import { notify, useAction } from '@/core/notices'
import { today } from '@/core/station'
import { eventNames, type Clock } from '@/core/roster'
import Modal from '@/shared/Modal.vue'
import People from './People.vue'

const props=defineProps<{row?:Clock}>()
const emit=defineEmits<{close:[];save:[]}>()
const employee=ref(props.row?.staff||'')
const duty=ref(props.row?.duty||'')
const kind=ref(props.row?.event||'in')
const time=ref(props.row?.local||today.value+'T07:00:00')
const cancel=ref(false)
const note=ref('')
const {reason,working,perform}=useAction()
function save(){
  perform(async()=>{
    const path='roster/punches'+(props.row?'/'+props.row.id+'/correct':'')
    const record=await issue<Clock>(path,{
      staff:employee.value,event:kind.value,at:time.value,duty:duty.value||undefined,
      reason:note.value,void:cancel.value,
    })
    notify(cancel.value?'原打卡已作废':'已登记打卡',record.id)
    emit('save')
  },true)
}
</script>

<template>
  <Modal :title="row?'订正打卡':'补录打卡'" :subtitle="row?.id" :error="reason"
    :submit="cancel?'确认作废':'保存记录'" :danger="cancel" :pending="working" @close="emit('close')" @submit="save">
    <div class="form-grid">
      <label v-if="row" class="field-inline span-all"><input type="checkbox" v-model="cancel">作废这笔打卡</label>
      <template v-if="!cancel">
        <label class="field"><span>工号</span><People v-model="employee" :disabled="!!row" required/></label>
        <label class="field"><span>动作</span>
          <select v-model="kind">
            <option v-for="(label,k) in eventNames" :key="k" :value="k">{{label}}</option>
          </select>
        </label>
        <label class="field span-all"><span>门店时间</span><input v-model="time" type="datetime-local" step="1" required></label>
        <label class="field span-all"><span>指定班次</span><input v-model.trim="duty" placeholder="留空匹配当班"></label>
      </template>
      <label class="field span-all"><span>经办原因</span><textarea rows="2" v-model.trim="note" required/></label>
    </div>
  </Modal>
</template>
