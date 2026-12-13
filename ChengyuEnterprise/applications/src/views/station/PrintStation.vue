<script setup lang="ts">
import { reactive,ref } from 'vue'
import { ArrowRight, FileClock, Play } from 'lucide-vue-next'
import { useRead,useList } from '@/core/lists'
import { deviceStates } from '@/core/equipment'
import { type PrintJob,type Roll,type Stub,printSource,printTitles } from '@/core/paperDesk'
import { storeForm,storeQuery } from '@/core/catalog'
import { stamp,numeric,ratio } from '@/core/format'
import { post } from '@/core/rpc'
import { notify,useAction } from '@/core/notices'
import AsyncState from '@/shared/AsyncState.vue'
import StateTag from '@/shared/StateTag.vue'
import Modal from '@/shared/Modal.vue'
import DocRef from '@/shared/DocRef.vue'
import RecordSet from '@/shared/RecordSet.vue'
import PrintDetail from './PrintDetail.vue'
import PaperUsage from './PaperUsage.vue'

const emit=defineEmits<{changed:[]}>()
const {data:roll,error,loading,refresh}=useRead<Roll>('devices/paper',storeQuery)
const replacing=ref(false)
const usage=ref(false)
const supply=reactive({name:'白色80mm',meters:60,reason:'用尽'})
const stubs=ref(false)
const query=ref('')
const mode=ref('')
const state=ref('')
const valid=ref('')
const selected=ref('')
const jobs=useList<PrintJob>('devices/jobs',()=>({
  ...storeQuery(),status:state.value,order_id:query.value.trim(),template:mode.value,
}),{enabled:()=>!stubs.value})
const output=useList<Stub>('devices/stubs',()=>({
  ...storeQuery(),state:valid.value,receipt:query.value.trim(),
}),{enabled:stubs})
const {perform,working,reason}=useAction()
function changed() {
  refresh()
  if(stubs.value) output.refresh()
  else jobs.refresh()
  emit('changed')
}
function changeRoll() {
  perform(async()=>{
    const next=await post<Roll>('devices/paper',{
      ...storeForm(),length_mm:Math.round(supply.meters*1000),name:supply.name,reason:supply.reason,
    })
    replacing.value=false
    notify('纸卷更换完成',next.id)
    changed()
  },true)
}
function run() {
  perform(async()=>{
    const batch=await post<{printed:string[];deferred:number}>('devices/print-queue',storeForm())
    notify('打印队列已处理','已完成 '+batch.printed.length+' 份任务，本批等待 '+batch.deferred+' 份')
    changed()
  })
}
</script>

<template>
  <AsyncState :loading="loading&&!roll" :error="error" inline @retry="refresh">
    <div class="row-between wrap pad" v-if="roll">
      <div class="paper-meter stack-tight">
        <p class="row-between"><strong>{{ roll.name||'未装纸' }}</strong>
          {{ numeric(roll.left_mm/1000) }} / {{ numeric((roll.length_mm||0)/1000) }} 米</p>
        <div class="level"><i :style="{width:ratio(roll.left_mm,roll.length_mm)+'%'}"/></div>
        <small class="subtle" v-if="roll.id">安装于 {{ stamp(roll.installed) }}　·　已用 {{ numeric(roll.consumed) }} mm　·　{{ roll.jobs }} 个任务</small>
      </div>
      <div class="actions">
        <button class="btn" @click="usage=true"><FileClock :size="16"/>耗材交接</button>
        <button class="btn" @click="replacing=true">换纸</button>
        <button class="btn-primary" @click="run" :disabled="working"><Play :size="16"/>继续队列</button>
      </div>
    </div>
  </AsyncState>
  <div class="tools">
    <div class="segments">
      <button :aria-pressed="!stubs" @click="stubs=false">打印任务</button>
      <button :aria-pressed="stubs" @click="stubs=true">出纸存根</button>
    </div>
    <input v-model="query" placeholder="来源单据号" type="search">
    <template v-if="!stubs">
      <select v-model="mode" aria-label="模板"><option value="">全部模板</option>
        <option v-for="(name,k) in printTitles" :key="k" :value="k">{{ name }}</option>
      </select>
      <select v-model="state" aria-label="打印状态"><option value="">全部状态</option>
        <option value="queued">等待打印</option><option value="sent">待取回执</option><option value="printed">已打印</option><option value="cancelled">已取消</option>
      </select>
    </template>
    <select v-else v-model="valid" aria-label="存根状态">
      <option value="">全部存根</option><option value="printed">有效</option><option value="void">已作废</option>
    </select>
  </div>
  <RecordSet v-if="!stubs" :source="jobs" v-slot="{items}" label="暂无打印任务">
    <table class="grid-table">
      <thead><tr><th>任务 / 时间</th><th>来源单据</th><th>模板</th><th>操作人</th><th>状态</th><th class="num">确认 / 份数</th><th></th></tr></thead>
      <tbody><tr v-for="r in items" :key="r.id">
        <td><DocRef :code="r.id" link @open="selected=r.id"/><div class="aux">{{ stamp(r.created_at) }}</div></td>
        <td class="mono">{{ r.order_id }}</td><td>{{ printTitles[r.template] }}<div class="aux">{{ printSource[r.source]||r.source }}</div></td>
        <td>{{ r.operator }}</td><td><StateTag :value="r.status" :terms="deviceStates"/><div v-if="r.last_error" class="aux warning">{{ r.last_error }}</div></td>
        <td class="num">{{ r.printed }} / {{ r.copies }}</td>
        <td class="num"><button class="btn-link" @click="selected=r.id">查看<ArrowRight :size="14"/></button></td>
      </tr></tbody>
    </table>
  </RecordSet>
  <RecordSet v-else :source="output" v-slot="{items}" label="暂无出纸存根">
    <table class="grid-table">
      <thead><tr><th>流水号</th><th>出纸时间</th><th>打印任务 / 来源单据</th><th>设备序列号</th><th>联次</th><th class="num">纸长 mm</th><th>状态</th><th></th></tr></thead>
      <tbody><tr v-for="r in items" :key="r.seq">
        <td class="mono">{{ r.seq }}</td><td class="timestamp">{{ stamp(r.at_time) }}</td>
        <td><DocRef :code="r.print_id" link @open="selected=r.print_id"/><div class="aux mono">{{ r.receipt }}</div></td>
        <td class="mono">{{ r.serial }}</td><td>第 {{ r.copy_index }} 联 {{ r.reprint?'· 补发':'' }}</td>
        <td class="num">{{ r.length_mm }}</td><td><StateTag :value="r.state" :terms="deviceStates"/></td>
        <td><button class="btn-link" @click="selected=r.print_id">存根明细</button></td>
      </tr></tbody>
    </table>
  </RecordSet>
  <PrintDetail v-if="selected" :id="selected" @close="selected=''" @changed="changed"/>
  <PaperUsage v-if="usage" @close="usage=false"/>
  <Modal v-if="replacing" title="更换纸卷" size="sm" submit="已装入新卷" :pending="working" :error="reason" @submit="changeRoll" @close="replacing=false">
    <div class="stack">
      <label class="field">纸卷规格<input v-model.trim="supply.name" required></label>
      <label class="field">长度（米）<input v-model.number="supply.meters" required type="number" step="0.001" min="0.001"></label>
      <label class="field">更换原因<input v-model.trim="supply.reason" required></label>
    </div>
  </Modal>
</template>

<style scoped>
.paper-meter { width:min(100%,355px) }
.level { height:7px; background:var(--line); border-radius:5px }
.level i { display:block; height:100%; background:var(--sea); border-radius:inherit }
</style>
