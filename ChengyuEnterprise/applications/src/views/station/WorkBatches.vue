<script setup lang="ts">
import { ref } from 'vue'
import { Plus } from 'lucide-vue-next'
import { useWork,workQuery,workPost,followJob,jobStates,type Job } from '@/core/work'
import { useRead,useList } from '@/core/lists'
import { doc } from '@/core/rpc'
import { stamp } from '@/core/format'
import { notify,useAction } from '@/core/notices'
import Modal from '@/shared/Modal.vue'
import RecordSet from '@/shared/RecordSet.vue'
import AsyncState from '@/shared/AsyncState.vue'
import StateTag from '@/shared/StateTag.vue'
import DocRef from '@/shared/DocRef.vue'

interface Batch {
  id:string
  title:string
  rule:string
  owner:string
  stage:string
  progress:number
  created:string
  finished?:string
  tasks:Job[]
}
defineEmits<{new:[]}>()
const rules:Record<string,string>={sequence:'按顺序执行',all:'全部完成',first:'首个完成'}
const {job,laneName}=useWork()
const stage=ref('')
const current=ref('')
const list=useList<Batch>('work/batches',()=>({...workQuery(),stage:stage.value}))
const {data,loading,error,refresh}=useRead<Batch>(()=>doc('work/batches',current.value),workQuery,()=>!!current.value)
const {perform,working}=useAction()
followJob(()=>{list.refresh();refresh()},()=>!loading.value&&list.items.value.some(r=>['queued','running'].includes(r.stage)))
function retry() {
  perform(async()=>{
    await workPost(doc('work/batches',current.value,'retry'))
    notify('失败任务已重新排队',current.value)
    refresh()
    list.refresh()
  })
}
</script>

<template>
  <div class="tools">
    <select v-model="stage" aria-label="批次状态">
      <option value="">全部批次</option><option v-for="s in ['queued','running','done','partial']" :key="s" :value="s">{{ jobStates[s][0] }}</option>
    </select>
    <span class="grow"/><button class="btn-primary" @click="$emit('new')"><Plus :size="16"/>新建批次</button>
  </div>
  <RecordSet :source="list" v-slot="{items}" label="暂无成批派发的任务">
    <table class="grid-table">
      <thead><tr><th>批次 / 编号</th><th>编排规则</th><th>发起人</th><th>发起时间</th><th>结束时间</th><th>状态</th><th></th></tr></thead>
      <tbody><tr v-for="r in items" :key="r.id">
        <td>{{ r.title }}<div><DocRef :code="r.id" link @open="current=r.id"/></div></td>
        <td>{{ rules[r.rule] }}</td><td>{{ r.owner }}</td><td>{{ stamp(r.created) }}</td><td>{{ stamp(r.finished) }}</td>
        <td><StateTag :value="r.stage" :terms="jobStates"/></td><td><button class="btn-link" @click="current=r.id">进度</button></td>
      </tr></tbody>
    </table>
  </RecordSet>
  <Modal v-if="current" :title="data?.title||'批次进度'" :subtitle="current" size="lg" @close="current=''">
    <AsyncState :loading="loading&&!data" :error="error" @retry="refresh">
      <div class="stack" v-if="data">
        <div class="row-between">
          <span class="weight">{{ rules[data.rule] }}　·　{{ data.tasks.length }} 项</span>
          <span>总体进度 {{ data.progress }}%</span>
        </div>
        <div class="grid-wrap line">
          <table class="grid-table">
            <thead><tr><th>任务</th><th>通道</th><th>进度</th><th>状态</th><th>完成时间</th></tr></thead>
            <tbody><tr v-for="r in data.tasks" :key="r.id">
              <td>{{ r.title }}<div><DocRef :code="r.id" link @open="job(r.id)"/></div></td>
              <td>{{ laneName(r.lane) }}</td><td>{{ r.progress }}%</td>
              <td><StateTag :value="r.status" :terms="jobStates"/><span class="aux" v-if="r.error">{{ r.error }}</span></td>
              <td>{{ stamp(r.finished_at) }}</td>
            </tr></tbody>
          </table>
        </div>
      </div>
    </AsyncState>
    <template #actions>
      <button v-if="data?.tasks.some(r=>r.status==='failed')" class="btn-primary" :disabled="working" @click="retry">重试失败项</button>
      <button class="btn" @click="current=''">关闭</button>
    </template>
  </Modal>
</template>
