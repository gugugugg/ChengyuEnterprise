<script setup lang="ts">
import { computed, ref } from 'vue'
import { Clock, Plus, RefreshCw } from 'lucide-vue-next'
import { current } from '@/core/district'
import { useList } from '@/core/lists'
import { useJump } from '@/core/params'
import { shop, storeShort, today, currency } from '@/core/station'
import { money, stamp, shiftDays, timeOf } from '@/core/format'
import { duration, eventNames, rosterStates, payrollStates,
  type Schedule, type Clock as Swipe, type Worker, type Timecard, type Payroll } from '@/core/roster'
import StateTag from '@/shared/StateTag.vue'
import RecordSet from '@/shared/RecordSet.vue'
import PlanBook from './PlanBook.vue'
import PlanForm from './PlanForm.vue'
import People from './People.vue'
import Correction from './Correction.vue'
import Timesheet from './Timesheet.vue'
import PayDraft from './PayDraft.vue'
import PayrollBook from './PayrollBook.vue'

const jump=useJump()
const tabs={plans:'班表',clock:'打卡流水',cards:'工时单',wages:'人事费用',staff:'到岗人员'}
const tab=ref(jump.read('tab','plans'))
const sheet=ref(jump.read('plan'))
const card=ref(jump.read('card'))
const pay=ref(jump.read('pay'))
const dialog=ref('')
const stage=ref('')
const state=ref('')
const settled=ref('')
const day=ref('')
const start=ref(shiftDays(today.value,-6))
const end=ref(today.value)
const employee=ref('')
const event=ref('')
const history=ref(false)
const vacant=ref(false)
const row=ref<Swipe>()
const profile=current(()=>({from:start.value,to:end.value,staff:employee.value}))
const plans=useList<Schedule>('roster/plans',current(()=>({stage:stage.value,day:day.value})),{
  enabled:()=>tab.value==='plans',
})
const cards=useList<Timecard>('roster/timecards',current(()=>({...profile.value,state:state.value})),{
  enabled:()=>tab.value==='cards',
})
const clocks=useList<Swipe>('roster/punches',current(()=>({
  ...profile.value,event:event.value,history:history.value?1:undefined,unmatched:vacant.value?1:undefined,
})),{enabled:()=>tab.value==='clock'})
const staff=useList<Worker>('roster/staff',current(),{enabled:()=>tab.value==='staff'})
const wages=useList<Payroll>('roster/pay',current(()=>({state:settled.value})),{enabled:()=>tab.value==='wages'})
const showDates=computed(()=>tab.value==='clock'||tab.value==='cards')
function refresh(){
  if(tab.value==='plans')plans.refresh()
  if(tab.value==='clock')clocks.refresh()
  if(tab.value==='cards')cards.refresh()
  if(tab.value==='wages')wages.refresh()
  if(tab.value==='staff')staff.refresh()
}
function openPlan(id:string){
  dialog.value=''
  sheet.value=id
  refresh()
}
function amend(punch?:Swipe){
  row.value=punch
  dialog.value='correct'
}
function showPay(id:string){
  dialog.value=''
  pay.value=id
  refresh()
}
function record(id:string){
  card.value=id
  refresh()
}
function select(code:string){
  employee.value=code
  tab.value='cards'
}
</script>

