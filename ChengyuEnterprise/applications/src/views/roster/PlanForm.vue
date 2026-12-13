<script setup lang="ts">
import { ref } from 'vue'
import { currency, today } from '@/core/station'
import { current, issue } from '@/core/district'
import { useAction, notify } from '@/core/notices'
import { useRead } from '@/core/lists'
import { shiftDays, amountStep, toMinor } from '@/core/format'
import type { Plan, Pattern } from '@/core/roster'
import Modal from '@/shared/Modal.vue'

const emit=defineEmits<{save:[string];close:[]}>()
const {working,perform,reason}=useAction()
const name=ref('')
const start=ref(today.value)
const end=ref(shiftDays(start.value,6))
const assigned=ref(true)
const target=ref('')
const mode=ref('routine')
const picked=ref<string[]>([])
const {data}=useRead<Pattern[]>('roster/patterns',current())
function create(){
  perform(async()=>{
    const plan=await issue<Plan>('roster/plans',{
      from:start.value,to:end.value,name:name.value,blank:mode.value==='blank',
      patterns:mode.value==='custom'?picked.value:undefined,
      assign:mode.value!=='blank'&&assigned.value,
      target:target.value!==''?toMinor(target.value,currency.value):undefined,
    })
    notify('已建班表',plan.name+' · '+plan.summary.shifts+' 班')
    emit('save',plan.id)
  },true)
}
</script>

<template>
  <Modal title="新建班表" size="lg" submit="生成班表" :disabled="mode==='custom'&&!picked.length" :error="reason" :pending="working" @close="emit('close')" @submit="create">
    <div class="stack">
      <div class="form-grid">
        <label class="field span-all"><span>班表名称</span><input v-model.trim="name" autofocus placeholder="留空使用门店和首日"></label>
        <label class="field"><span>首日</span><input type="date" v-model="start" required></label>
        <label class="field"><span>末日</span><input type="date" v-model="end" :min="start" required></label>
        <label class="field"><span>用工预算 · {{currency}}</span>
          <input type="number" min="0" :step="amountStep(currency)" v-model="target">
        </label>
        <label class="field"><span>排班方式</span>
          <select v-model="mode">
            <option value="routine">日常轮班</option><option value="custom">指定班型</option><option value="blank">空白班表</option>
          </select>
        </label>
      </div>
      <div class="surface grid-wrap" v-if="mode==='custom'">
        <table class="grid-table small">
          <thead><tr><th>班型</th><th>岗位</th><th>时段</th><th>资格</th></tr></thead>
          <tbody><tr v-for="r in data" :key="r.code">
            <td><label class="row-tight"><input type="checkbox" v-model="picked" :value="r.code">{{r.name}}</label></td>
            <td>{{r.role}} · {{r.area}}</td><td>{{r.starts}} – {{r.ends}}</td><td>{{r.skills.join('、')}}</td>
          </tr></tbody>
        </table>
      </div>
      <label v-if="mode!=='blank'" class="row-tight"><input v-model="assigned" type="checkbox">生成后按资格和工时自动排人</label>
    </div>
  </Modal>
</template>
