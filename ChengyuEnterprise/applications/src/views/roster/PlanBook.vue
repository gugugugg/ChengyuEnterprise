<script setup lang="ts">
import { computed, ref } from 'vue'
import { current } from '@/core/district'
import { currency } from '@/core/station'
import { useRead } from '@/core/lists'
import { money, stamp, timeOf } from '@/core/format'
import { rosterStates, downloadList, duration, type Duty, type Plan, type Attendance, type ClockSheet } from '@/core/roster'
import AsyncState from '@/shared/AsyncState.vue'
import Modal from '@/shared/Modal.vue'
import StateTag from '@/shared/StateTag.vue'
import PlanEdit from './PlanEdit.vue'
import ClockReport from './ClockReport.vue'

const props=defineProps<{id:string}>()
const emit=defineEmits<{change:[];close:[];review:[string];copy:[string]}>()
const path='roster/plans/'+props.id
const {data:doc,loading,error,refresh}=useRead<Plan>(path,current())
const date=ref('')
const vacancy=ref(false)
const working=ref(false)
const absent=ref(false)
const modal=ref('')
const selected=ref<Duty>()
const person=ref<ClockSheet>()
const check=useRead<Attendance>(path+'/attendance',current(),()=>working.value)
const rows=computed(()=>(doc.value?.duties||[]).filter(d=>(!date.value||date.value===d.day)&&(!vacancy.value||!d.staff)))
const records=computed(()=>(check.data.value?.rows||[]).filter(r=>(!date.value||date.value===r.day)&&
  (!absent.value||r.exceptions.length||r.late||r.early)))
const draft=computed(()=>doc.value?.stage==='draft')
const approved=computed(()=>doc.value?.stage==='published')
function amend(name:string,row?:Duty){
  selected.value=row
  modal.value=name
}
function saved(){
  modal.value=''
  emit('change')
  refresh()
  if(working.value)check.refresh()
}
function assignDay(key:string){
  date.value=key===date.value?'':key
}
function entered(id:string){
  person.value=undefined
  emit('review',id)
}
</script>

