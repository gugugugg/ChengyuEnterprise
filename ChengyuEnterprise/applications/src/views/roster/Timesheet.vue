<script setup lang="ts">
import { ref } from 'vue'
import { current, issue } from '@/core/district'
import { useRead } from '@/core/lists'
import { useAction, notify } from '@/core/notices'
import { stamp } from '@/core/format'
import { rosterStates, duration, type Timecard } from '@/core/roster'
import AsyncState from '@/shared/AsyncState.vue'
import StateTag from '@/shared/StateTag.vue'
import Modal from '@/shared/Modal.vue'
import ClockLines from './ClockLines.vue'

const props=defineProps<{id:string}>()
const emit=defineEmits<{change:[];close:[]}>()
const {working,perform,reason}=useAction()
const path='roster/timecards/'+props.id
const {data:card,loading,error,refresh}=useRead<Timecard>(path,current())
const note=ref('')
const dialog=ref('')
const names:Record<string,string>={confirm:'签认工时',return:'退回重制',void:'作废工时单'}
function act(){
  perform(async()=>{
    const kind=dialog.value
    await issue(path+(kind==='confirm'?'/confirm':'/return'),{reason:note.value,void:kind==='void'})
    notify('已办理'+names[kind],props.id)
    dialog.value=''
    refresh()
    emit('change')
  },true)
}
</script>

<template>
  <Modal title="工时单" :subtitle="id" size="lg" @close="emit('close')">
    <AsyncState :loading="loading" :error="error" @retry="refresh">
      <div class="stack" v-if="card">
        <div class="row-tight">
          <h3>{{card.name}} · {{card.staff}}</h3>
          <span>{{card.business_date}}　{{card.duty}}</span>
          <span class="grow"/>
          <StateTag v-if="card.state" :value="card.state" :terms="rosterStates"/>
        </div>
        <div class="form-grid three">
          <p>到岗 {{stamp(card.start)}}</p><p>离岗 {{stamp(card.finish)}}</p>
          <p>计划 {{duration(card.planned)}}</p>
          <p>实到 {{duration(card.actual)}}</p><p>休息 {{duration(card.rest)}}</p>
          <p>调整 {{duration(card.adjustment)}}</p>
          <p>延时 {{duration(card.overtime)}}</p><p>调休 {{duration(card.carry)}}</p>
          <p><strong>计薪 {{duration(card.pay_minutes)}}</strong></p>
        </div>
        <p v-if="card.reason">{{card.reason}}</p>
        <template v-if="card.clock">
          <h3>当前考勤联</h3>
          <p v-if="card.changed">制单时的打卡记录已有变动。当前实到 {{duration(card.clock.actual)}}。</p>
          <ClockLines :rows="card.clock.events" :earlier="card.clock_entries"/>
        </template>
        <p class="subtle" v-if="card.confirmed">签认人 {{card.confirmed_by}}　{{stamp(card.confirmed)}}　{{card.sheet}}</p>
      </div>
    </AsyncState>
    <template #actions>
      <template v-if="card?.duty_id&&!card.sheet&&card.state!=='void'">
        <button class="btn-link" @click="dialog='void'">作废</button>
        <button class="btn" v-if="card.state!=='returned'" @click="dialog='return'">退回重制</button>
      </template>
      <span class="grow"/>
      <button class="btn" @click="emit('close')">关闭工时单</button>
      <button class="btn-primary" v-if="card?.state==='prepared'" @click="dialog='confirm'">签认工时</button>
    </template>
  </Modal>
  <Modal v-if="dialog" :title="names[dialog]" :subtitle="id" :error="reason" :pending="working"
    submit="确认办理" :danger="dialog==='void'" @close="dialog=''" @submit="act">
    <p v-if="dialog==='confirm'">签认 {{card?.name}} 本班计薪 {{duration(card?.pay_minutes||0)}}。</p>
    <label v-else class="field"><span>经办原因</span><input v-model.trim="note" autofocus required></label>
  </Modal>
</template>
