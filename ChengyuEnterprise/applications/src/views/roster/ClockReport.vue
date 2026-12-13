<script setup lang="ts">
import { computed, ref } from 'vue'
import { duration, type ClockSheet, type Timecard } from '@/core/roster'
import { current, issue } from '@/core/district'
import { useList } from '@/core/lists'
import { notify, useAction } from '@/core/notices'
import Modal from '@/shared/Modal.vue'
import ClockLines from './ClockLines.vue'

const props=defineProps<{row:ClockSheet;ready:boolean}>()
const emit=defineEmits<{close:[];review:[string]}>()
const {working,perform,reason}=useAction()
const accepted=ref(props.row.overtime)
const carried=ref(0)
const change=ref(0)
const cause=ref('')
const prev=useList<Timecard>('roster/timecards',current({
  duty_id:props.row.duty,from:props.row.day,to:props.row.day,
}))
const candidate=computed(()=>prev.items.value[0])
const approved=computed(()=>candidate.value?.state==='confirmed')
const paid=computed(()=>Math.min(props.row.actual,props.row.planned)+Number(accepted.value)+Number(change.value))
function draft(){
  perform(async()=>{
    const card=await issue<Timecard>('roster/timecards',{
      duty:props.row.duty,adjustment:change.value,carry:carried.value,overtime:accepted.value,reason:cause.value,
    })
    notify('已制工时单',card.id)
    emit('review',card.id)
  },true)
}
</script>

<template>
  <Modal title="复核工时" :subtitle="row.duty" size="lg" :submit="approved||!ready?undefined:'按实到制单'"
    :pending="working" :error="reason" @close="emit('close')" @submit="draft">
    <div class="stack">
      <div class="row-tight">
        <h3>{{row.name}} · {{row.staff}}</h3>
        <span>{{row.day}}</span>
        <span class="grow"/>
        <button type="button" class="btn-link" v-if="candidate" @click="emit('review',candidate.id)">已有工时单 {{candidate.id}}</button>
      </div>
      <p>在店 {{duration(row.on_site)}}　休息 {{duration(row.rest)}}　实到 {{duration(row.actual)}}
        　计划 {{duration(row.planned)}}　延时 {{duration(row.overtime)}}</p>
      <ClockLines :rows="row.events"/>
      <p v-if="row.exceptions.length">{{row.exceptions.map(e=>e.issue).join('、')}}</p>
      <div class="form-grid three" v-if="!approved&&ready">
        <label class="field"><span>核准延时（分）</span>
          <input v-model.number="accepted" type="number" min="0" :max="row.overtime" required>
        </label>
        <label class="field"><span>转调休（分）</span>
          <input v-model.number="carried" type="number" min="0" :max="row.overtime" required>
        </label>
        <label class="field"><span>人工调整（分）</span><input v-model.number="change" type="number" required></label>
        <label class="field span-2"><span>原因</span><input v-model.trim="cause" :required="!!change"></label>
        <label class="field"><span>计薪</span><b>{{duration(paid)}}</b></label>
      </div>
      <p class="subtle" v-if="!ready">班表签发后可据实制单。</p>
    </div>
  </Modal>
</template>