<template>
  <section class="work-page">
    <header class="page-heading">
      <div><h1>排班与工时</h1><p>{{storeShort(shop)}}　/　{{today}}　·　{{currency}}</p></div>
      <div class="actions">
        <button class="btn" @click="refresh"><RefreshCw :size="16"/>刷新</button>
        <button class="btn" @click="jump.move('/hq/gate')"><Clock :size="16"/>门岗收带</button>
        <button v-if="tab==='clock'" class="btn-primary" @click="amend()">补录打卡</button>
        <button v-else-if="tab==='wages'||tab==='cards'" class="btn-primary" @click="dialog='draft'">试算费用</button>
        <button v-else class="btn-primary" @click="dialog='plan'"><Plus :size="16"/>新建班表</button>
      </div>
    </header>
    <div class="surface">
      <nav class="tabs">
        <button v-for="(title,k) in tabs" :key="k" :aria-pressed="tab===k" @click="tab=k">{{title}}</button>
      </nav>
      <div class="tools" v-if="tab==='plans'">
        <label class="row-tight">在班日期<input type="date" v-model="day"></label>
        <select aria-label="班表状态" v-model="stage">
          <option value="">全部状态</option>
          <option v-for="k in ['draft','submitted','published','archived','cancelled']" :key="k" :value="k">{{rosterStates[k][0]}}</option>
        </select>
      </div>
      <RecordSet v-if="tab==='plans'" :source="plans" label="暂无班表" hint="可套用门店的轮班方案，也可以从空白班表开始。">
        <template #default="{items}">
          <table class="grid-table">
            <thead><tr><th>班表</th><th>起止日</th><th>班次</th><th>版本</th><th>拟制</th><th>批准</th><th>状态</th><th/></tr></thead>
            <tbody><tr v-for="r in items" :key="r.id">
              <td><button class="btn-link" @click="openPlan(r.id)">{{r.name}}</button><p class="subtle">{{r.id}}</p></td>
              <td>{{r.begins}} 至 {{r.ends}}</td><td>{{r.duties}}</td><td>{{r.revision}}</td>
              <td>{{r.clerk}}<p class="subtle">{{stamp(r.created)}}</p></td>
              <td>{{r.approver||'—'}}<p class="subtle">{{stamp(r.approved)}}</p></td>
              <td><StateTag :value="r.stage" :terms="rosterStates"/></td>
              <td><button class="btn-link" @click="openPlan(r.id)">调阅</button></td>
            </tr></tbody>
          </table>
        </template>
      </RecordSet>
      <div v-if="showDates" class="tools">
        <label class="row-tight">日期<input type="date" v-model="start"></label>
        <label class="row-tight">至<input type="date" v-model="end"></label>
        <People v-model="employee" empty="全店人员"/>
        <select aria-label="工时状态" v-if="tab==='cards'" v-model="state">
          <option value="">全部有效</option>
          <option v-for="k in ['historical','prepared','confirmed','returned','void']" :key="k" :value="k">
            {{rosterStates[k]?.[0]||'已归档'}}
          </option>
        </select>
        <template v-else>
          <select v-model="event" aria-label="打卡动作">
            <option value="">全部动作</option>
            <option v-for="(label,k) in eventNames" :key="k" :value="k">{{label}}</option>
          </select>
          <label class="row-tight"><input v-model="history" type="checkbox">含原始记录</label>
          <label class="row-tight"><input v-model="vacant" type="checkbox">未匹配班次</label>
        </template>
      </div>
      <RecordSet v-if="tab==='clock'" :source="clocks" label="本时段没有打卡记录">
        <template #default="{items}">
          <table class="grid-table">
            <thead><tr><th>打卡人</th><th>门店时间</th><th>动作</th><th>来源</th><th>班次</th><th>备注</th><th/></tr></thead>
            <tbody><tr v-for="r in items" :key="r.id">
              <td>{{r.name}} <p class="subtle">{{r.staff}}</p></td>
              <td>{{r.local.replace('T',' ')}}<p class="subtle">{{r.id}}</p></td>
              <td>{{eventNames[r.event]}}</td><td>{{r.channel}}<p class="subtle">{{r.token}}</p></td>
              <td>{{r.duty||'—'}}</td><td>{{r.reason}}<p class="subtle" v-if="r.correction_of">原 {{r.correction_of}}</p></td>
              <td><button v-if="r.effective" class="btn-link" @click="amend(r)">订正</button><span v-else class="subtle">已失效</span></td>
            </tr></tbody>
          </table>
        </template>
      </RecordSet>
      <RecordSet v-if="tab==='cards'" :source="cards" label="未查到工时单">
        <template #default="{items}">
          <table class="grid-table">
            <thead><tr><th>员工</th><th>班次 / 日期</th><th>实到</th><th>休息</th><th>计薪</th>
              <th>工时单</th><th>签批</th><th>费用单</th></tr></thead>
            <tbody><tr v-for="r in items" :key="r.id">
              <td>{{r.name}}<p class="subtle">{{r.staff}}</p></td>
              <td>{{r.duty}}<p class="subtle">{{r.business_date}}</p></td>
              <td>{{timeOf(r.start)}} – {{timeOf(r.finish)}}</td><td>{{duration(r.rest)}}</td><td>{{duration(r.pay_minutes)}}</td>
              <td><button class="btn-link" @click="record(r.id)">{{r.id}}</button></td>
              <td><StateTag v-if="r.state" :value="r.state" :terms="rosterStates"/><span v-else>已归档</span></td>
              <td><button class="btn-link" v-if="r.sheet" @click="showPay(r.sheet)">{{r.sheet}}</button></td>
            </tr></tbody>
          </table>
        </template>
      </RecordSet>
      <RecordSet v-if="tab==='staff'" :source="staff" label="暂无在岗人员">
        <template #default="{items}">
          <table class="grid-table">
            <thead><tr><th>姓名</th><th>工号</th><th>岗位</th><th>区域</th><th>职级</th>
              <th>用工</th><th>入职</th><th>收银名</th><th class="num">每小时</th><th/></tr></thead>
            <tbody><tr v-for="p in items" :key="p.code">
              <td>{{p.name}}</td><td>{{p.code}}</td><td>{{p.role}}</td><td>{{p.area}}</td>
              <td>{{p.job_grade}}</td><td>{{p.kind}}</td><td>{{p.since}}</td><td>{{p.till_name||'—'}}</td>
              <td class="num">{{money(p.hourly,currency)}}</td>
              <td><button class="btn-link" @click="select(p.code)">工时</button></td>
            </tr></tbody>
          </table>
        </template>
      </RecordSet>
      <div class="tools" v-if="tab==='wages'">
        <select aria-label="费用状态" v-model="settled">
          <option value="">全部状态</option>
          <option v-for="(name,k) in payrollStates" :key="k" :value="k">{{name[0]}}</option>
        </select>
      </div>
      <RecordSet v-if="tab==='wages'" :source="wages" label="暂未制单">
        <template #default="{items}">
          <table class="grid-table">
            <thead><tr><th>费用清单</th><th>核算期间</th><th>制单</th><th>签批</th><th class="num">金额</th>
              <th>状态</th><th>入账凭证</th></tr></thead>
            <tbody><tr v-for="r in items" :key="r.id">
              <td><button class="btn-link" @click="showPay(r.id)">{{r.title}}</button><p class="subtle">{{r.id}}</p></td>
              <td>{{r.starts}} 至 {{r.ends}}</td><td>{{r.creator}}<p class="subtle">{{stamp(r.prepared)}}</p></td>
              <td>{{r.approver||'—'}}<p class="subtle">{{stamp(r.confirmed)}}</p></td>
              <td class="num">{{money(r.amount,currency)}}</td><td><StateTag :value="r.state" :terms="payrollStates"/></td>
              <td>{{r.expense||'—'}}</td>
            </tr></tbody>
          </table>
        </template>
      </RecordSet>
    </div>
    <PlanForm v-if="dialog==='plan'" @save="openPlan" @close="dialog=''"/>
    <PlanBook v-if="sheet" :key="sheet" :id="sheet" @change="refresh" @copy="openPlan" @review="record" @close="sheet=''"/>
    <Correction v-if="dialog==='correct'" :row="row" @close="dialog=''" @save="dialog='';refresh()"/>
    <PayDraft v-if="dialog==='draft'" :from="start" :to="end" @save="showPay" @close="dialog=''"/>
    <PayrollBook v-if="pay" :id="pay" @close="pay=''" @change="refresh" @view="record"/>
    <Timesheet v-if="card" :id="card" @close="card=''" @change="refresh"/>
  </section>
</template>
