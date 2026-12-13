<script setup lang="ts">
import { ref } from 'vue'
import { RefreshCw } from 'lucide-vue-next'
import { current } from '@/core/district'
import { columns, fieldText, subjects } from '@/core/register'
import { scopes, remedies, actionLabels, conclusions, impacts, type Question, type Report, type Progress, type Remedy } from '@/core/pilots'
import { numeric, stamp } from '@/core/format'
import { currency } from '@/core/station'
import { useList, useRead } from '@/core/lists'
import { useJump } from '@/core/params'
import Modal from '@/shared/Modal.vue'
import AsyncState from '@/shared/AsyncState.vue'
import StateTag from '@/shared/StateTag.vue'
import RecordSet from '@/shared/RecordSet.vue'
import SearchInput from '@/shared/SearchInput.vue'
import SlipData from '@/shared/SlipData.vue'
import Disposal from './Disposal.vue'
import Enquiry from './Enquiry.vue'
import Effects from './Effects.vue'
import Inspect from './Inspect.vue'

const props=defineProps<{id:string;line:number}>()
const emit=defineEmits<{close:[];changed:[]}>()
const jump=useJump()
const key=ref(props.id)
const path=()=>'surveys/'+key.value
const {data:report,error,loading,refresh}=useRead<Report>(path,current())
const tab=ref('rows')
const line=ref(props.line)
const status=ref('')
const impact=ref('')
const selected=ref<number[]>([])
const handle=ref<number[]>([])
const again=ref(false)
const rows=useList<Question>(()=>path()+'/questions',current(()=>({
  resolution:status.value,impact:impact.value,
})),{enabled:()=>tab.value==='rows',size:15})
const acts=useList<Remedy>(()=>path()+'/corrections',current(),{enabled:()=>tab.value==='acts',size:15})
const progress=useRead<Progress>(()=>path()+'/progress',current(),()=>tab.value==='progress')
function latest(){
  refresh()
  if(tab.value==='rows')rows.refresh()
  if(tab.value==='progress')progress.refresh()
  if(tab.value==='acts')acts.refresh()
}
function finished(book?:string){
  handle.value=[]
  selected.value=[]
  line.value=0
  emit('changed')
  if(book)jump.move('/hq/register',{id:book})
  else latest()
}
function revisit(id:string) {
  again.value=false
  key.value=id
  line.value=0
  selected.value=[]
  tab.value='rows'
  status.value=impact.value=rows.search.value=''
  rows.page.value=1
  emit('changed')
  jump.consume('id')
}
function show(code:string) {
  tab.value='rows'
  status.value=impact.value=''
  rows.search.value=code
  rows.find()
}
function brief(row:Question,value:unknown){
  if(row.field==='*')return value?'有资料':'未收录'
  return fieldText(row.field,value,currency.value)
}
function tick(all:boolean) {
  const group=rows.items.value.map(q=>q.position)
  selected.value=all?Array.from(new Set([...selected.value,...group])):selected.value.filter(p=>!group.includes(p))
}
</script>

