<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { CalendarPlus,RefreshCw,Send as SendIcon,Users } from 'lucide-vue-next'
import { current } from '@/core/district'
import { useRead,useList } from '@/core/lists'
import { useJump } from '@/core/params'
import { shop,storeShort } from '@/core/station'
import { stamp,numeric } from '@/core/format'
import { delivery,address,type Receipt,type Folder,type Summary } from '@/core/workbooks'
import { followJob,jobStates,type Job } from '@/core/work'
import RecordSet from '@/shared/RecordSet.vue'
import StateTag from '@/shared/StateTag.vue'
import AsyncState from '@/shared/AsyncState.vue'
import Envelope from './Envelope.vue'
import Send from './Send.vue'
import Plans from './Plans.vue'
import GroupEditor from './GroupEditor.vue'

const jump=useJump()
const tabs={inbox:'传阅单',summary:'签收汇总',groups:'收件组',plans:'订阅登记'}
const axes:Record<string,string>={
  recipient:'收件人',desk:'岗位',sender:'发件人',subject:'主题',period:'取数期间',schedule:'订阅号',document:'文件',
}
const tab=ref('inbox')
const state=ref('')
const field=ref('recipient')
const value=ref('')
const axis=ref('recipient')
const id=ref(jump.read('id'))
const publication=ref(jump.read('issue'))
const action=ref(publication.value?'send':'')
const edit=ref<Folder>()
const group=ref('')
const last=ref('')
const plans=ref<InstanceType<typeof Plans>>()
const filters=current(()=>({
  state:state.value==='pending'||state.value==='overdue'?'':state.value,
  pending:state.value==='pending'?1:undefined,overdue:state.value==='overdue'?1:undefined,
  [field.value]:value.value,
}))
const inbox=useList<Receipt>('forms/deliveries',filters)
const stats=useRead<{totals:Summary;rows:Summary[];as_of:string}>('forms/delivery-summary',
  current(()=>({...filters.value,group:axis.value})))
const total=computed(()=>stats.data.value?.totals)
const catalog=useRead<{items:Folder[]}>('forms/groups',current())
const groups=computed(()=>catalog.data.value?.items||[])
const job=useRead<Job>(()=>'tasks/'+last.value,current(),()=>!!last.value)
const latest=computed(()=>job.data.value)
const searchable:Record<string,string>={...axes,task:'作业号',issue:'定稿单号'}
delete searchable.period
function reload(){
  inbox.refresh()
  catalog.refresh()
  stats.refresh()
  plans.value?.refresh()
  if(last.value)job.refresh()
}
function filter(key:string,q:string) {
  tab.value='inbox'
  state.value=''
  field.value=key
  value.value=q
}
function groupForm(r?:Folder) {
  edit.value=r
  action.value='edit'
}
function saved() {
  action.value=''
  catalog.refresh()
}
function compose(kind:string,key=''){
  group.value=key
  action.value=kind
}
function dismiss(){
  publication.value=''
  group.value=''
  action.value=''
  jump.consume('issue')
}
function issued(key:string){
  if(action.value==='send'){
    last.value=key
    filter('task',key)
  }else{
    tab.value='plans'
    plans.value?.refresh()
    catalog.refresh()
  }
  dismiss()
}
function progress() {
  inbox.refresh()
  stats.refresh()
}
followJob(()=>job.refresh(),()=>!!last.value&&['queued','running','waiting'].includes(latest.value?.status||'queued'))
watch(()=>latest.value?.status,s=>{if(s==='done')progress()})
</script>

