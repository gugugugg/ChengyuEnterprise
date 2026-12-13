<script setup lang="ts">
import { ref } from 'vue'
import { Play, Settings2 } from 'lucide-vue-next'
import { useWork,workPost,workQuery,phases,laneModes,type JobLane,type Overview } from '@/core/work'
import { doc } from '@/core/rpc'
import { useRead } from '@/core/lists'
import { notify,useAction } from '@/core/notices'
import { storeName } from '@/core/station'
import { numeric,stamp } from '@/core/format'
import AsyncState from '@/shared/AsyncState.vue'
import Modal from '@/shared/Modal.vue'
import DocRef from '@/shared/DocRef.vue'

interface RunBoard extends JobLane {
  waiting:{id:string;title:string;store_id:string;priority:number;priority_now:number;queued_seconds:number;parents:{title:string}[];due_at?:string;is_due:boolean}[]
  running:{id:string;title:string;step:string;worker:string;progress:number;store_id:string}[]
}
defineProps<{summary?:Overview}>()
const {lanes,job,refresh:reload}=useWork()
const current=ref('')
const form=ref<JobLane>()
const mode=ref('')
const capacity=ref(1)
const release=ref<JobLane>()
const count=ref(1)
const {data,loading,error,refresh}=useRead<RunBoard>(()=>doc('work/lanes',current.value),workQuery,()=>!!current.value)
const {working,reason,perform}=useAction()
function edit(l:JobLane) {
  form.value=l
  mode.value=l.mode
  capacity.value=l.capacity
  reason.value=''
}
function assign(l:JobLane) {
  release.value=l
  count.value=1
  reason.value=''
}
function apply() {
  perform(async()=>{
    if(form.value) {
      const row=await workPost<JobLane>(doc('work/lanes',form.value.id,'mode'),{mode:mode.value,capacity:capacity.value})
      form.value=undefined
      notify('通道已更新',row.title+'　'+laneModes[row.mode])
    } else if(release.value) {
      const row=await workPost<JobLane>(doc('work/lanes',release.value.id,'release'),{count:count.value})
      release.value=undefined
      notify('派工已提交',row.title)
    }
    reload()
  },true)
}
function reorder() {
  perform(async()=>{
    const result=await workPost<{selected:number}>(doc('work/lanes',current.value,'refresh'))
    notify('已重新检查 '+result.selected+' 项前置任务')
    refresh()
  })
}
</script>

<template>
  <div class="pad stack-wide">
    <p class="subtle">派工通道供各店共享。暂停后停止领取新任务，已领取的任务仍由原作业机处理。</p>
    <div class="grid-wrap line">
      <table class="grid-table">
        <thead><tr><th>通道</th><th>模式</th><th>作业机</th><th class="num">排队</th><th class="num">执行</th><th>最近领取</th><th></th></tr></thead>
        <tbody><tr v-for="l in lanes" :key="l.id">
          <td><button class="btn-link" @click="current=l.id">{{ l.title }}</button></td>
          <td><span class="tag" :class="{green:l.mode==='auto',orange:l.mode==='manual'}">{{ laneModes[l.mode] }}</span></td>
          <td>{{ l.capacity }} / {{ l.slots.length }}</td><td class="num">{{ numeric(l.counts.queued||0) }}</td>
          <td class="num">{{ numeric(l.counts.running||0) }}</td><td>{{ stamp(l.last_work) }}</td>
          <td><div class="row-buttons">
            <button class="btn-link" @click="edit(l)"><Settings2 :size="15"/>设置</button>
            <button class="btn-link" :disabled="l.mode==='pause'" @click="assign(l)"><Play :size="14"/>{{ l.mode==='auto'?'唤醒':'派工' }}</button>
          </div></td>
        </tr></tbody>
      </table>
    </div>
    <template v-if="summary?.attempts.length">
      <h3>本店今日执行记录</h3>
      <div class="grid-wrap line">
        <table class="grid-table">
          <thead><tr><th>作业机</th><th class="num">累计次数</th><th class="num">累计用时 ms</th><th class="num">最长用时 ms</th><th class="num">未通过</th></tr></thead>
          <tbody><tr v-for="r in summary.attempts" :key="r.agent">
            <td class="mono">{{ r.agent }}</td><td class="num">{{ numeric(r.n) }}</td><td class="num">{{ numeric(r.duration) }}</td>
            <td class="num">{{ numeric(r.longest) }}</td><td class="num">{{ numeric(r.rejected) }}</td>
          </tr></tbody>
        </table>
      </div>
    </template>
  </div>
  <Modal v-if="form" title="通道设置" :subtitle="form.title" size="sm" submit="保存设置"
    :pending="working" :error="reason" @submit="apply" @close="form=undefined">
    <div class="stack">
      <label class="field">派工模式<select v-model="mode" aria-label="派工模式">
        <option v-for="(v,k) in laneModes" :key="k" :value="k">{{ v }}</option>
      </select></label>
      <label class="field">同时启用台数<input type="number" min="1" :max="form.slots.length" v-model.number="capacity" required></label>
      <p class="subtle">当前通道共安装 {{ form.slots.length }} 台作业机。</p>
    </div>
  </Modal>
  <Modal v-if="release" :title="release.mode==='manual'?'手动派工':'唤醒通道'" :subtitle="release.title" size="sm" submit="确认"
    :pending="working" :error="reason" @submit="apply" @close="release=undefined">
    <div class="stack">
      <label v-if="release.mode==='manual'" class="field">本次派发任务数<input type="number" min="1" v-model.number="count" required></label>
      <p v-else>通知作业机检查当前队列。</p>
      <p class="subtle">待领取 {{ release.counts.queued||0 }} 项，执行中 {{ release.counts.running||0 }} 项。</p>
    </div>
  </Modal>
  <Modal v-if="current" :title="data?.title||'通道详情'" subtitle="所有门店" size="lg" @close="current=''">
    <AsyncState :loading="loading&&!data" :error="error" @retry="refresh">
      <div v-if="data" class="stack-wide">
        <div v-for="slot in data.slots" :key="slot.station" class="row-between wrap">
          <span class="mono">{{ slot.station }}</span><span>{{ phases[slot.activity]||slot.activity }}</span>
          <DocRef v-if="slot.task" :code="slot.task" link @open="job(slot.task!)"/>
          <span>完成 {{ slot.completed }}　失败 {{ slot.failed }}</span>
        </div>
        <div class="row-between">
          <h3>等待派工　{{ data.waiting.length }}</h3>
          <button class="btn-link" @click="reorder" :disabled="working">重查前置</button>
        </div>
        <div class="grid-wrap line" v-if="data.waiting.length">
          <table class="grid-table">
            <thead><tr><th>任务</th><th>门店</th><th>原始 / 当前优先级</th><th class="num">已等候（秒）</th><th>限制</th></tr></thead>
            <tbody><tr v-for="r in data.waiting" :key="r.id">
              <td>{{ r.title }}<div><DocRef :code="r.id" link @open="job(r.id)"/></div></td>
              <td>{{ storeName(r.store_id) }}</td><td>{{ r.priority }} / {{ r.priority_now }}</td><td class="num">{{ numeric(r.queued_seconds) }}</td>
              <td>{{ !r.is_due?stamp(r.due_at)+' 后':r.parents.map(p=>p.title).join('、')||'—' }}</td>
            </tr></tbody>
          </table>
        </div>
      </div>
    </AsyncState>
    <template #actions><button class="btn" @click="refresh">刷新通道</button><button class="btn-primary" @click="current=''">完成</button></template>
  </Modal>
</template>
