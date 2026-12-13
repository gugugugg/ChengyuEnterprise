<script setup lang="ts">
import { computed,reactive,ref } from 'vue'
import { BellPlus,RefreshCw } from 'lucide-vue-next'
import { useWork,workQuery,workPost,followJob,jobStates,phases,type JobDetail } from '@/core/work'
import { doc } from '@/core/rpc'
import { useRead } from '@/core/lists'
import { stamp,numeric } from '@/core/format'
import { storeName } from '@/core/station'
import { notify,useAction } from '@/core/notices'
import AsyncState from '@/shared/AsyncState.vue'
import StateTag from '@/shared/StateTag.vue'
import Modal from '@/shared/Modal.vue'
import DocRef from '@/shared/DocRef.vue'

const props=defineProps<{id:string}>()
defineEmits<{close:[]}>()
const work=useWork()
const target=doc('tasks',props.id)
const {data:r,loading,error,refresh}=useRead<JobDetail>(target,workQuery)
const open=computed(()=>r.value&&['queued','running'].includes(r.value.status))
const editing=ref('')
const settings=reactive({lane:'',priority:4,due_at:'',parent:'',policy:'success',reason:'',desk:''})
const modes:Record<string,string>={
  move:'调整派工',retry:'重试任务',depend:'加入前置',detach:'移除前置',cancel:'撤销任务',subscribe:'订阅结果',
}
const {perform,working,reason}=useAction()
const overview=ref('history')
followJob(refresh,()=>!!open.value&&!editing.value&&!loading.value)
function edit(action:string,parent='') {
  const job=r.value!
  settings.lane=job.lane
  settings.priority=job.priority
  settings.due_at=job.due_at?.slice(0,16)||''
  settings.parent=parent
  settings.reason=''
  settings.desk=job.callback||''
  reason.value=''
  editing.value=action
}
function submit() {
  perform(async()=>{
    const operation=editing.value
    await workPost(target+'/'+operation,{
      lane:settings.lane,priority:settings.priority,due_at:settings.due_at||null,
      parent:settings.parent,policy:settings.policy,reason:settings.reason||modes[operation],desk:settings.desk,
    })
    editing.value=''
    notify(modes[operation]+'已登记',props.id)
    refresh()
    work.refresh()
  },true)
}
</script>

