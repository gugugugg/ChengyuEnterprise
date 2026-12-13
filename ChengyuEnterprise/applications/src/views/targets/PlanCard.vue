<script setup lang="ts">
import { computed, ref, shallowRef } from 'vue'
import { current, issue, shortName } from '@/core/district'
import { useRead, useList } from '@/core/lists'
import { notify, useAction } from '@/core/notices'
import { percent, stamp, numeric } from '@/core/format'
import { reportNumber } from '@/core/reports'
import { stages, type Daily, type Options, type Plan, type Change } from '@/core/targets'
import AsyncState from '@/shared/AsyncState.vue'
import Modal from '@/shared/Modal.vue'
import StateTag from '@/shared/StateTag.vue'
import OfficeNote from '@/shared/OfficeNote.vue'
import RecordSet from '@/shared/RecordSet.vue'
import Period from './Period.vue'
import Allocation from './Allocation.vue'
import Basis from './Basis.vue'
import ChangeAmount from './ChangeAmount.vue'

const props=defineProps<{id:string;dictionary:Options}>()
const emit=defineEmits<{close:[];saved:[id:string];meet:[id:string];change:[]}>()
const path='targets/'+props.id
const {data:plan,error,loading,refresh}=useRead<Plan>(path,current({limit:1}))
const tab=ref('summary')
const branch=ref('')
const item=ref('')
const day=ref('')
const tabs=computed(()=>[
  ['summary','目标与分配'],['days','每日明细'],['check','核实依据'],
  ...(plan.value?.supersedes?[['delta','修订差异']]:[]),
])
const criteria=current(()=>({branch:branch.value,ref:item.value,day:day.value}))
const lines=useList<Daily>(path,criteria,{enabled:()=>tab.value==='days',size:20})
const diff=useList<Change>(path+'/difference',criteria,{enabled:()=>tab.value==='delta'})
const {working,reason,perform}=useAction()
const process={submit:'提交审批',approve:'批准下达',reject:'退回调整',withdraw:'撤回计划',close:'结清计划'}
const decision=ref<keyof typeof process>()
const change=ref<'edit'|'transfer'|'revise'|'distribute'>()
const selected=shallowRef<Daily>()
function propose(value:keyof typeof process){
  reason.value=''
  decision.value=value
}
function apply(note:string){
  const task=decision.value!
  perform(async()=>{
    await issue(path+'/'+(task==='reject'?'approve':task),{note,approve:task==='approve'})
    notify('已办理'+process[task],props.id)
    decision.value=undefined
    done(props.id)
  },true)
}
function adjust(mode:typeof change.value,r?:Daily){
  selected.value=r
  change.value=mode
}
function done(id:string){
  change.value=undefined
  if(id!==props.id){emit('saved',id);return}
  refresh()
  if(tab.value==='days')lines.refresh()
  if(tab.value==='delta')diff.refresh()
  emit('change')
}
function show(n:number,k:string){
  return reportNumber(n,k,plan.value?.currency)
}
function inspect(name:string){
  branch.value=''
  day.value=''
  item.value=name
  tab.value='days'
}
</script>

