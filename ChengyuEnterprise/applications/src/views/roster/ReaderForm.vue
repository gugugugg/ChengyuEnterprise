<script setup lang="ts">
import { reactive } from 'vue'
import { issue } from '@/core/district'
import { notify, useAction } from '@/core/notices'
import type { Reader } from '@/core/roster'
import Modal from '@/shared/Modal.vue'

const props=defineProps<{device?:Reader}>()
const emit=defineEmits<{close:[];save:[]}>()
const {reason,working,perform}=useAction()
const old=props.device
const input=reactive({
  code:old?.code||'',name:old?.name||'',revision:old?.revision||4,speed:old?.speed||9600,
  rows_per_page:old?.rows_per_page||16,adjustment:old?.adjustment||0,enabled:old?!!old.enabled:true,
  reel:old?.reel||1,number:old?.number||0,
})
function defaults(){
  const first=input.revision===4
  input.rows_per_page=first?16:32
  input.speed=first?9600:19200
}
function save(){
  perform(async()=>{
    const path='roster/readers'+(old?'/'+old.code+'/settings':'')
    const result=await issue<Reader>(path,input)
    notify('已登记 '+result.name,result.model+' · '+result.code)
    emit('save')
  },true)
}
</script>

<template>
  <Modal :title="old?'卡钟设置':'登记卡钟'" :submit="old?'应用设置':'登记设备'" :pending="working"
    :error="reason" @close="emit('close')" @submit="save">
    <div class="form-grid">
      <label class="field"><span>机号</span>
        <input v-model.trim="input.code" required autofocus maxlength="12" :readonly="!!old" placeholder="门店机身编号">
      </label>
      <label class="field"><span>通道名称</span><input required v-model.trim="input.name" placeholder="如北门"></label>
      <label class="field"><span>卡钟型号</span>
        <select v-model="input.revision" @change="defaults" :disabled="!!old">
          <option :value="4">启明 KQ-4</option><option :value="9">宁纺九型</option>
        </select>
      </label>
      <label class="field"><span>校时秒数</span>
        <input v-model.number="input.adjustment" type="number" required>
      </label>
      <label class="field"><span>每页行数</span>
        <input v-model.number="input.rows_per_page" type="number" required min="1">
      </label>
      <label class="field"><span>波特率</span>
        <select v-model="input.speed">
          <option v-for="n in [2400,4800,9600,19200,38400]" :key="n" :value="n">{{n}}</option>
        </select>
      </label>
      <template v-if="!old">
        <label class="field"><span>现用卷号</span><input type="number" v-model.number="input.reel" min="1" required></label>
        <label class="field"><span>已用流水号</span><input type="number" v-model.number="input.number" min="0" required></label>
      </template>
      <label class="field-inline" v-else><input v-model="input.enabled" type="checkbox">启用此机</label>
      <p class="subtle span-all">原带保留机上时间，交接抄录时再加校时秒数。如卡钟快两分钟，填 -120。</p>
    </div>
  </Modal>
</template>