<template>
  <Modal title="任务详情" :subtitle="id" size="lg" drawer @close="$emit('close')">
    <template #extra><button class="btn-icon" aria-label="刷新任务" @click="refresh"><RefreshCw :size="16"/></button></template>
    <AsyncState :loading="loading&&!r" :error="error" @retry="refresh">
      <div v-if="r" class="stack-wide">
        <div class="row-between wrap">
          <h2>{{ r.title }}</h2>
          <div class="row-tight"><span>{{ r.progress }}%</span><StateTag :value="r.step==='review'?'review':r.status" :terms="jobStates"/></div>
        </div>
        <p v-if="r.error" class="form-error">{{ r.error }}</p>
        <dl class="detail-grid three">
          <div><dt>门店</dt><dd>{{ storeName(r.store_id) }}</dd></div>
          <div><dt>通道</dt><dd>{{ work.laneName(r.lane) }}</dd></div>
          <div><dt>优先级</dt><dd>{{ r.priority }}</dd></div>
          <div><dt>发起人</dt><dd>{{ r.operator }}</dd></div>
          <div><dt>开工安排</dt><dd>{{ r.due_at?stamp(r.due_at):'即刻排队' }}</dd></div>
          <div><dt>计划或批次</dt><dd>{{ r.schedule||r.batch||'—' }}</dd></div>
          <div><dt>创建时间</dt><dd>{{ stamp(r.created_at) }}</dd></div>
          <div><dt>领取时间</dt><dd>{{ stamp(r.started_at) }}</dd></div>
          <div><dt>完成时间</dt><dd>{{ stamp(r.finished_at) }}</dd></div>
          <div v-if="r.note" class="span-all"><dt>交接备注</dt><dd>{{ r.note }}</dd></div>
        </dl>
        <div class="stack-tight" v-if="r.documents.length">
          <h3>任务附件</h3>
          <div class="row-between wrap" v-for="d in r.documents" :key="d.id">
            <DocRef :code="d.id" link @open="work.document(d.id)"/>
            <span>{{ d.name }} · 第 {{ d.version }} 版</span>
            <span>{{ numeric(d.rows) }} 行</span>
            <button class="btn-link" @click="work.document(d.id)">查看附件</button>
          </div>
        </div>
        <div v-if="r.dependencies.length||r.status==='queued'" class="stack-tight">
          <div class="row-between">
            <h3>前置任务</h3>
            <button v-if="r.status==='queued'" class="btn-link" @click="edit('depend')">加入前置</button>
          </div>
          <p v-if="!r.dependencies.length" class="subtle">未指定前置</p>
          <div v-for="p in r.dependencies" :key="p.id" class="row-between wrap">
            <DocRef :code="p.id" link @open="work.job(p.id)"/><span>{{ p.title }}</span>
            <span>{{ p.policy==='finish'?'结束后':'成功后' }}</span><StateTag :value="p.status" :terms="jobStates"/>
            <button v-if="r.status==='queued'" class="btn-link" @click="edit('detach',p.id)">移除</button>
          </div>
        </div>
        <div class="tabs compact">
          <button :aria-pressed="overview==='history'" @click="overview='history'">进度记录</button>
          <button :aria-pressed="overview==='runs'" @click="overview='runs'">执行批次</button>
          <button :aria-pressed="overview==='payload'" @click="overview='payload'">任务内容</button>
        </div>
        <div class="stack" v-if="overview==='history'">
          <div class="event" v-for="item in [...r.history].reverse()" :key="item.id">
            <time>{{ stamp(item.happened) }}</time>
            <div><strong>{{ phases[item.phase]||item.phase }}</strong><p class="subtle">{{ item.note }}</p></div>
            <span>{{ item.operator }}</span>
          </div>
        </div>
        <div class="stack" v-else-if="overview==='runs'">
          <p class="subtle" v-if="!r.runs.length">尚未开始执行</p>
          <div class="event" v-for="run in r.runs" :key="run.id">
            <time>{{ stamp(run.started) }}</time>
            <div><strong>{{ run.agent }}</strong><p class="subtle">{{ run.id }}　{{ run.consumed==null?'执行中':numeric(run.consumed)+' ms' }}</p></div>
            <StateTag :value="run.state" :terms="jobStates"/>
          </div>
        </div>
        <div v-else class="stack-tight">
          <h3>提交参数</h3>
          <pre>{{ JSON.stringify(r.params,null,2) }}</pre>
          <template v-if="r.result"><h3>执行结果</h3><pre>{{ JSON.stringify(r.result,null,2) }}</pre></template>
        </div>
      </div>
    </AsyncState>
    <template v-if="r" #actions>
      <button v-if="open" class="btn" @click="edit('subscribe')"><BellPlus :size="16"/>订阅结果</button>
      <span class="grow"/>
      <button v-if="open" class="btn" @click="edit('cancel')">撤销任务</button>
      <button v-if="r.status==='queued'" class="btn-primary" @click="edit('move')">调整派工</button>
      <button v-if="r.step==='review'" class="btn-primary" @click="work.review(id)">复核附件</button>
      <button v-if="['failed','cancelled'].includes(r.status)" class="btn-primary" @click="edit('retry')">重试任务</button>
      <button v-if="r.status==='done'" class="btn-primary" @click="$emit('close')">完成</button>
    </template>
    <Modal v-if="editing" :title="modes[editing]" :subtitle="id" :submit="modes[editing]" size="sm" :pending="working"
      :error="reason" :danger="editing==='cancel'" @close="editing=''" @submit="submit">
      <div class="stack">
        <template v-if="editing==='move'||editing==='retry'">
          <label class="field">派工通道<select v-model="settings.lane" aria-label="派工通道">
            <option v-for="l in work.lanes.value" :key="l.id" :value="l.id">{{ l.title }}</option>
          </select></label>
          <label class="field">优先级<input type="number" min="1" max="9" v-model.number="settings.priority" required></label>
          <label v-if="editing==='move'" class="field">最早开工时刻<input type="datetime-local" v-model="settings.due_at"></label>
        </template>
        <template v-if="editing==='depend'||editing==='detach'">
          <label class="field">前置编号<input v-model.trim="settings.parent" :readonly="editing==='detach'" required></label>
          <label v-if="editing==='depend'" class="field">触发条件<select v-model="settings.policy">
            <option value="success">前置成功</option><option value="finish">前置结束</option>
          </select></label>
        </template>
        <label v-if="editing==='subscribe'" class="field">接收岗位<input v-model.trim="settings.desk" required autofocus></label>
        <label v-else-if="editing!=='depend'" class="field">事由<textarea rows="2" v-model.trim="settings.reason" required/></label>
      </div>
    </Modal>
  </Modal>
</template>

<style scoped>
.event { display:grid; grid-template-columns:130px 1fr auto; gap:14px; align-items:start }
time { font-size:13px; color:var(--quiet) }
pre { background:var(--light); padding:12px; font:12px/1.6 var(--font-ref); white-space:pre-wrap; overflow-wrap:anywhere }
@media(max-width:550px){.event {grid-template-columns:1fr auto}time {grid-column:1/-1}}
</style>
