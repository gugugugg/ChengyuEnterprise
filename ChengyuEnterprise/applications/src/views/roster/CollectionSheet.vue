<script setup lang="ts">
import { computed, ref } from 'vue'
import { current, read, issue, deliver, type PackageFile } from '@/core/district'
import { useAction, notify } from '@/core/notices'
import { useRead } from '@/core/lists'
import { stamp } from '@/core/format'
import { modes, identities, type Bundle, type TimeEntry, type CrossCheck } from '@/core/roster'
import Modal from '@/shared/Modal.vue'
import AsyncState from '@/shared/AsyncState.vue'
import StateTag from '@/shared/StateTag.vue'
import Entries from './Entries.vue'
import People from './People.vue'

const props=defineProps<{id:string}>()
const emit=defineEmits<{change:[];close:[]}>()
const path='roster/collections/'+props.id
const {loading,error,data:doc,refresh}=useRead<Bundle>(path,current())
const {working,perform,reason}=useAction()
const tab=ref('rows')
const selected=ref<TimeEntry>()
const memo=ref('')
const together=ref(false)
const modal=ref('')
const person=ref('')
const local=ref('')
const task=ref('')
const show=ref('')
const badge=ref('')
const {data:check,error:readError,loading:busy,refresh:repeat}=useRead<CrossCheck>(
  path+'/compare',current(),()=>tab.value==='compare')
const open=computed(()=>doc.value?.state==='draft')
const list=computed(()=>(doc.value?.items||[]).filter(r=>(!show.value||show.value===r.state)&&
  (!badge.value||r.badge.includes(badge.value))))
const tabs={rows:'抄收明细',spools:'设备与留底',compare:'原带核对',log:'经办记录'}
const actions:Record<string,string>={approve:'签入考勤联',return:'退回重抄',identify:'人工认领',rematch:'按工牌重查'}
function ask(kind:string,row?:TimeEntry){
  modal.value=kind
  memo.value=''
  reason.value=''
  selected.value=row
  together.value=false
  person.value=row?.staff||''
  task.value=row?.duty||''
  local.value=row?.local||''
}
function operate(){
  perform(async()=>{
    const kind=modal.value
    const route=['approve','return'].includes(kind)?'review':kind
    const values=kind==='identify'?{
      staff:person.value,line:selected.value?.line,together:together.value,
      local:local.value.length===16?local.value+':00':local.value,duty:task.value,reason:memo.value,
    }:{decision:kind,memo:memo.value}
    const updated=await issue<Bundle>(path+'/'+route,values)
    doc.value=updated
    if(tab.value==='compare')repeat()
    modal.value=''
    notify(actions[kind]+'已办理','签入 '+updated.posted+' 笔，待查 '+updated.unassigned+' 笔')
    emit('change')
  },true)
}
function output(code:string,format:string){
  perform(async()=>{
    const file=await read<PackageFile>(path+'/spools/'+code,{format})
    deliver(file)
    notify('已取回 '+file.name)
  })
}
</script>

