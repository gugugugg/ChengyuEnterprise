<script setup lang="ts">
import { ref } from 'vue'
import { issue } from '@/core/district'
import { today } from '@/core/station'
import { useAction, notify } from '@/core/notices'
import { actionLabels, type Report } from '@/core/pilots'
import Modal from '@/shared/Modal.vue'

const props=defineProps<{report:Report;positions:number[]}>()
const emit=defineEmits<{close:[];done:[key?:string]}>()
const action=ref('assigned')
const owner=ref('')
const effective=ref(today.value)
const memo=ref('')
const {reason,working,perform}=useAction()
function save(){
  perform(async()=>{
    const data=await issue<Report&{references:string[]}>('surveys/'+props.report.id+'/remedy',{
      positions:props.positions,action:action.value,responsible:action.value==='assigned'?owner.value:undefined,
      effective:action.value==='price'?effective.value:undefined,memo:memo.value,
    })
    notify(actionLabels[action.value]+' · '+props.positions.length+' 行',data.references.join('、')||memo.value)
    emit('done',action.value==='reissue'?data.references[0]:undefined)
  },true)
}
</script>

<template>
  <Modal title="办理差异" :subtitle="report.name+' · '+positions.length+' 行'" submit="登记处理" :error="reason"
    :pending="working" @close="emit('close')" @submit="save">
    <div class="stack">
      <p class="gloss">点收单 {{report.id}}　第 {{positions.join('、')}} 行</p>
      <label class="field"><span>办理方式</span>
        <select v-model="action">
          <template v-for="(name,key) in actionLabels" :key="key">
            <option v-if="key!=='price'||report.family==='item'" :value="key">{{name}}</option>
          </template>
        </select>
      </label>
      <label v-if="action==='assigned'" class="field"><span>转交给</span><input v-model.trim="owner" required></label>
      <template v-if="action==='price'">
        <p class="gloss">按点收单所列新册售价办理改价，请选取售价行。</p>
        <label class="field"><span>生效日</span><input v-model="effective" required type="date"></label>
      </template>
      <p v-if="action==='reissue'" class="gloss">按所选编号重新从门店主档抽取资料，创建补交簿，交由中心复核。</p>
      <p v-if="action==='exclude'" class="gloss">在本次启用安排中排除相应编号，仍按原柜资料营业。</p>
      <label class="field"><span>处理意见</span><textarea rows="3" required v-model.trim="memo"></textarea></label>
    </div>
  </Modal>
</template>
