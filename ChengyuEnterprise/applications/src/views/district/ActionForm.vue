<script setup lang="ts">
import { computed, ref } from 'vue'
import { FileText, GitMerge } from 'lucide-vue-next'
import { issue, current, books } from '@/core/district'
import { refOf, transition, type CaseFile, type Case, type Evidence } from '@/core/proof'
import { operator, today } from '@/core/station'
import { shiftDays } from '@/core/format'
import { useList } from '@/core/lists'
import { notify, useAction } from '@/core/notices'
import Modal from '@/shared/Modal.vue'
import SearchInput from '@/shared/SearchInput.vue'
import RecordSet from '@/shared/RecordSet.vue'

const props=defineProps<{ mode:string; doc:CaseFile; picked:Evidence[] }>()
const emit=defineEmits<{ close:[]; saved:[item?:string] }>()
const labels:Record<string,string>={
  split:'另开差异单',combine:'合入其他差异单',assign:'转交经办',notes:'添加附件',
  collect:'调阅原单',supply:'补交原件',...transition,
}
const who=ref(props.doc.responsible||operator.value)
const subject=ref(props.mode==='split'?props.doc.title+' · 分办':'')
const note=ref('')
const remedy=ref(props.doc.remedy||'')
const due=ref(props.doc.due_date || shiftDays(today.value,2))
const department=ref(props.doc.department)
const source=ref('')
const selections=ref<string[]>([])
const now=ref(false)
const {reason,working,perform}=useAction()
const register=useList<Case>('settlement-cases',current({series:props.doc.series}),{enabled:props.mode==='combine',size:10})
const disabled=computed(()=>props.mode==='combine'&&!selections.value.length)
const needsHandler=computed(()=>['split','assign'].includes(props.mode))
const needsTitle=computed(()=>['split','notes'].includes(props.mode))
const requiresSelection=computed(()=>['collect','split','supply'].includes(props.mode))
const text=computed(()=>props.mode==='notes'?'附件正文':props.mode==='split'?'经办说明':'办理意见')

function submit() {
  perform(async()=>{
    const name=props.mode
    const moving=!!transition[name]
    const operation=moving?'state':name
    const result=await issue<CaseFile&{additions?:unknown[];manual?:string[]}>('settlement-cases/'+props.doc.id+'/'+operation,{
      state:moving?name:undefined, memo:note.value, recommendation:note.value, remedy:remedy.value,
      due_date:due.value, department:department.value, title:subject.value, content:note.value,
      responsible:who.value, source:source.value, cases:selections.value, deliver:now.value,
      entries:props.picked.length?props.picked.map(refOf):undefined,
    })
    let message=labels[name]+'已登记'
    let details=result.id
    if (name==='supply') {
      message='补交 '+(result.additions?.length||0)+' 项'
      details=result.manual?.length?'另有 '+result.manual.length+' 项合计需查原单':now.value?'已提交投递':'已列入待寄清单'
    }
    notify(message,details)
    emit('saved',name==='split'?result.id:undefined)
  },true)
}
</script>

<template>
  <Modal :title="labels[mode]" :subtitle="doc.id+' · '+doc.title" :size="mode==='combine'?'lg':'md'"
    :submit="labels[mode]" :disabled="disabled" :pending="working" :error="reason"
    @close="emit('close')" @submit="submit">
    <div class="form-grid">
      <div v-if="requiresSelection" class="attention-line span-all">
        <strong>{{picked.length?'所选 '+picked.length+' 项':'全部 '+doc.entries.length+' 项'}}</strong>
        <p v-if="mode==='supply'">按原业务号重新提取，合计类项目请逐项核查来源。</p>
        <p v-else-if="mode==='collect'">按关联的原始页提取门店凭单和区域回执，作为本单附件。</p>
        <p v-else>另行分交选定的凭据，其余项目继续由本单办理。</p>
      </div>
      <section v-if="mode==='combine'" class="span-all surface">
        <div class="tools">
          <SearchInput v-model="register.search.value" placeholder="查找本期其他差异单" @submit="register.find" />
          <span class="grow" /><span class="row-tight accent"><GitMerge :size="15" />已选 {{selections.length}} 单</span>
        </div>
        <RecordSet :source="register" compact>
          <template #default="{items}">
            <table class="grid-table small">
              <thead><tr><th>合并</th><th>单号</th><th>事项</th><th>经办</th><th class="num">组数</th></tr></thead>
              <tbody>
                <tr v-for="row in items.filter(x=>x.id!==doc.id && x.entries>0)" :key="row.id">
                  <td><input :aria-label="'合入'+row.id" type="checkbox" v-model="selections" :value="row.id"></td>
                  <td class="mono">{{row.id}}</td><td>{{row.title}}</td><td>{{row.responsible}}</td>
                  <td class="num">{{row.entries}}</td>
                </tr>
              </tbody>
            </table>
          </template>
        </RecordSet>
      </section>
      <label class="field span-all" v-if="needsTitle">
        <span><FileText :size="15"/>{{mode==='notes'?'附件名':'差异单标题'}}</span>
        <input v-model.trim="subject" required autofocus>
      </label>
      <label class="field span-all" v-if="mode==='notes'">
        <span>来源单据</span><input v-model.trim="source" placeholder="按实际来源填写">
      </label>
      <template v-if="needsHandler">
        <label class="field span-all">
          <span>接办部门</span>
          <select v-model="department"><option v-for="b in books" :key="b.code" :value="b.code">{{b.name}}</option></select>
        </label>
        <label class="field"><span>经办人</span><input v-model.trim="who" required></label>
        <label class="field"><span>复核期限</span><input v-model="due" type="date"></label>
      </template>
      <label class="field span-all" v-if="mode==='answered'||mode==='accepted'||mode==='closed'">
        <span>处理措施</span><input v-model.trim="remedy" placeholder="注明处理方式或关联单据">
      </label>
      <label class="field span-all">
        <span>{{text}}</span>
        <textarea :rows="mode==='notes'?6:3" v-model.trim="note" :required="!['split','collect'].includes(mode)" />
      </label>
      <label class="option span-all" v-if="mode==='supply'">
        <input type="checkbox" v-model="now">补交后装入封袋递送至地区
      </label>
    </div>
  </Modal>
</template>
