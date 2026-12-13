<script setup lang="ts">
import { ref, shallowRef } from 'vue'
import { issue } from '@/core/district'
import { currency } from '@/core/station'
import { money } from '@/core/format'
import { useAction, notify } from '@/core/notices'
import type { Payroll, WageRow } from '@/core/roster'
import Modal from '@/shared/Modal.vue'
import WageRows from './WageRows.vue'

const props=defineProps<{from:string;to:string}>()
const emit=defineEmits<{close:[];save:[string]}>()
const {reason,working,perform}=useAction()
const start=ref(props.from)
const end=ref(props.to)
const title=ref('')
const role=ref('')
const area=ref('')
const estimate=shallowRef<{employees:number;rows:WageRow[];totals:WageRow}>()
function run(){
  perform(async()=>{
    const profile={from:start.value,to:end.value,role:role.value,area:area.value,title:title.value}
    if(!estimate.value){
      estimate.value=await issue('roster/pay/preview',profile)
      return
    }
    const pay=await issue<Payroll>('roster/pay',profile)
    notify('已制人事费用单',pay.id)
    emit('save',pay.id)
  },true)
}
</script>

<template>
  <Modal title="试算人事费用" :size="estimate?'xl':'md'" :submit="estimate?'按期制单':'开始试算'"
    :disabled="!!estimate&&!estimate.employees" :error="reason" :pending="working" @close="emit('close')" @submit="run">
    <div v-if="!estimate" class="form-grid">
      <label class="field"><span>起日</span><input v-model="start" type="date" required></label>
      <label class="field"><span>止日</span><input v-model="end" type="date" :min="start" required></label>
      <label class="field"><span>岗位</span><input v-model.trim="role" placeholder="如柜台"></label>
      <label class="field"><span>区域</span><input v-model.trim="area" placeholder="如前厅"></label>
      <label class="field span-all"><span>费用名称</span><input v-model.trim="title" placeholder="默认按核算期间命名"></label>
    </div>
    <div v-else class="stack">
      <p>{{start}} 至 {{end}}　{{role||'全部岗位'}}　{{area||'全部区域'}}</p>
      <p>合计 {{estimate.employees}} 人　{{estimate.totals.minutes||0}} 分钟　
        <b>{{money(estimate.totals.total||0,currency,true)}}</b></p>
      <WageRows :items="estimate.rows"/>
    </div>
    <template #leading>
      <button v-if="estimate" class="btn" type="button" @click="estimate=undefined">重选期间</button>
    </template>
  </Modal>
</template>
