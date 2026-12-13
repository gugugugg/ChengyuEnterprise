<script setup lang="ts">
import { ref, shallowRef, watch } from 'vue'
import { today, currency } from '@/core/station'
import { issue } from '@/core/district'
import { useAction, notify } from '@/core/notices'
import { money } from '@/core/format'
import { position, remarks, type Sample, type Walk } from '@/core/rail'
import Modal from '@/shared/Modal.vue'

const props=defineProps<{panel:string;addresses:number[]}>()
const emit=defineEmits<{close:[];start:[string]}>()
const {perform,working,reason}=useAction()
const purpose=ref('营业巡签')
const notes=ref('')
const machine=ref(true)
const day=ref(today.value)
const preview=shallowRef<Sample>()
const only=ref(true)
watch(day,()=>{preview.value=undefined})
function write(save:boolean){
  perform(async()=>{
    const values={...props,purpose:purpose.value,day:day.value,notes:notes.value,machine:machine.value}
    if(save){
      const sheet=await issue<Walk>('rail/surveys',values)
      notify('巡签单已登记',sheet.id)
      emit('start',sheet.id)
    }else preview.value=await issue<Sample>('rail/surveys/preview',values)
  },true)
}
</script>

<template>
  <Modal title="发起巡签" :subtitle="panel+' · '+(addresses.length?'选中 '+addresses.length+' 个签位':'整排在用签位')"
    size="lg" submit="登记巡签" :pending="working" :error="reason" @close="emit('close')" @submit="write(true)">
    <div class="stack">
      <div class="form-grid">
        <label class="field"><span>巡签主题</span><input v-model.trim="purpose" autofocus required></label>
        <label class="field"><span>营业日</span><input type="date" v-model="day" required></label>
        <label class="field span-all"><span>交代事项</span><input v-model.trim="notes"></label>
        <label class="field-inline"><input type="radio" name="kind" :value="true" v-model="machine">回读当前夹条</label>
        <label class="field-inline"><input type="radio" name="kind" :value="false" v-model="machine">领单后手抄</label>
      </div>
      <template v-if="preview">
        <div class="row-tight">
          <p>当前实显 {{preview.total}} 张　相符 {{preview.matched}}　差异 {{preview.total-preview.matched}}</p>
          <span class="grow"/>
          <label class="row-tight"><input type="checkbox" v-model="only">仅差异</label>
        </div>
        <div class="grid-wrap surface">
          <table class="grid-table small">
            <thead><tr><th>签位</th><th>品名</th><th>应标</th><th>实显</th><th>差异</th></tr></thead>
            <tbody><tr v-for="r in preview.items.filter(i=>!only||i.defects.length)" :key="r.address">
              <td>{{position(r.address)}}</td><td>{{r.expected.title}}</td>
              <td>{{money(r.expected.price,currency)}}</td><td>{{money(r.observed?.price,currency)}}</td>
              <td>{{remarks(r.defects)||'相符'}}</td>
            </tr></tbody>
          </table>
          <p v-if="only&&preview.total===preview.matched" class="tools subtle">未发现差异。</p>
        </div>
      </template>
    </div>
    <template #leading>
      <button type="button" class="btn" :disabled="working" @click="write(false)">预查实显</button>
    </template>
  </Modal>
</template>
