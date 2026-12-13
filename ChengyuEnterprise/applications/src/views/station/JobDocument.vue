<script setup lang="ts">
import { computed,ref } from 'vue'
import { Download,GitCompareArrows } from 'lucide-vue-next'
import {
  workQuery,workPost,jobStore,reportValue,downloadReport,type ReportPreview,type JobDocument,type RecordLine,type Cell,
} from '@/core/work'
import { useRead,useList } from '@/core/lists'
import { doc } from '@/core/rpc'
import { numeric,stamp } from '@/core/format'
import { useAction } from '@/core/notices'
import Modal from '@/shared/Modal.vue'
import AsyncState from '@/shared/AsyncState.vue'
import Pager from '@/shared/Pager.vue'
import DocRef from '@/shared/DocRef.vue'

interface Changes {
  added:RecordLine[]
  removed:RecordLine[]
  amended:{position:Cell[];changes:{field:string;from:Cell;to:Cell}[]}[]
}
const props=defineProps<{id:string}>()
defineEmits<{close:[]}>()
const page=ref(1)
const size=ref(20)
const raw=ref(false)
const previous=ref('')
const keys=ref<string[]>([])
const comparing=ref(false)
const result=ref<Changes>()
const {data:file,error,loading,refresh}=useRead<ReportPreview>(()=>doc('work/documents',props.id),()=>({
  ...workQuery(),page:page.value,limit:size.value,
}))
const versions=useList<JobDocument>('work/documents',()=>({
  ...workQuery(),name:file.value?.name,kind:file.value?.kind,
}),{enabled:()=>!!file.value?.name})
const alternatives=computed(()=>versions.items.value.filter(row=>row.id!==props.id))
const {perform,working,reason}=useAction()
const labels=computed<Record<string,string>>(()=>Object.fromEntries(file.value?.headers||[]))
const changes=computed(()=>result.value?.amended.flatMap(line=>line.changes.map(change=>({...change,key:line.position.join(' / ')})))||[])
function present(v:Cell,key:string) {
  if(raw.value) return v==null?'—':String(v)
  return reportValue(v,key,jobStore.value.currency,file.value?.kind)
}
function begin() {
  previous.value=alternatives.value[0].id
  keys.value=[]
  result.value=undefined
  reason.value=''
  comparing.value=true
}
function compare() {
  perform(async()=>{
    result.value=await workPost<Changes>('work/documents/compare',{before:previous.value,after:props.id,keys:keys.value})
  },true)
}
</script>

<template>
  <Modal :title="file?.name||'任务附件'" :subtitle="id" size="xl" @close="$emit('close')">
    <AsyncState :loading="loading" :error="error" @retry="refresh">
      <div class="stack" v-if="file">
        <div class="row-between wrap">
          <div class="stack-tight">
            <span class="weight">第 {{ file.version }} 版　·　{{ numeric(file.rows) }} 行　·　{{ file.format.toUpperCase() }}</span>
            <span class="subtle">{{ file.creator }}　{{ stamp(file.created_at) }}　任务 {{ file.task }}</span>
          </div>
          <div class="segments">
            <button :aria-pressed="!raw" @click="raw=false">业务单位</button>
            <button :aria-pressed="raw" @click="raw=true">文件原值</button>
          </div>
        </div>
        <p class="subtle" v-if="file.note">{{ file.note }}</p>
        <div v-if="file.items.length" class="grid-wrap line">
          <table class="grid-table">
            <thead><tr><th v-for="[k,label] in file.headers" :key="k">{{ label }}</th></tr></thead>
            <tbody><tr v-for="(row,i) in file.items" :key="i">
              <td v-for="[k] in file.headers" :key="k" :class="{num:typeof row[k]==='number'}">{{ present(row[k],k) }}</td>
            </tr></tbody>
          </table>
        </div>
        <p v-else class="subtle">{{ file.rows?'请下载原件查看完整内容。':'该任务未生成数据行。' }}</p>
        <Pager v-if="file.total" v-model="page" v-model:size="size" :total="file.total" @update:size="page=1"/>
        <span class="subtle">下载文件使用原始单位。业务单位预览中的金额按 {{ jobStore.currency }} 显示。</span>
      </div>
    </AsyncState>
    <template #actions>
      <button class="btn" @click="$emit('close')">关闭</button>
      <button v-if="alternatives.length" class="btn" @click="begin"><GitCompareArrows :size="16"/>对比版本</button>
      <button class="btn-primary" :disabled="working||!file" @click="perform(()=>downloadReport(id))"><Download :size="16"/>下载原件</button>
    </template>
    <Modal v-if="comparing&&file" title="对比版本" :subtitle="file.name+' · 当前第 '+file.version+' 版'" size="lg"
      submit="开始对比" :pending="working" :error="reason" :disabled="!previous||!keys.length" @submit="compare" @close="comparing=false">
      <div class="stack">
        <label class="field">参照文件<select v-model="previous" aria-label="参照文件" @change="result=undefined">
          <option v-for="d in alternatives" :key="d.id" :value="d.id">第 {{ d.version }} 版 · {{ stamp(d.created_at) }} · {{ d.id }}</option>
        </select></label>
        <div class="field">按以下字段匹配同一行
          <div class="row-wide wrap">
            <label class="field-inline" v-for="[k,label] in file.headers" :key="k">
              <input type="checkbox" :value="k" v-model="keys" @change="result=undefined">{{ label }}
            </label>
          </div>
        </div>
        <small class="subtle">请选择能唯一识别记录的字段组合，例如凭证号和行号。</small>
        <template v-if="result">
          <div class="row-between"><DocRef :code="previous"/><strong>新增 {{ result.added.length }} 行 · 移除 {{ result.removed.length }} 行 · 变动 {{ result.amended.length }} 行</strong></div>
          <div class="grid-wrap line" v-if="changes.length">
            <table class="grid-table">
              <thead><tr><th>匹配项</th><th>字段</th><th>参照值</th><th>当前值</th></tr></thead>
              <tbody><tr v-for="(r,i) in changes" :key="i">
                <td>{{ r.key }}</td><td>{{ labels[r.field]||r.field }}</td>
                <td>{{ present(r.from,r.field) }}</td><td>{{ present(r.to,r.field) }}</td>
              </tr></tbody>
            </table>
          </div>
          <template v-for="part in [result.added,result.removed]" :key="part===result.added?'add':'drop'">
            <details v-if="part.length">
              <summary>{{ part===result.added?'新增':'移除' }}行</summary>
              <div class="grid-wrap line">
                <table class="grid-table">
                  <thead><tr><th v-for="[k,label] in file.headers" :key="k">{{ label }}</th></tr></thead>
                  <tbody><tr v-for="(line,i) in part" :key="i">
                    <td v-for="[k] in file.headers" :key="k">{{ present(line[k],k) }}</td>
                  </tr></tbody>
                </table>
              </div>
            </details>
          </template>
        </template>
      </div>
    </Modal>
  </Modal>
</template>