<template>
  <Modal size="xl" :title="plan?.name||'营业目标'" :subtitle="id" @close="emit('close')">
    <AsyncState :loading :error @retry="refresh">
      <div v-if="plan" class="stack">
        <div class="actions">
          <StateTag :terms="stages" :value="plan.stage"/>
          <b>第 {{plan.version}} 版</b>　{{plan.starts}} 至 {{plan.ends}} · {{plan.currency}}
          <span class="grow"/>
          <button v-if="plan.supersedes" class="btn-link" @click="emit('saved',plan.supersedes)">查原计划</button>
          <button class="btn btn-small" @click="emit('meet',id)">经营晨会</button>
        </div>
        <nav class="tabs">
          <button v-for="[key,text] in tabs" :key="key" :aria-pressed="tab===key" @click="tab=key">{{text}}</button>
        </nav>
        <template v-if="tab==='summary'">
          <Allocation :plan :dictionary/>
          <div class="grid-wrap">
            <table class="grid-table">
              <thead><tr><th>目标行</th><th>适用门店</th><th>品类</th><th>指标</th><th>分配依据</th><th class="num">计划量</th></tr></thead>
              <tbody><tr v-for="r in plan.terms.items" :key="r.ref">
                <td><button class="btn-link" @click="inspect(r.ref)">{{r.ref}}</button><p class="subtle">{{r.remarks}}</p></td>
                <td>{{r.stores.map(shortName).join('、')}}</td>
                <td>{{r.department||'全店'}}</td>
                <td>{{dictionary.metrics[r.metric]}}</td><td>{{dictionary.methods[r.method]}}</td>
                <td class="num">{{show(r.amount,r.metric)}}</td>
              </tr></tbody>
            </table>
          </div>
          <p class="subtle">编制 {{plan.author}} · {{stamp(plan.created)}}　分配明细 {{numeric(plan.total)}} 条 · 人工调整 {{plan.manual}} 条</p>
          <p v-if="plan.approver" class="subtle">签批 {{plan.approver}} · {{stamp(plan.confirmed)}}</p>
          <p v-if="plan.discussion" class="attention-line">{{plan.discussion}}</p>
        </template>
        <Basis v-else-if="tab==='check'" :plan/>
        <template v-else>
          <div class="actions">
            <Period :branches="plan.branches" :lines="plan.terms.items" :starts="plan.starts" :ends="plan.ends"
              v-model:branch="branch" v-model:item="item" v-model:day="day"/>
          </div>
          <RecordSet v-if="tab==='days'" :source="lines" label="没有对应的营业日">
            <template #default="{items}">
              <table class="grid-table">
                <thead><tr>
                  <th>营业日</th><th>门店</th><th>目标行</th><th>分配依据</th>
                  <th class="num">权重</th><th class="num">初始分配</th><th class="num">当日目标</th>
                  <th v-if="plan.stage==='draft'">操作</th>
                </tr></thead>
                <tbody><tr v-for="r in items" :key="r.store+r.day+r.ref">
                  <td>{{r.day}}<p class="subtle">{{r.trading?r.opens+' – '+r.closes:'休息'}}</p></td>
                  <td>{{shortName(r.store)}}<p class="subtle">{{r.manager}}</p></td>
                  <td>{{r.ref}}<p class="subtle">{{r.memo||r.changes.join('、')}}</p></td>
                  <td>{{r.fixed?'固定额度':numeric(r.basis)}}<p v-if="r.history!=null" class="subtle">历史 {{show(r.history,r.metric)}}</p></td>
                  <td class="num">{{r.weight}}</td><td class="num">{{show(r.original,r.metric)}}</td>
                  <td class="num"><strong>{{show(r.amount,r.metric)}}</strong></td>
                  <td v-if="plan.stage==='draft'"><div class="actions">
                    <button class="btn-link" @click="adjust('edit',r)">调整</button>
                    <button class="btn-link" v-if="r.amount>0" @click="adjust('transfer',r)">调剂</button>
                  </div></td>
                </tr></tbody>
              </table>
            </template>
          </RecordSet>
          <RecordSet v-else :source="diff" label="所选范围与原计划相同">
            <template #default="{items}">
              <table class="grid-table">
                <thead><tr><th>营业日</th><th>门店</th><th>目标行</th><th class="num">修订前</th><th class="num">修订后</th>
                  <th class="num">增减量</th><th class="num">变化率</th></tr></thead>
                <tbody><tr v-for="r in items" :key="r.day+r.store+r.ref">
                  <td>{{r.day}}</td><td>{{shortName(r.store)}}</td><td>{{r.ref}}</td>
                  <td class="num">{{r.was_fixed?'固定 ':''}}{{show(r.before,r.metric)}}</td>
                  <td class="num">{{r.fixed?'固定 ':''}}{{show(r.after,r.metric)}}</td>
                  <td class="num">{{show(r.increase,r.metric)}}</td><td class="num">{{percent(r.change_bp)}}</td>
                </tr></tbody>
              </table>
            </template>
          </RecordSet>
        </template>
        <p v-for="r in plan.unplaced" class="attention-line warn" :key="r.ref">
          {{r.ref}}　已分配 {{show(r.assigned,r.metric)}}　待分配 {{show(r.unplaced,r.metric)}}
        </p>
      </div>
    </AsyncState>
    <template #actions v-if="plan">
      <button v-if="['draft','submitted'].includes(plan.stage)" class="btn-link" @click="propose('withdraw')">撤回计划</button>
      <span class="grow"/>
      <template v-if="plan.stage==='draft'">
        <button class="btn" @click="adjust('distribute')">重新分配</button>
        <button class="btn-primary" @click="propose('submit')">提交审批</button>
      </template>
      <template v-else-if="plan.stage==='submitted'">
        <button class="btn" @click="propose('reject')">退回调整</button>
        <button class="btn-primary" @click="propose('approve')">批准下达</button>
      </template>
      <template v-else-if="plan.stage==='approved'">
        <button class="btn" @click="propose('close')">结清计划</button>
        <button class="btn-primary" @click="adjust('revise')">拟订修订案</button>
      </template>
      <button v-else class="btn" @click="emit('close')">关闭</button>
    </template>
  </Modal>
  <OfficeNote v-if="decision" :title="process[decision]" :subtitle="plan?.name" :error="reason" :pending="working"
    @save="apply" @close="decision=undefined"/>
  <ChangeAmount v-if="change&&plan" :mode="change" :line="selected" :plan :dictionary @close="change=undefined" @done="done"/>
</template>
