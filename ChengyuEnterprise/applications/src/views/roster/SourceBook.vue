<script setup lang="ts">
import { reactive, ref } from 'vue'
import { current, issue, read, deliver, type PackageFile } from '@/core/district'
import { notify, useAction } from '@/core/notices'
import { useList, useRead } from '@/core/lists'
import { eventNames, identities, type Mark, type ReaderBook } from '@/core/roster'
import { stamp } from '@/core/format'
import { today } from '@/core/station'
import Modal from '@/shared/Modal.vue'
import AsyncState from '@/shared/AsyncState.vue'
import RecordSet from '@/shared/RecordSet.vue'
import StateTag from '@/shared/StateTag.vue'

const props=defineProps<{code:string}>()
const emit=defineEmits<{close:[];change:[];open:[string];copy:[]}>()
const {working,perform,reason}=useAction()
const path='roster/readers/'+props.code
const {data,error,loading,refresh}=useRead<ReaderBook>(path,current())
const only=ref(false)
const reel=ref('' as string|number)
const query=ref('')
const filters=current(()=>({reel:reel.value,badge:query.value,all:only.value?undefined:1}))
const source=useList<Mark>(path+'/marks',filters,{size:12})
const change=ref(false)
const tab=ref('marks')
const active=ref<HTMLInputElement>()
const entry=reactive({badge:'',event:'in',day:today.value,wall:''})
const labels={marks:'机内记录',pages:'记录卷',copies:'交接记录'}
function sync(){
  refresh()
  source.refresh()
  emit('change')
}
function add(){
  perform(async()=>{
    const {wall,...record}=entry
    const result=await issue<{last:Mark}>(path+'/tap',{...record,wall:wall||undefined})
    notify('已记 '+eventNames[result.last.event],result.last.badge+' · '+result.last.wall.replace('T',' '))
    entry.event=({in:'pause',pause:'resume',resume:'out',out:'in',briefing:'return',return:'out'})[entry.event]||'in'
    active.value?.select()
    tab.value='marks'
    sync()
  },true)
}
function wind(){
  perform(async()=>{
    const next=await issue<ReaderBook>(path+'/reel')
    notify('已换入第 '+next.reel+' 卷')
    change.value=false
    reel.value=''
    sync()
  },true)
}
function output(format:string){
  perform(async()=>{
    const f=await read<PackageFile>(path+'/download',{...filters.value,format})
    deliver(f)
    notify('已抄出 '+f.name)
  },true)
}
</script>

<template>
  <Modal :title="data?.name||code" :subtitle="code+' · 原带留底'" size="xl" :error="change?'':reason" @close="emit('close')">
    <AsyncState :error="error" :loading="loading&&!data" @retry="refresh">
      <div class="stack" v-if="data">
        <div class="actions">
          <h3>{{data.model}} · 第 {{data.reel}} 卷</h3>
          <span>已用 {{data.number}} / {{data.capacity}}</span><span>待抄 {{data.pending}}</span>
          <span class="grow"/>
          <button class="btn" @click="change=true">换卷</button>
          <button class="btn-primary" @click="emit('copy')">交接抄带</button>
        </div>
        <form class="tap" @submit.prevent="add" v-if="data.enabled">
          <label class="field"><span>工牌号</span>
            <input v-model.trim="entry.badge" autofocus maxlength="8" ref="active" required>
          </label>
          <label class="field"><span>按键</span>
            <select v-model="entry.event">
              <option v-for="(name,key) in eventNames" :key="key" :value="key">{{name}}</option>
            </select>
          </label>
          <label class="field"><span>机上日期</span><input v-model="entry.day" type="date" required></label>
          <label class="field"><span>机上时间 · 留空取当前</span><input type="time" step="1" v-model="entry.wall"></label>
          <button class="btn-primary" type="submit" :disabled="working">打卡留底</button>
        </form>
        <nav class="tabs">
          <button v-for="(title,k) in labels" :key="k" @click="tab=k" :aria-pressed="tab===k">{{title}}</button>
        </nav>
        <div class="surface" v-if="tab==='marks'">
          <div class="tools">
            <select v-model="reel" aria-label="卷号">
              <option value="">全部卷</option>
              <option v-for="book in data.books" :key="book.reel" :value="book.reel">第 {{book.reel}} 卷</option>
            </select>
            <input placeholder="工牌号" v-model.trim.lazy="query" size="12" aria-label="查工牌">
            <label class="row-tight"><input v-model="only" type="checkbox">仅待抄</label>
            <span class="grow"/>
            <button class="btn-link" :disabled="!source.total.value" @click="output('kq')">交接盘 KQ</button>
            <button class="btn-link" :disabled="!source.total.value" @click="output('csv')">原带清册</button>
          </div>
          <RecordSet :source="source" label="当前没有打卡记录">
            <template #default="{items}">
              <table class="grid-table small">
                <thead><tr><th>卷号</th><th>流水</th><th>工牌号</th><th>机上时刻</th><th>按键</th><th>抄收</th></tr></thead>
                <tbody><tr v-for="r in items" :key="r.reel+'.'+r.seq">
                  <td>{{r.reel}}</td><td>{{r.seq}}</td><td>{{r.badge}}</td>
                  <td>{{r.wall.replace('T',' ')}}</td><td>{{eventNames[r.event]}}</td>
                  <td><button v-if="r.copy" class="btn-link" @click="emit('open',r.copy)">{{r.copy}}</button>
                    <span v-else class="subtle">待抄</span></td>
                </tr></tbody>
              </table>
            </template>
          </RecordSet>
        </div>
        <div v-if="tab==='pages'" class="grid-wrap surface">
          <table class="grid-table">
            <thead><tr><th>卷号</th><th>起止号</th><th>首笔</th><th>末笔</th><th>已抄 / 实有</th></tr></thead>
            <tbody><tr v-for="r in data.books" :key="r.reel">
              <td>{{r.reel}}</td><td>{{r.first}} – {{r.last}}</td>
              <td>{{stamp(r.opened)}}</td><td>{{stamp(r.finished)}}</td><td>{{r.copied}} / {{r.marks}}</td>
            </tr></tbody>
          </table>
        </div>
        <div v-if="tab==='copies'" class="grid-wrap surface">
          <table class="grid-table">
            <thead><tr><th>交接单</th><th>收带时间</th><th>页数</th><th>抄收笔数</th><th>状态</th></tr></thead>
            <tbody><tr v-for="r in data.copies" :key="r.id">
              <td><button class="btn-link" @click="emit('open',r.id)">{{r.id}}</button></td><td>{{stamp(r.opened)}}</td>
              <td>{{r.pages}}</td><td>{{r.events}}</td><td><StateTag :terms="identities" :value="r.state"/></td>
            </tr></tbody>
          </table>
        </div>
      </div>
    </AsyncState>
  </Modal>
  <Modal v-if="change" title="卡钟换卷" :subtitle="code" submit="确认换卷" :error="reason" :pending="working"
    @submit="wind" @close="change=false">
    从新卷的第 1 号开始打卡，原卷记录随本机交接。
  </Modal>
</template>

<style scoped>
.tap { display:grid;align-items:end;gap:14px;grid-template-columns:repeat(4,1fr) auto;
  background:var(--mist);padding:18px;border-radius:8px }
.tap input,.tap select { width:100%;min-width:0 }
@media(max-width:880px){.tap{grid-template-columns:repeat(2,minmax(0,1fr))}}
</style>