<template>
  <Modal :title="doc?.subject||'门岗交接单'" :subtitle="id" size="xl" @close="emit('close')">
    <AsyncState :loading="loading" :error="error" @retry="refresh">
      <div v-if="doc" class="stack">
        <div class="actions">
          <StateTag :value="doc.state" :terms="identities"/>
          <span>{{modes[doc.origin]}}　{{doc.operator}} · {{stamp(doc.opened)}}</span>
          <span class="grow"/>
          <p>原带 {{doc.presented}}　抄到 {{doc.total}}　待查 {{doc.unassigned}}　已有 {{doc.repeats}}　签入 {{doc.posted}}</p>
        </div>
        <nav class="tabs">
          <button v-for="(label,k) in tabs" :key="k" :aria-pressed="tab===k" @click="tab=k">{{label}}</button>
        </nav>
        <template v-if="tab==='rows'">
          <div class="actions">
            <select v-model="show" aria-label="签入进度">
              <option value="">全部状态</option>
              <option v-for="k in ['matched','unknown','manual','posted','repeat']" :key="k" :value="k">{{identities[k][0]}}</option>
            </select>
            <input v-model.trim="badge" placeholder="工牌号" size="12" aria-label="工牌号">
          </div>
          <Entries :items="list" :editable="open" @claim="ask('identify',$event)"/>
        </template>
        <template v-if="tab==='spools'">
          <article v-for="s in doc.spools" :key="s.device" class="stack">
            <div class="row-tight">
              <b>{{s.device}} · {{s.revision===4?'启明':'宁纺'}}</b>
              <span>{{s.pages}} / {{s.scanned}} 页 · {{s.events}} 笔 · 折叠 {{s.repeated}} 笔</span>
              <span class="subtle">{{s.source}}　{{s.bytes}} 字节</span>
              <span class="grow"/>
              <button class="btn-link" @click="output(s.device,'kq')">调出原带</button>
              <button class="btn-link" @click="output(s.device,'csv')">纸带明细</button>
            </div>
            <div class="grid-wrap surface" v-if="s.summary.length">
              <table class="grid-table small">
                <thead><tr><th>页次</th><th>字节</th><th>行数</th><th>首笔</th><th>末笔</th></tr></thead>
                <tbody><tr v-for="p in s.summary" :key="p.page">
                  <td>{{p.page}}</td><td>{{p.bytes}}</td><td>{{p.count}}</td>
                  <td>{{stamp(p.first)}}</td><td>{{stamp(p.last)}}</td>
                </tr></tbody>
              </table>
            </div>
          </article>
        </template>
        <AsyncState v-if="tab==='compare'" :loading="busy" :error="readError" @retry="repeat">
          <div class="stack" v-if="check">
            <p>原带 {{check.total}}　已签相符 {{check.aligned}}　未收 {{check.missing.length}}
              　校时不同 {{check.corrections.length}}　记录不同 {{check.wrong.length}}</p>
            <div class="grid-wrap surface">
              <table class="grid-table">
                <thead><tr><th>机号</th><th>卷 · 流水</th><th>核对</th><th>原带 / 抄收</th><th>当前档案</th></tr></thead>
                <tbody>
                  <tr v-for="r in check.missing" :key="'absent'+r.device+r.token">
                    <td>{{r.device}}</td><td>{{r.token}}</td><td>未收</td><td>{{r.wall}}</td><td>{{r.badge}}</td>
                  </tr>
                  <tr v-for="r in check.corrections" :key="'clock'+r.device+r.token">
                    <td>{{r.device}}</td><td>{{r.token}}</td><td>校时</td><td>{{r.applied}} 秒</td><td>{{r.current}} 秒</td>
                  </tr>
                  <tr v-for="r in check.wrong" :key="'fields'+r.device+r.token">
                    <td>{{r.device}}</td><td>{{r.token}}</td><td>已签记录有变</td>
                    <td>{{r.record}}</td><td>{{r.fields.join('、')}}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>
        </AsyncState>
        <div v-if="tab==='log'" class="grid-wrap surface">
          <table class="grid-table">
            <thead><tr><th>时间</th><th>经办人</th><th>行号</th><th>事项</th></tr></thead>
            <tbody><tr v-for="r in doc.log" :key="r.id">
              <td>{{stamp(r.stamp)}}</td><td>{{r.operator}}</td><td>{{r.line||'—'}}</td><td>{{r.detail}}</td>
            </tr></tbody>
          </table>
        </div>
      </div>
    </AsyncState>
    <template #actions>
      <template v-if="open">
        <button class="btn" @click="ask('rematch')">按工牌重查</button>
        <span class="grow"/>
        <button class="btn" @click="ask('return')">退回重抄</button>
        <button class="btn-primary" @click="ask('approve')">签入考勤联</button>
      </template>
      <template v-else>
        <p>{{doc?.signature}}　{{stamp(doc?.signed)}}</p>
        <span class="grow"/>
        <button class="btn" @click="emit('close')">关闭单据</button>
      </template>
    </template>
  </Modal>
  <Modal v-if="modal" :title="actions[modal]" :subtitle="id" :pending="working" :error="reason" submit="确认办理"
    @close="modal=''" @submit="operate">
    <div class="stack">
      <template v-if="selected">
        <p>工牌 {{selected.badge}}　{{selected.device}} · {{selected.token}}</p>
        <label class="field"><span>认领人</span><People required v-model="person" @change="task=''"/></label>
        <label class="field"><span>本地时间</span>
          <input type="datetime-local" step="1" required v-model="local">
        </label>
        <label class="field"><span>班次单号</span><input v-model.trim="task" placeholder="留空按排班匹配"></label>
        <label class="row-tight"><input type="checkbox" v-model="together">同牌其余待查记录一并认领</label>
      </template>
      <p v-if="modal==='approve'">按校定后的本地时间签入，待签 {{doc?.matched}} 笔，已有 {{doc?.repeats}} 笔。</p>
      <p v-if="modal==='rematch'">按领牌表重新匹配，保留已人工认领的记录。</p>
      <label v-else class="field"><span>经办意见</span><textarea v-model.trim="memo" :required="!!selected" rows="2"/></label>
    </div>
  </Modal>
</template>
