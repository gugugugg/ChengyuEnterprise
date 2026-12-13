<script setup lang="ts">
import { ref } from 'vue'
import { change,areas,clock,dockScope,type Slot,type Visit } from '@/core/receiving'
import { useRead } from '@/core/lists'
import { useAction,notify } from '@/core/notices'
import { stamp } from '@/core/format'
import Modal from '@/shared/Modal.vue'

const props=defineProps<{visit:Visit;action:string}>()
const emit=defineEmits<{saved:[];close:[]}>()
const labels:Record<string,string>={arrive:'车辆入场',unload:'开始卸货',appoint:'指定月台'}
const {perform,working,reason}=useAction()
const {data,error}=useRead<Slot[]>('inbound/lanes',dockScope({status:'open'}),()=>props.action==='appoint')
const key=ref(props.visit.bay||'')
const time=ref(props.action==='appoint'?props.visit.arrival||props.visit.from:'')
const plate=ref(props.visit.plate||'')
const driver=ref(props.visit.driver||'')
const waybill=ref(props.visit.waybill||'')
function submit(){
  perform(async()=>{
    const a=props.action
    const r=await change(props.visit.id,a,a==='appoint'?{bay:key.value,start:time.value}:{
      at:time.value,plate:plate.value,driver:driver.value,waybill:waybill.value,
    })
    notify(labels[a],r.plate+'　'+r.bay)
    emit('saved')
  },true)
}
</script>

<template>
  <Modal :title="labels[action]" :subtitle="visit.day+'　'+visit.carrier+'　'+visit.id" :error="error||reason"
    :pending="working" submit="确认" @close="emit('close')" @submit="submit">
    <div class="stack">
      <p>{{areas[visit.area]}} · {{visit.trailer/1000}} 米　{{visit.duration}} 分钟　
        可开始时段 {{visit.from}}–{{visit.to}}</p>
      <template v-if="action==='appoint'">
        <label class="field"><span>选月台</span><select v-model="key" required>
          <option value="">请选择</option>
          <option v-for="r in data" :key="r.code" :value="r.code">
            {{r.name}} · {{areas[r.area]}}　{{clock(r.opens)}}–{{clock(r.closes)}}　限长 {{r.trailer_max/1000}} 米
          </option>
        </select></label>
      </template>
      <template v-if="action==='arrive'">
        <label class="field"><span>车牌</span><input v-model.trim="plate"></label>
        <label class="field"><span>司机</span><input v-model.trim="driver"></label>
        <label class="field"><span>运单</span><input v-model.trim="waybill"></label>
      </template>
      <div v-if="action==='unload'">{{visit.bay}}　{{visit.plate}}　入场 {{stamp(visit.gate_in)}}</div>
      <label class="field"><span>{{action==='arrive'?'入场时刻':'开卸时刻'}}</span>
        <input v-model="time" type="time" :required="action==='appoint'">
        <small v-if="action!=='appoint'">留空按当前时刻登记，补录时按预约日计。</small>
      </label>
    </div>
  </Modal>
</template>
