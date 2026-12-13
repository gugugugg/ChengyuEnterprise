<script setup lang="ts">
import { ref, computed } from 'vue'
import { PanelRightOpen, ClipboardPlus, Columns3 } from 'lucide-vue-next'
import { current, display, issue } from '@/core/district'
import { compared, refOf, type Details, type Evidence, type Case } from '@/core/proof'
import { useRead, useList } from '@/core/lists'
import { operator, today } from '@/core/station'
import { numeric, shiftDays } from '@/core/format'
import { useAction, notify } from '@/core/notices'
import AsyncState from '@/shared/AsyncState.vue'
import Modal from '@/shared/Modal.vue'
import SearchInput from '@/shared/SearchInput.vue'
import RecordSet from '@/shared/RecordSet.vue'
import StateTag from '@/shared/StateTag.vue'
import Once from './Once.vue'

const props=defineProps<{ sheet:string; series:string }>()
const emit=defineEmits<{close:[]; open:[code:string]; changed:[]}>()
const address=computed(()=>'balance-sheets/'+props.sheet)
const {data:summary,loading,error,refresh}=useRead<Details>(address,current())
const status=ref('')
const field=ref('')
const free=ref(false)
const selected=ref<Evidence[]>([])
const records=useList<Evidence>(()=>address.value+'/rows',current(()=>({
  situation:status.value,field:field.value,unassigned:free.value||undefined,
})),{size:20})
const {perform,working,reason}=useAction()
const line=ref(0)
const editing=ref(false)
const sheetColumns=ref(false)
const heading=ref('')
const recommendation=ref('')
const owner=ref(operator.value)
const due=ref(shiftDays(today.value,2))
function select(row:Evidence) {
  const i=selected.value.findIndex(x=>x.position===row.position)
  if (i<0) selected.value.push(row)
  else selected.value.splice(i,1)
}
function show(row:Evidence) {
  line.value=row.position
}
function create() {
  heading.value=(summary.value?.heading||'分表')+'差异处理'
  reason.value=''
  editing.value=true
}
function save() {
  perform(async()=>{
    const result=await issue<Case>('balance/'+props.series+'/cases',{
      title:heading.value,responsible:owner.value,due_date:due.value,recommendation:recommendation.value,
      department:summary.value!.book,entries:selected.value.map(refOf),classification:'difference',
    })
    editing.value=false
    selected.value=[]
    notify('已开差异单',result.id)
    await records.refresh()
    emit('changed')
  },true)
}
</script>

<template>
  <Modal :title="summary?.heading||'分表差异'" :subtitle="sheet" size="xl" drawer @close="emit('close')">
    <AsyncState :loading="loading" :error="error" @retry="refresh">
      <div v-if="summary" class="stack">
        <div class="row-between wrap">
          <div>
            <h3>{{summary.basis}}</h3>
            <p class="gloss">{{summary.premises}}　/　{{summary.opposing}}　·　按 {{summary.controls.keys.map(r=>r.label).join('、')}} 核对</p>
          </div>
          <button class="btn" @click="sheetColumns=!sheetColumns">
            <Columns3 :size="16" />{{sheetColumns?'收起栏目':'分栏统计'}}
          </button>
        </div>
        <div v-if="sheetColumns" class="grid-wrap line">
          <table class="grid-table small">
            <thead><tr>
              <th>栏目</th><th class="num">差异</th><th class="num">容许</th>
              <th class="num">净差</th><th class="num">绝对值合计</th><th class="num">最大单差</th>
            </tr></thead>
            <tbody><tr v-for="col in summary.columns" :key="col.key_name">
              <td><button class="btn-link" @click="field=col.key_name">{{col.title}}</button></td>
              <td class="num">{{numeric(col.entries)}}</td><td class="num">{{numeric(col.accepted)}}</td>
              <td class="num">{{display(col.net,col.format,summary.currency)}}</td>
              <td class="num">{{display(col.exposure,col.format,summary.currency)}}</td>
              <td class="num">{{display(col.peak,col.format,summary.currency)}}</td>
            </tr></tbody>
          </table>
        </div>
        <div class="office-submenu">
          <div class="segments">
            <button :aria-pressed="status===''" @click="status=''">全部留存</button>
            <button v-for="part of summary.distribution" :key="part.situation"
              :aria-pressed="part.situation===status" @click="status=part.situation">
              {{compared[part.situation]?.[0]}} {{numeric(part.entries)}}
            </button>
          </div>
        </div>
        <div class="tools compact">
          <SearchInput v-model="records.search.value" placeholder="查询单据号或有差栏目" @submit="records.find" />
          <select v-model="field" aria-label="差异栏目">
            <option value="">全部栏目</option>
            <option v-for="col in summary.columns" :key="col.key_name" :value="col.key_name">{{col.title}}</option>
          </select>
          <label class="option"><input type="checkbox" v-model="free">仅未分办</label>
          <span class="grow" />
          <button class="btn" @click="create" :disabled="!selected.length">
            <ClipboardPlus :size="15"/>转办 {{selected.length||''}}
          </button>
        </div>
        <RecordSet :source="records" label="未找到对应行" hint="编制底稿时选取保留相符行，可在这里抽查。">
          <template #default="{items}">
            <table class="grid-table small">
              <thead><tr>
                <th>转办</th><th>核对项</th><th>结果</th><th class="num">左 / 右</th><th>有差栏目</th><th>差异单</th><th>明细</th>
              </tr></thead>
              <tbody><tr v-for="row in items" :key="row.position">
                <td>
                  <input type="checkbox" :disabled="!!row.case_id||row.situation==='match'"
                    :checked="selected.some(r=>r.position===row.position)" :aria-label="'转办'+row.local_key" @change="select(row)">
                </td>
                <td><button class="stub-number" @click="show(row)">{{row.local_key}}</button></td>
                <td><StateTag :terms="compared" :value="row.situation" /></td>
                <td class="num">{{row.branch_count}} / {{row.center_count}}</td>
                <td class="summary">{{row.summary||'—'}}</td>
                <td><button v-if="row.case_id" class="stub-number" @click="emit('open',row.case_id)">{{row.case_id}}</button></td>
                <td><button class="btn-icon" title="逐栏核对" @click="show(row)"><PanelRightOpen :size="16" /></button></td>
              </tr></tbody>
            </table>
          </template>
        </RecordSet>
      </div>
    </AsyncState>
  </Modal>
  <Once v-if="line" :sheet="sheet" :n="line" :left="summary?.premises" :right="summary?.opposing"
    @close="line=0" @convert="id=>emit('open',id)" />
  <Modal v-if="editing" title="转交差异单" :subtitle="selected.length+' 项'" submit="转办"
    :pending="working" :error="reason" @close="editing=false" @submit="save">
    <div class="form-grid">
      <label class="field span-all"><span>事项</span><input v-model.trim="heading" required></label>
      <label class="field"><span>交办给</span><input v-model.trim="owner" required></label>
      <label class="field"><span>复核期限</span><input v-model="due" type="date"></label>
      <label class="field span-all"><span>处理建议</span><textarea v-model="recommendation" rows="3" /></label>
    </div>
  </Modal>
</template>

<style scoped>
.summary { min-width: 180px; max-width: 330px; color: var(--text) }
</style>
