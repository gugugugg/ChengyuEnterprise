<script setup lang="ts">
import { computed, reactive, ref } from 'vue'
import { useAction, notify } from '@/core/notices'
import { countOpen, type Review } from '@/core/proof'
import { books, issue } from '@/core/district'
import { shiftDays } from '@/core/format'
import { operator, today } from '@/core/station'
import Modal from '@/shared/Modal.vue'

const props=defineProps<{ record:Review }>()
const emit=defineEmits<{ close:[]; saved:[] }>()
const group=ref('department')
const fields=computed(()=>props.record.sheets.filter(s=>countOpen(s)>0))
const tables=ref(fields.value.map(r=>r.kind))
const defaultAgent=ref(operator.value)
const due=ref(shiftDays(today.value,2))
const handlers=reactive<Record<string,string>>({})
const note=ref('')
const {working,reason,perform}=useAction()
const groups=computed(()=>books.filter(b=>fields.value.some(r=>r.book===b.code)))
function submit() {
  perform(async()=>{
    const result=await issue<{count:number}>('balance/'+props.record.id+'/allocate',{
      group:group.value,due_date:due.value,memo:note.value,responsible:defaultAgent.value,
      tables:tables.value,contacts:Object.fromEntries(Object.entries(handlers).filter(([,name])=>name)),
    })
    notify('已分发 '+result.count+' 张差异单')
    emit('saved')
  },true)
}
</script>

<template>
  <Modal title="分办差异" :subtitle="record.id+' · '+record.summary.unassigned+' 项未交办'"
    :pending="working" :disabled="!tables.length" submit="分发差异单" :error="reason" @close="emit('close')" @submit="submit">
    <div class="stack">
      <div class="form-grid">
        <label class="field span-all">
          <span>开单方式</span>
          <select v-model="group">
            <option value="department">同业务册、同类差异合为一件</option>
            <option value="sheet">每张分表一件</option>
            <option value="reference">按业务册内的原始编号分办</option>
          </select>
        </label>
        <label class="field"><span>默认经办人</span><input v-model.trim="defaultAgent" required></label>
        <label class="field"><span>复核期限</span><input type="date" v-model="due" required></label>
      </div>
      <section v-for="b in groups" :key="b.code" class="surface pad">
        <div class="row-between wrap">
          <strong>{{b.name}}</strong>
          <input :aria-label="b.name+'承办人'" v-model.trim="handlers[b.code]" :placeholder="defaultAgent">
        </div>
        <div class="option-group">
          <label v-for="sheet in fields.filter(s=>s.book===b.code)" :key="sheet.kind" class="option">
            <input type="checkbox" v-model="tables" :value="sheet.kind">{{sheet.heading}}
            <span class="gloss">{{countOpen(sheet)}}</span>
          </label>
        </div>
      </section>
      <p class="gloss">表名旁显示原次有差组数。已办和已分的项目沿用原单。</p>
      <label class="field"><span>处理建议</span><textarea v-model.trim="note" rows="2" /></label>
    </div>
  </Modal>
</template>
