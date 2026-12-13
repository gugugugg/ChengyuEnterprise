<script setup lang="ts">
import { computed,reactive,ref,watch } from 'vue'
import { amountStep,money,qty,stamp,toMinor } from '@/core/format'
import { change,type Visit,type Fee } from '@/core/receiving'
import { depotCurrency as unit } from '@/core/station'
import { useAction,notify } from '@/core/notices'
import Modal from '@/shared/Modal.vue'
import FeeSummary from './FeeSummary.vue'

const props=defineProps<{visit:Visit}>()
const emit=defineEmits<{saved:[];close:[]}>()
const {perform,working,reason}=useAction()
const at=ref('')
const data=reactive({entry:'0',per_case:'0',cooling:'0',included:30,step:15,per_step:'0'})
const terms=computed(()=>({
  entry:toMinor(data.entry,unit.value),per_case:toMinor(data.per_case,unit.value),
  cooling:toMinor(data.cooling,unit.value),per_step:toMinor(data.per_step,unit.value),
  included:data.included,step:data.step,
}))
const fee=ref<Fee>()
const actual=computed(()=>props.visit.lines.reduce((s,r)=>s+(r.accepted_milli||0)+(r.rejected_milli||0),0))
function submit(){
  perform(async()=>{
    if(!fee.value){
      fee.value=await change<Fee>(props.visit.id,'costs',terms.value)
      return
    }
    const r=await change<Visit&{settlement:Fee}>(props.visit.id,'depart',{at:at.value,charges:terms.value})
    notify('离场已登记',r.charges.length?r.charges[0].id+'　'+money(r.settlement.total,unit.value,true):'本次无费用')
    emit('saved')
  },true)
}
watch(terms,()=>{fee.value=undefined})
</script>

<template>
  <Modal title="出场与承运联" :subtitle="visit.carrier+'　'+visit.plate+'　'+unit" size="lg"
    :pending="working" :error="reason" :submit="fee?'确认离场':'计算费用'" @submit="submit" @close="emit('close')">
    <div class="stack">
      <div class="actions">
        入场 {{stamp(visit.gate_in)}}　验收 {{stamp(visit.work_finish)}}
        <span class="grow"/>预约 {{qty(visit.pieces)}}　实卸 {{qty(actual)}}
      </div>
      <div class="form-grid three">
        <label class="field"><span>入场费</span><input type="number" :step="amountStep(unit)" v-model="data.entry"></label>
        <label class="field"><span>装卸单价（每箱）</span><input type="number" :step="amountStep(unit)" v-model="data.per_case"></label>
        <label class="field"><span>低温作业费</span><input type="number" :step="amountStep(unit)" v-model="data.cooling"></label>
        <label class="field"><span>免费等候（分钟）</span><input type="number" v-model.number="data.included" required></label>
        <label class="field"><span>计时单位（分钟）</span><input type="number" v-model.number="data.step" required></label>
        <label class="field"><span>每单位等候费</span><input type="number" :step="amountStep(unit)" v-model="data.per_step"></label>
      </div>
      <FeeSummary v-if="fee" :fee :unit/>
      <label class="field"><span>离场时刻</span><input type="time" v-model="at">
        <small>留空使用当前时刻。结算后按承运方和离场日期对账。</small>
      </label>
    </div>
  </Modal>
</template>