<template>
  <Modal :title="doc?.name||'班表'" :subtitle="id" size="xl" @close="emit('close')">
    <AsyncState :loading="loading&&!doc" :error="error" @retry="refresh">
      <div v-if="doc" class="stack">
        <div class="actions">
          <StateTag :value="doc.stage" :terms="rosterStates"/>
          <span>第 {{doc.revision}} 版　{{doc.begins}} 至 {{doc.ends}}</span>
          <span class="grow"/>
          <span>人员 {{doc.summary.employees||0}}　班次 {{doc.duties.length}}　空岗 {{doc.summary.open||0}}
            　用工 {{money(doc.summary.cost||0,currency,true)}}</span>
        </div>
        <div v-if="doc.days.length" class="calendar">
          <button v-for="d in doc.days" :key="d.day" :aria-pressed="date===d.day" @click="assignDay(d.day)">
            <b>{{d.day.slice(5)}}</b>
            <span>{{d.filled}} / {{d.shifts}} 班</span>
            <span class="hours">{{duration(d.paid)}}</span>
            <i v-if="d.open">{{d.open}} 待补</i>
          </button>
        </div>
        <div class="actions">
          <nav class="tabs">
            <button :aria-pressed="!working" @click="working=false">岗位安排</button>
            <button :aria-pressed="working" @click="working=true">到岗核对</button>
          </nav>
          <button v-if="date" class="btn-link" @click="date=''">全部日期</button>
          <span class="grow"/>
          <label v-if="!working" class="row-tight"><input type="checkbox" v-model="vacancy">只看空岗</label>
          <label v-else class="row-tight"><input type="checkbox" v-model="absent">漏卡、迟到或早退</label>
          <template v-if="draft&&!working">
            <button class="btn" @click="amend('duties')">加排班次</button>
            <button class="btn" @click="amend('fill')">自动排人</button>
          </template>
        </div>
        <div class="grid-wrap surface list" v-if="!working">
          <table class="grid-table small">
            <thead><tr><th>日期</th><th>岗位</th><th>班次</th><th>人选</th><th>计薪</th><th>金额</th><th v-if="draft"/></tr></thead>
            <tbody><tr v-for="d in rows" :key="d.id">
              <td>{{d.day}}</td><td>{{d.area}} · {{d.role}}<p class="subtle">{{d.skills.join('、')}}</p></td>
              <td>{{d.title}}　{{timeOf(d.starts)}} – {{timeOf(d.ends)}}{{d.ends.slice(0,10)!==d.day?' 次日':''}}
                <p class="subtle">{{d.id}}</p></td>
              <td v-if="d.staff">{{d.staff_name}}<p class="subtle">{{d.staff}} {{d.locked?'· 已锁定':''}}</p></td>
              <td v-else><StateTag value="unfilled" :terms="rosterStates"/></td>
              <td>{{duration(d.paid)}}</td><td>{{money(d.allowance,currency)}}</td>
              <td v-if="draft"><div class="actions">
                <button class="btn-link" @click="amend('assign',d)">人选</button>
                <button class="btn-link" @click="amend('cancel',d)">撤班</button>
              </div></td>
            </tr></tbody>
          </table>
          <p v-if="!rows.length" class="tools subtle">{{doc.duties.length?'没有对应的班次':'尚未排班，可按班型加排。'}}</p>
        </div>
        <AsyncState v-else :loading="check.loading.value" :error="check.error.value" @retry="check.refresh">
          <p v-if="check.data.value">全表实到 {{duration(check.data.value.totals.actual)}}　延时
            {{duration(check.data.value.totals.overtime)}}　打卡异常 {{check.data.value.exceptions}} 班</p>
          <div class="grid-wrap surface list">
            <table class="grid-table small">
              <thead><tr><th>姓名</th><th>日期</th><th>实到</th><th>计划 / 实际</th><th>休息</th>
                <th>迟到 / 早退</th><th>异常</th><th/></tr></thead>
              <tbody><tr v-for="r in records" :key="r.duty">
                <td>{{r.name}}<p class="subtle">{{r.staff}}</p></td><td>{{r.day}}</td>
                <td>{{timeOf(r.start)}} – {{timeOf(r.finish)}}</td>
                <td>{{r.planned}} / {{r.actual}} 分</td><td>{{duration(r.rest)}}</td>
                <td>{{r.late}} / {{r.early}} 分</td><td>{{r.exceptions.map(m=>m.issue).join('、')||'—'}}</td>
                <td><button class="btn-link" @click="person=r">核工时</button></td>
              </tr></tbody>
            </table>
            <p v-if="!records.length" class="tools subtle">没有对应的在岗记录。</p>
          </div>
        </AsyncState>
        <p class="subtle">制表 {{doc.clerk}}　{{stamp(doc.created)}}　
          <span v-if="doc.approver">签发 {{doc.approver}}　{{stamp(doc.approved)}}</span>　{{doc.note}}</p>
      </div>
    </AsyncState>
    <template #actions>
      <template v-if="doc">
        <button class="btn" @click="downloadList(path+'/sheet')">下载岗位表</button>
        <button class="btn" @click="amend('copy')">沿用班表</button>
        <span class="grow"/>
        <button v-if="approved||doc.stage==='submitted'" class="btn" @click="amend('return')">退回</button>
        <button v-if="draft" class="btn-primary" @click="amend('submit')">上报班表</button>
        <button v-if="doc.stage==='submitted'" class="btn-primary" @click="amend('publish')">签发班表</button>
        <button v-if="approved" class="btn" @click="amend('close')">结束排班</button>
      </template>
    </template>
  </Modal>
  <PlanEdit v-if="modal&&doc" :doc="doc" :action="modal" :item="selected"
    @close="modal=''" @save="saved" @copy="emit('copy',$event)"/>
  <ClockReport v-if="person" :row="person" :ready="approved||doc?.stage==='archived'"
    @close="person=undefined" @review="entered"/>
</template>

<style scoped>
.calendar { display:grid;grid-template-columns:repeat(7,minmax(106px,1fr));gap:6px;overflow:auto }
.calendar button { display:grid;text-align:left;gap:3px;padding:11px 14px;border-radius:6px;
  background:var(--light);font-size:13px;color:var(--text) }
.calendar button[aria-pressed=true] { background:var(--port);color:white }
.calendar button:not([aria-pressed=true]):hover { background:var(--foam) }
.calendar i { color:var(--copper-dark);font-style:normal }
.calendar button[aria-pressed=true] i { color:var(--peach) }
.hours { font-size:12px;opacity:.85 }
.list { overflow:auto;max-height:41vh }
</style>
