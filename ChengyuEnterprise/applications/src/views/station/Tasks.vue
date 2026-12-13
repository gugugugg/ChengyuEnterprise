<script setup lang="ts">
import { ref } from 'vue'
import { CalendarPlus,Plus,RefreshCw } from 'lucide-vue-next'
import { workstation } from '@/core/station'
import { setupWork,jobStore,workQuery,jobStates,phases,followJob,type Overview,type Job } from '@/core/work'
import { useRead,useList } from '@/core/lists'
import { useJump } from '@/core/params'
import { stamp,numeric } from '@/core/format'
import RecordSet from '@/shared/RecordSet.vue'
import StateTag from '@/shared/StateTag.vue'
import SearchInput from '@/shared/SearchInput.vue'
import DocRef from '@/shared/DocRef.vue'
import AsyncState from '@/shared/AsyncState.vue'
import JobForm from './JobForm.vue'
import JobPanel from './JobPanel.vue'
import JobReview from './JobReview.vue'
import JobDocument from './JobDocument.vue'
import WorkInbox from './WorkInbox.vue'
import WorkDocuments from './WorkDocuments.vue'
import WorkSchedules from './WorkSchedules.vue'
import WorkLanes from './WorkLanes.vue'
import WorkBatches from './WorkBatches.vue'

const {read}=useJump()
const tab=ref(read('tab','jobs'))
const tabs:Record<string,string>={jobs:'任务单',inbox:'复核与通知',file:'报表柜',plans:'周期计划',batch:'作业批次',lanes:'派工通道'}
const current=ref(read('id'))
const review=ref('')
const attachment=ref('')
const creating=ref('')
const state=ref('')
const lane=ref('')
const type=ref('')
const day=ref('')
const sequence=ref(0)
const {catalog,types,lanes,board,laneName}=setupWork({
  job:id=>{current.value=id},
  review:id=>{review.value=id},
  document:id=>{attachment.value=id},
  refresh:reload,
})
const overview=useRead<Overview>('work/overview',workQuery)
const tasks=useList<Job>('tasks',()=>({
  ...workQuery(),status:state.value,lane:lane.value,kind:type.value,date:day.value,
}),{enabled:()=>tab.value==='jobs'})
function reload() {
  overview.refresh()
  board.refresh()
  if(tab.value==='jobs') tasks.refresh()
  else sequence.value++
}
function submitted(mode:string) {
  creating.value=''
  tab.value=mode==='plan'?'plans':mode==='batch'?'batch':'jobs'
  reload()
}
followJob(()=>{
  tasks.refresh()
  overview.refresh()
},()=>tab.value==='jobs'&&!tasks.loading.value&&tasks.items.value.some(r=>['running','queued'].includes(r.status)))
</script>

<template>
  <main class="work-page">
    <header class="page-heading">
      <div><h1>{{ workstation.role==='warehouse'?'作业任务':'后台任务' }}</h1><p>{{ jobStore.name }}　·　{{ jobStore.zone }}</p></div>
      <div class="actions">
        <button class="btn" @click="reload"><RefreshCw :size="16"/>刷新</button>
        <button class="btn" @click="creating='plan'"><CalendarPlus :size="16"/>新建计划</button>
        <button class="btn-primary" @click="creating='job'"><Plus :size="16"/>新建任务</button>
      </div>
    </header>
    <section class="surface" v-if="overview.data.value">
      <dl class="ribbon">
        <div><dt>今日任务</dt><dd>{{ numeric(overview.data.value.total) }}</dd></div>
        <div><dt>等待派工</dt><dd>{{ numeric(overview.data.value.waiting) }}</dd></div>
        <div><dt>执行中</dt><dd>{{ numeric(overview.data.value.active) }}</dd></div>
        <div><dt>已完成</dt><dd>{{ numeric(overview.data.value.complete) }}</dd></div>
      </dl>
    </section>
    <AsyncState :loading="catalog.loading.value" :error="catalog.error.value" @retry="catalog.refresh()">
      <section class="surface">
        <div class="tabs">
          <button v-for="(name,k) in tabs" :key="k" :aria-pressed="tab===k" @click="tab=k">{{ name }}</button>
        </div>
        <template v-if="tab==='jobs'">
          <div class="tools">
            <SearchInput v-model="tasks.search.value" placeholder="编号、标题、操作人" @submit="tasks.find"/>
            <input type="date" aria-label="创建日期" v-model="day">
            <select aria-label="任务类型" v-model="type"><option value="">全部类型</option>
              <option v-for="t in types" :key="t.kind" :value="t.kind">{{ t.title }}</option>
            </select>
            <select aria-label="通道" v-model="lane"><option value="">全部通道</option>
              <option v-for="l in lanes" :key="l.id" :value="l.id">{{ l.title }}</option>
            </select>
            <select aria-label="状态" v-model="state"><option value="">全部状态</option>
              <option v-for="s in ['queued','running','done','failed','cancelled']" :key="s" :value="s">{{ jobStates[s][0] }}</option>
            </select>
          </div>
          <RecordSet :source="tasks" v-slot="{items}" label="暂无符合条件的任务" hint="新建任务，或按营业日安排周期计划">
            <table class="grid-table">
              <thead><tr><th>任务 / 编号</th><th>通道</th><th>优先级</th><th>执行状态</th><th>完成度</th><th>创建人</th><th>更新时间</th><th></th></tr></thead>
              <tbody><tr v-for="r in items" :key="r.id">
                <td><span class="main-item">{{ r.title }}</span><DocRef :code="r.id" link @open="current=r.id"/></td>
                <td>{{ laneName(r.lane) }}<span class="aux">{{ r.worker }}</span></td>
                <td><span :class="{warning:r.priority>=7}">{{ r.priority }}</span></td>
                <td><StateTag :terms="jobStates" :value="r.step==='review'?'review':r.status"/>
                  <span class="aux" v-if="r.error||r.status==='queued'">{{ r.error||phases[r.step] }}</span></td>
                <td><div class="row-tight"><progress max="100" :value="r.progress"/>{{ r.progress }}%</div></td>
                <td>{{ r.operator }}</td><td class="timestamp">{{ stamp(r.changed_at) }}</td>
                <td><div class="row-buttons">
                  <button v-if="r.step==='review'" class="btn-link" @click="review=r.id">复核</button>
                  <button class="btn-link" @click="current=r.id">详情</button>
                </div></td>
              </tr></tbody>
            </table>
          </RecordSet>
        </template>
        <WorkInbox v-else-if="tab==='inbox'" :key="'inbox'+sequence"/>
        <WorkDocuments v-else-if="tab==='file'" :key="'file'+sequence"/>
        <WorkSchedules v-else-if="tab==='plans'" :key="'plans'+sequence"/>
        <WorkBatches v-else-if="tab==='batch'" :key="'batch'+sequence" @new="creating='batch'"/>
        <WorkLanes v-else :summary="overview.data.value" :key="'lane'+sequence"/>
      </section>
    </AsyncState>
    <JobForm v-if="creating" :mode="creating" @close="creating=''" @submitted="submitted"/>
    <JobPanel v-if="current" :id="current" :key="current" @close="current=''"/>
    <JobReview v-if="review" :task="review" @close="review=''"/>
    <JobDocument v-if="attachment" :id="attachment" @close="attachment=''"/>
  </main>
</template>

<style scoped>
progress { width:63px; accent-color:var(--sea); height:9px }
</style>