<template>
  <Modal :title="report?.name||'开门点收'" :subtitle="key" drawer size="xl" @close="emit('close')">
    <template #extra><button class="btn-icon" aria-label="刷新点收单" @click="latest"><RefreshCw :size="16"/></button></template>
    <AsyncState :loading="loading&&!report" :error="error" @retry="refresh">
      <div v-if="report" class="stack">
        <div class="row-between wrap">
          <p>{{report.as_of}}　{{subjects[report.family]}} · {{scopes[report.operation]}}　至流水 {{report.last_release}}</p>
          <button class="btn-link" @click="jump.move('/hq/pilots',{id:report.trial})">{{report.desk}} · 启用安排</button>
        </div>
        <dl class="paper-band dark">
          <div><dt>核对</dt><dd>{{numeric(report.inspected)}}<span>项</span></dd></div>
          <div><dt>受影响</dt><dd>{{numeric(report.inspected-report.agreed)}}<span>项</span></dd></div>
          <div><dt>差异</dt><dd>{{numeric(report.questions)}}<span>行</span></dd></div>
          <div><dt>待办</dt><dd>{{numeric(report.pending)}}<span>行</span></dd></div>
        </dl>
        <nav class="tabs">
          <button :aria-pressed="tab==='rows'" @click="tab='rows'">差异</button>
          <button v-if="report.family==='item'" :aria-pressed="tab==='effects'" @click="tab='effects'">价差测算</button>
          <button :aria-pressed="tab==='acts'" @click="tab='acts'">处理单</button>
          <button :aria-pressed="tab==='progress'" @click="tab='progress'">逐号跟踪</button>
          <button :aria-pressed="tab==='summary'" @click="tab='summary'">点收口径</button>
        </nav>
        <div class="surface" v-if="tab==='rows'">
          <div class="tools">
            <SearchInput v-model="rows.search.value" placeholder="名称或本店编号" @submit="rows.find"/>
            <select v-model="status" aria-label="办理情况"><option value="">全部进度</option>
              <option v-for="([title],k) in remedies" :key="k" :value="k">{{title}}</option>
            </select>
            <select v-model="impact" aria-label="影响范围"><option value="">全部差异</option>
              <option v-for="(title,k) in impacts" :key="k" :value="k">{{title}}</option>
            </select>
            <button class="btn-link" @click="selected=[];impact=status=rows.search.value=''">重置</button>
          </div>
          <RecordSet :source="rows" compact label="本次范围内无待列差异">
            <template #default="{items}">
              <table class="grid-table small">
                <thead><tr>
                  <th><input type="checkbox" aria-label="选择本页" :checked="items.every(q=>selected.includes(q.position))"
                    @change="tick(($event.target as HTMLInputElement).checked)"></th>
                  <th>品项</th><th>栏目</th><th>原档</th><th>新册</th><th>进度</th><th></th>
                </tr></thead>
                <tbody>
                  <tr v-for="q in items" :key="q.position">
                    <td><label class="row-tight"><input type="checkbox" v-model="selected" :value="q.position">{{q.position}}</label></td>
                    <td>{{q.title}}<p class="subtle mono">{{q.local_no}}</p></td>
                    <td>{{q.field==='*'?'整项':columns[q.field]||q.field}}<p><StateTag :value="q.outcome" :terms="conclusions"/></p></td>
                    <td class="cell">{{brief(q,q.source)}}</td><td class="cell">{{brief(q,q.proposal)}}</td>
                    <td><StateTag :value="q.resolution" :terms="remedies"/><p class="subtle">{{q.responsible}}</p></td>
                    <td><button class="btn-link" @click="line=q.position">核对</button></td>
                  </tr>
                </tbody>
              </table>
            </template>
          </RecordSet>
        </div>
        <Effects v-if="tab==='effects'" :path="path()" @show="line=$event"/>
        <div class="surface" v-if="tab==='acts'">
          <RecordSet :source="acts" compact label="还没有处理记录">
            <template #default="{items}">
              <table class="grid-table small">
                <thead><tr><th>处理时间</th><th>行号</th><th>品项</th><th>处理方式</th><th>办理人</th><th>后续单号</th></tr></thead>
                <tbody><tr v-for="a in items" :key="a.id">
                  <td>{{stamp(a.created_at)}}<p class="subtle mono">{{a.id}}</p></td>
                  <td><button class="btn-link" @click="line=a.position">第 {{a.position}} 行</button></td>
                  <td>{{a.title}}<p class="subtle">{{columns[a.field]||a.field}}</p></td>
                  <td>{{actionLabels[a.remedy]}}<p class="subtle cell">{{a.description}}</p></td><td>{{a.operator}}</td>
                  <td><button v-if="a.remedy==='reissue'&&a.reference" class="stub-number"
                    @click="jump.move('/hq/register',{id:a.reference})">{{a.reference}}</button>
                    <span v-else>{{a.reference||'—'}}</span></td>
                </tr></tbody>
              </table>
            </template>
          </RecordSet>
        </div>
        <AsyncState v-if="tab==='progress'" :loading="progress.loading.value" :error="progress.error.value" @retry="progress.refresh">
          <div class="stack" v-if="progress.data.value">
            <div class="row-between">
              <span>当前已领至流水 {{progress.data.value.last_release}}</span>
              <button class="btn-link" @click="jump.move('/hq/editions',{desk:report.desk,family:report.family})">查领用</button>
            </div>
            <SlipData v-if="progress.data.value.releases.length" :data="{releases:progress.data.value.releases}"
              :fields="{releases:'点收后领册',installed:'装订',high_mark:'至流水',entries:'条目'}"/>
            <div class="surface grid-wrap">
              <table class="grid-table">
                <thead><tr><th>编号</th><th>名称</th><th>差异行</th><th>待办</th><th>办理次数</th><th>最近处理</th></tr></thead>
                <tbody><tr v-for="r in progress.data.value.items" :key="r.local_no">
                  <td><button class="stub-number" @click="show(r.local_no)">{{r.local_no}}</button></td>
                  <td>{{r.title}}</td><td>{{r.questions}}</td><td>{{r.open}}</td><td>{{r.actions}}</td><td>{{stamp(r.last_touch)}}</td>
                </tr></tbody>
              </table>
            </div>
          </div>
        </AsyncState>
        <template v-if="tab==='summary'">
          <div class="row-between"><span>{{report.clerk}}　{{stamp(report.created_at)}}</span>
            <span>一致 {{report.agreed}}　变更 {{report.changed}}　缺项 {{report.absent}}　新增 {{report.added}}</span>
          </div>
          <SlipData :fields="columns" :data="report.criteria"/>
          <div v-for="r in report.review" :key="r.resolution+r.impact" class="row-between">
            <div class="row-tight"><StateTag :terms="remedies" :value="r.resolution"/>{{impacts[r.impact]}}</div>
            <button class="btn-link" @click="status=r.resolution;impact=r.impact;rows.search.value='';tab='rows'">
              {{r.subjects}} 项 · {{r.entries}} 行
            </button>
          </div>
        </template>
      </div>
    </AsyncState>
    <template #actions>
      <button class="btn" @click="again=true">再次点收</button>
      <button class="btn-primary" :disabled="!selected.length" @click="handle=selected">办理所选 · {{selected.length}}</button>
    </template>
  </Modal>
  <Inspect v-if="again&&report" :trial="report.trial" :initial="report.family" @close="again=false" @done="revisit"/>
  <Enquiry v-if="line" :path="path()" :line="line" @close="line=0" @resolve="handle=[$event]"/>
  <Disposal v-if="report&&handle.length" :report="report" :positions="handle" @close="handle=[]" @done="finished"/>
</template>

<style scoped>
.cell{max-width:190px;overflow-wrap:anywhere;white-space:normal}
</style>
