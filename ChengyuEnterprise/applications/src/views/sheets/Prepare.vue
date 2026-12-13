<script setup lang="ts">
import { computed, ref, shallowRef, watch } from 'vue'
import { issue } from '@/core/district'
import { useAction, notify } from '@/core/notices'
import { exportCopy, formats, type Format, type Source, type Proof, type Values, type Draft } from '@/core/workbooks'
import { operator } from '@/core/station'
import Modal from '@/shared/Modal.vue'
import OfficeNote from '@/shared/OfficeNote.vue'
import PeriodFields from './PeriodFields.vue'
import ProofTable from './ProofTable.vue'

const props=defineProps<{source:Source;title:string;previewOnly?:boolean;initial?:Values;plan?:boolean}>()
const emit=defineEmits<{close:[];saved:[id:string]}>()
const editor=ref(operator.value)
const values=ref<Values>(props.initial||{range:'month'})
const format=ref<Format>('xlsx')
const review=ref(false)
const proof=shallowRef<Proof>()
const {perform,working,reason}=useAction()
const options=computed(()=>({...values.value,editor:editor.value}))
const planning=computed(()=>props.plan||props.source.template==='plan'||props.source.form?.sheets.some(s=>s.source==='performance'))
function compile(){
  perform(async()=>{
    proof.value=await issue<Proof>('forms/preview',{...props.source,values:options.value})
  },true)
}
function save(memo:string) {
  perform(async()=>{
    const r=await issue<Draft>('forms/issues',{...props.source,values:options.value,memo})
    notify('定稿单已交审',r.id)
    emit('saved',r.id)
  },true)
}
watch(options,()=>{proof.value=undefined;reason.value=''})
</script>

<template>
  <Modal size="xl" :title="title" subtitle="本次预览按工作台当前数据取数，交审时编制定稿单并保存底稿。"
    :pending="working" :error="review?'':reason" @close="emit('close')">
    <form class="actions" @submit.prevent="compile">
      <PeriodFields v-model="values" :planning="planning"/>
      <label class="field-inline">落款<input v-model.trim="editor" style="width:9em" required></label>
      <button class="btn-primary" type="submit" :disabled="working">{{working?'编报中…':proof?'重新取数':'生成校样'}}</button>
    </form>
    <div class="proof-zone">
      <ProofTable v-if="proof" :book="proof"/>
      <p v-else class="subtle">选好期间后生成校样，可逐张查阅并输出整本报表。</p>
    </div>
    <template #actions>
      <select v-model="format" aria-label="输出类型" :disabled="!proof">
        <option v-for="(name,k) in formats" :key="k" :value="k">{{name}}</option>
      </select>
      <button class="btn" :disabled="working||!proof" @click="perform(()=>exportCopy(source,format,options),true)">导出</button>
      <span class="grow"/>
      <button class="btn" :disabled="working" @click="emit('close')">关闭</button>
      <button v-if="!previewOnly" class="btn-primary" :disabled="working||!proof" @click="review=true">定稿交审</button>
    </template>
  </Modal>
  <OfficeNote v-if="review" title="定稿交审" :subtitle="title+'　'+proof?.period" prompt="编报说明" confirm="交审"
    :pending="working" :error="reason" @close="review=false" @save="save"/>
</template>

<style scoped>
.proof-zone { margin-top: var(--gap) }
</style>