<template>
  <section class="work-page">
    <header class="page-heading">
      <div><h1>报送与传阅</h1><p>{{storeShort(shop)}}　/　签收、退回与周期报送</p></div>
      <div class="actions">
        <button class="btn" @click="reload"><RefreshCw :size="16"/>刷新</button>
        <button class="btn" @click="groupForm()"><Users :size="16"/>登记收件组</button>
        <button class="btn" @click="compose('schedule')"><CalendarPlus :size="16"/>订阅</button>
        <button class="btn-primary" @click="compose('send')"><SendIcon :size="16"/>报送文件</button>
      </div>
    </header>
    <div v-if="latest" class="surface">
      <div class="paper-control">
        <StateTag :value="latest.status" :terms="jobStates"/>
        <b>{{latest.title}}</b><span class="subtle">{{latest.error||stamp(latest.created_at)}}</span>
        <button class="btn-link" @click="jump.move('/hq/tasks',{id:latest.id})">{{latest.id}}</button>
        <span class="grow"/><button class="btn-link" @click="filter('task',latest.id)">查看回单</button>
        <button class="btn-link" @click="last=''">收起</button>
      </div>
    </div>
    <div class="surface">
      <nav class="tabs">
        <button v-for="(name,k) in tabs" :key="k" :aria-pressed="tab===k" @click="tab=k">{{name}}</button>
      </nav>
      <template v-if="tab==='inbox'||tab==='summary'">
        <div class="tools">
          <select v-model="field" aria-label="查询项目" @change="value=''">
            <option v-for="(label,k) in searchable" :key="k" :value="k">{{label}}</option>
          </select>
          <input type="search" v-model.trim="value" :placeholder="'完整'+searchable[field]" aria-label="查询值">
          <select v-model="state" aria-label="签收状态">
            <option value="">所有状态</option>
            <option value="pending">待签回</option><option value="overdue">超期未签</option>
            <option v-for="([name],k) in delivery" :key="k" :value="k">{{name}}</option>
          </select>
          <button v-if="state||value" class="btn-link" @click="state='';value=''">清空条件</button>
          <span class="grow"/>
          <label v-if="tab==='summary'" class="field-inline">汇总到
            <select v-model="axis"><option v-for="(name,k) in axes" :key="k" :value="k">{{name}}</option></select>
          </label>
          <button v-else class="btn-link" @click="jump.move('/hq/books',{view:'issues'})">工作簿定稿单</button>
        </div>
        <dl v-if="total" class="paper-band">
          <div><dt>发送份数</dt><dd>{{total.sent}}</dd></div>
          <div><dt>已取件</dt><dd>{{total.opened}}</dd></div>
          <div><dt>签收</dt><dd>{{total.signed}}</dd></div>
          <div><dt>退回</dt><dd>{{total.returned}}</dd></div>
          <div><dt>待签回</dt><dd>{{total.pending}}<span>超期 {{total.overdue}}</span></dd></div>
        </dl>
      </template>
      <RecordSet v-if="tab==='inbox'" :source="inbox" label="暂无传阅单" hint="报送的文件经后台任务生成后，按收件岗入柜。">
        <template #default="{items}">
          <div class="grid-wrap"><table class="grid-table">
            <thead><tr><th>主题 · 期间</th><th>收件人</th><th>发件人</th><th>签回期限</th>
              <th>状态</th><th>签回时间</th><th/></tr></thead>
            <tbody><tr v-for="r in items" :key="r.id">
              <td><button class="btn-link" @click="id=r.id">{{r.subject}}</button>
                <p class="subtle">{{r.period}} · {{r.format.toUpperCase()}}</p></td>
              <td>{{r.recipient}}<p class="subtle">{{r.desk}}</p></td>
              <td>{{r.sender}}<p class="subtle">{{stamp(r.dispatched)}}</p></td>
              <td>{{stamp(r.due_at)}}<p class="subtle" v-if="r.reminded">已催 {{r.reminded}} 次</p></td>
              <td><StateTag :value="r.state" :terms="delivery"/></td><td>{{stamp(r.closed)}}</td>
              <td><button class="btn-link" @click="id=r.id">{{r.closed?'回单':'办理'}}</button></td>
            </tr></tbody>
          </table></div>
        </template>
      </RecordSet>
      <AsyncState v-else-if="tab==='summary'" :loading="stats.loading.value" :error="stats.error.value"
        :empty="!stats.data.value?.rows.length" @retry="stats.refresh">
        <div class="grid-wrap"><table class="grid-table">
          <thead><tr><th>{{axes[axis]}}</th><th class="num">报送</th><th class="num">取件</th>
            <th class="num">签收</th><th class="num">退回</th><th class="num">待签回</th><th class="num">超期</th>
            <th class="num">签回耗时（分）</th></tr></thead>
          <tbody><tr v-for="r in stats.data.value?.rows" :key="r.name">
            <td><button v-if="r.name&&searchable[axis]" class="btn-link" @click="filter(axis,r.name)">{{r.name}}</button>
              <span v-else>{{r.name||'未指定'}}</span></td>
            <td class="num">{{r.sent}}</td><td class="num">{{r.opened}}</td><td class="num">{{r.signed}}</td>
            <td class="num">{{r.returned}}</td><td class="num">{{r.pending}}</td>
            <td class="num">{{r.overdue}}</td><td class="num">{{numeric(r.avg_minutes)}}</td>
          </tr></tbody>
        </table></div>
      </AsyncState>
      <AsyncState v-else-if="tab==='groups'" :loading="catalog.loading.value" :error="catalog.error.value"
        :empty="!groups.length" label="暂无收件组" @retry="catalog.refresh">
        <div class="grid-wrap"><table class="grid-table">
          <thead><tr><th>收件组</th><th>名单</th><th>登记人</th><th>在送订阅</th><th>操作</th></tr></thead>
          <tbody><tr v-for="r in groups" :key="r.id">
            <td><button class="btn-link" @click="groupForm(r)">{{r.name}} · {{r.size}} 人</button>
              <p class="subtle">{{r.active?r.description:'已停用'}}</p></td>
            <td class="roll">{{r.recipients.map(address).join('、')}}</td>
            <td>{{r.keeper}}<p class="subtle">{{stamp(r.changed)}}</p></td><td>{{r.schedules}}</td>
            <td><div class="actions">
              <button class="btn-link" @click="groupForm(r)">维护</button>
              <button v-if="r.active" class="btn-link" @click="compose('schedule',r.id)">订阅</button>
              <button v-if="r.active" class="btn-link" @click="compose('send',r.id)">报送</button>
            </div></td>
          </tr></tbody>
        </table></div>
      </AsyncState>
      <Plans v-else ref="plans" @locate="filter('schedule',$event)" @changed="catalog.refresh"/>
    </div>
    <GroupEditor v-if="action==='edit'" :folder="edit" @saved="saved" @close="action=''"/>
    <Send v-if="action==='send'||action==='schedule'" :publication :groups :group
      :scheduled="action==='schedule'" @close="dismiss" @issued="issued"/>
    <Envelope v-if="id" :key="id" :id @close="id=''" @open="id=$event" @changed="progress"/>
  </section>
</template>

<style scoped>
.roll { max-width: 32em; white-space: normal; line-height: 1.8 }
</style>
